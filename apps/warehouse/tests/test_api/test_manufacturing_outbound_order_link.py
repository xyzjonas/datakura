"""Link of a manufacturing order (výroba) to the customer order (OP) it was made for."""

import pytest
from django.core.exceptions import ObjectDoesNotExist
from ninja.testing import TestClient

from apps.warehouse.api.routes.manufacturing_orders import routes as mfg_routes
from apps.warehouse.api.routes.outbound_orders import routes as outbound_routes
from apps.warehouse.core.exceptions import WarehouseOrderNotEditableError
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.manufacturing import ManufacturingOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory
from apps.warehouse.tests.factories.order import OutboundOrderFactory

S = ManufacturingOrderState


@pytest.fixture
def client() -> TestClient:
    return TestClient(mfg_routes)


def _body(**extra) -> dict:
    return {
        "customer_code": CustomerFactory.it().code,
        "supplier_code": CustomerFactory.it().code,
        **extra,
    }


def _put_link(client: TestClient, code: str, op_code: str | None):
    return client.put(f"/{code}/outbound-order", json={"outbound_order_code": op_code})


@pytest.mark.django_db
class TestCreateAndUpdate:
    def test_create_without_op(self, client):
        res = client.post("", json=_body())
        assert res.status_code == 200
        assert res.json()["data"]["outbound_order"] is None

    def test_create_with_op(self, client):
        op = OutboundOrderFactory.it()
        res = client.post("", json=_body(outbound_order_code=op.code))
        assert res.status_code == 200
        link = res.json()["data"]["outbound_order"]
        assert link == {"code": op.code, "customer_name": op.customer.name}

    def test_create_with_unknown_op(self, client):
        with pytest.raises(ObjectDoesNotExist):
            client.post("", json=_body(outbound_order_code="NOPE"))

    def test_draft_update_attach_change_detach(self, client):
        first, second = OutboundOrderFactory.it(), OutboundOrderFactory.it()
        order = ManufacturingOrderFactory.it(state=S.DRAFT)
        for op, expected in [(first, first.code), (second, second.code), (None, None)]:
            body = _body(outbound_order_code=op.code if op else None)
            res = client.put(f"/{order.code}", json=body)
            assert res.status_code == 200
            link = res.json()["data"]["outbound_order"]
            assert (link["code"] if link else None) == expected

    def test_empty_string_detaches(self, client):
        order = ManufacturingOrderFactory.it(state=S.DRAFT, with_outbound_order=True)
        res = client.put(f"/{order.code}", json=_body(outbound_order_code=""))
        assert res.json()["data"]["outbound_order"] is None


@pytest.mark.django_db
class TestSetOutboundOrder:
    @pytest.mark.parametrize(
        "state, allowed",
        [
            (S.DRAFT, True),
            (S.CONFIRMED, True),
            (S.IN_PROGRESS, True),
            (S.COMPLETED, True),
            (S.CANCELLED, False),
        ],
    )
    def test_attach_by_state(self, client, state, allowed):
        op = OutboundOrderFactory.it()
        order = ManufacturingOrderFactory.it(state=state)
        if not allowed:
            with pytest.raises(WarehouseOrderNotEditableError):
                _put_link(client, order.code, op.code)
            order.refresh_from_db()
            assert order.outbound_order is None
            return
        res = _put_link(client, order.code, op.code)
        order.refresh_from_db()
        if allowed:
            assert res.status_code == 200
            assert res.json()["data"]["outbound_order"]["code"] == op.code
            assert order.outbound_order == op

    def test_detach_and_change(self, client):
        order = ManufacturingOrderFactory.it(with_outbound_order=True)
        new_op = OutboundOrderFactory.it()
        assert _put_link(client, order.code, new_op.code).status_code == 200
        order.refresh_from_db()
        assert order.outbound_order == new_op
        assert _put_link(client, order.code, None).status_code == 200
        order.refresh_from_db()
        assert order.outbound_order is None

    def test_unknown_op_keeps_link(self, client):
        order = ManufacturingOrderFactory.it(with_outbound_order=True)
        before = order.outbound_order
        with pytest.raises(ObjectDoesNotExist):
            _put_link(client, order.code, "NOPE")
        order.refresh_from_db()
        assert order.outbound_order == before

    def test_unknown_order(self, client):
        with pytest.raises(ObjectDoesNotExist):
            _put_link(client, "NOPE", None)

    def test_audit_written_once_and_not_for_noop(self, client):
        op = OutboundOrderFactory.it()
        order = ManufacturingOrderFactory.it()
        _put_link(client, order.code, op.code)
        count = AuditLog.objects.count()
        assert count >= 1
        _put_link(client, order.code, op.code)  # same OP again
        assert AuditLog.objects.count() == count

    def test_several_orders_per_op(self, client):
        op = OutboundOrderFactory.it()
        orders = ManufacturingOrderFactory.create_batch(3, outbound_order=op)
        assert op.manufacturing_orders.count() == 3
        res = client.get(f"?outbound_order_code={op.code}")
        assert {o["code"] for o in res.json()["data"]} == {o.code for o in orders}


@pytest.mark.django_db
class TestListFilter:
    def test_filter_by_op(self, client):
        op, other = OutboundOrderFactory.it(), OutboundOrderFactory.it()
        mine = ManufacturingOrderFactory.it(outbound_order=op)
        ManufacturingOrderFactory.it(outbound_order=other)
        ManufacturingOrderFactory.it()
        res = client.get(f"?outbound_order_code={op.code}")
        assert [o["code"] for o in res.json()["data"]] == [mine.code]

    def test_unknown_op_returns_empty(self, client):
        ManufacturingOrderFactory.it()
        res = client.get("?outbound_order_code=NOPE")
        assert res.json()["data"] == []


@pytest.mark.django_db
class TestOutboundOrderSide:
    def test_op_deletion_nulls_the_link(self):
        order = ManufacturingOrderFactory.it(with_outbound_order=True)
        order.outbound_order.delete()
        order.refresh_from_db()
        assert order.outbound_order is None

    def test_op_detail_lists_manufacturing_orders(self):
        op = OutboundOrderFactory.it()
        orders = ManufacturingOrderFactory.create_batch(2, outbound_order=op)
        client = TestClient(outbound_routes)
        res = client.get(f"/{op.code}")
        assert res.status_code == 200
        assert set(res.json()["data"]["manufacturing_order_codes"]) == {
            o.code for o in orders
        }
