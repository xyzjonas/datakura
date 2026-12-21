"""Contractor surcharge (added_price) of external manufacturing order items (TZ-166)."""

from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.manufacturing_orders import routes as mfg_routes
from apps.warehouse.core.exceptions import (
    WarehouseItemBadRequestError,
    WarehouseOrderNotEditableError,
)
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.manufacturing import ManufacturingOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    InboundWarehouseOrderItem,
    InboundWarehouseOrderState,
    OutboundWarehouseOrderState,
)
from apps.warehouse.tests.factories.manufacturing import (
    ManufacturingOrderFactory,
    ManufacturingOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)

S = ManufacturingOrderState


@pytest.fixture
def client() -> TestClient:
    return TestClient(mfg_routes)


def _pick(mfg_item, price: str) -> None:
    wo = WarehouseOrderOutFactory.it(
        order=None,
        manufacturing_order=mfg_item.order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=wo,
        source_order_item=None,
        source_manufacturing_item=mfg_item,
        stock_product=mfg_item.in_product,
        amount=mfg_item.in_amount,
        warehouse_item=WarehouseItemFactory.it(
            stock_product=mfg_item.in_product, amount=mfg_item.in_amount
        ),
        price_at_shipment=Decimal(price),
    )


def _draft_receipt(mfg_order, context) -> InboundWarehouseOrder:
    location = WarehouseLocationFactory.it(is_putaway=True)
    inbound = InboundWarehouseOrderFactory.it(
        order=None,
        manufacturing_order=mfg_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
        pickup_location=location,
    )
    warehouse_service.confirm_arrival(inbound.code, location.code, context=context)
    inbound.refresh_from_db()
    return inbound


def _item(**kwargs):
    out_p = StockProductFactory.it(unit_weight=Decimal("1"))
    return ManufacturingOrderItemFactory.it(
        external=True, out_product=out_p, out_amount=Decimal("2"), **kwargs
    )


class TestSetPriceApi:
    @pytest.mark.parametrize(
        ("sent", "stored"),
        [(0, Decimal("0")), (25, Decimal("25")), (12.5, Decimal("12.5"))],
    )
    def test_set_price(self, db, client, sent, stored) -> None:
        item = _item()

        res = client.put(
            f"/{item.order.code}/items/{item.pk}/price", json={"added_price": sent}
        )

        assert res.status_code == 200
        assert res.json()["data"]["added_price"] == float(stored)
        item.refresh_from_db()
        assert item.added_price == stored

    def test_price_can_be_changed_before_receipt_confirmed(self, db, client) -> None:
        item = _item(added_price=Decimal("5"))

        res = client.put(
            f"/{item.order.code}/items/{item.pk}/price", json={"added_price": 7}
        )

        assert res.status_code == 200
        item.refresh_from_db()
        assert item.added_price == Decimal("7")

    @pytest.mark.parametrize("sent", [-1, -0.01, None, "abc"])
    def test_invalid_price_rejected(self, db, client, sent) -> None:
        item = _item(added_price=Decimal("5"))

        res = client.put(
            f"/{item.order.code}/items/{item.pk}/price", json={"added_price": sent}
        )

        assert res.status_code == 422
        item.refresh_from_db()
        assert item.added_price == Decimal("5")

    def test_missing_body_rejected(self, db, client) -> None:
        item = _item()

        res = client.put(f"/{item.order.code}/items/{item.pk}/price", json={})

        assert res.status_code == 422

    def test_internal_order_rejected(self, db, client) -> None:
        item = ManufacturingOrderItemFactory.it()

        with pytest.raises(WarehouseItemBadRequestError):
            client.put(
                f"/{item.order.code}/items/{item.pk}/price", json={"added_price": 1}
            )

        item.refresh_from_db()
        assert item.added_price is None

    def test_cancelled_order_rejected(self, db, client) -> None:
        item = _item()
        item.order.state = S.CANCELLED
        item.order.save()

        with pytest.raises(WarehouseOrderNotEditableError):
            client.put(
                f"/{item.order.code}/items/{item.pk}/price", json={"added_price": 1}
            )

    def test_after_receipt_confirmed_rejected(self, db, client, context) -> None:
        item = _item(added_price=Decimal("5"))
        _pick(item, "10")
        receipt = _draft_receipt(item.order, context)
        warehouse_service.confirm_draft(receipt.code, context=context)

        with pytest.raises(WarehouseOrderNotEditableError):
            client.put(
                f"/{item.order.code}/items/{item.pk}/price", json={"added_price": 1}
            )

        item.refresh_from_db()
        assert item.added_price == Decimal("5")

    @pytest.mark.parametrize("where", ["unknown-item", "other-order"])
    def test_unknown_item(self, db, client, where) -> None:
        item = _item()
        other = ManufacturingOrderFactory.it(external=True)
        code, item_id = (
            (item.order.code, 999999)
            if where == "unknown-item"
            else (other.code, item.pk)
        )

        with pytest.raises(Exception, match="does not exist"):
            client.put(f"/{code}/items/{item_id}/price", json={"added_price": 1})


class TestOrderDetail:
    def test_prices_and_total(self, db, client) -> None:
        order = ManufacturingOrderFactory.it(external=True)
        a = ManufacturingOrderItemFactory.it(
            order=order, added_price=Decimal("30"), out_amount=Decimal("2")
        )
        b = ManufacturingOrderItemFactory.it(
            order=order, added_price=Decimal("0"), out_amount=Decimal("1")
        )
        _pick(a, "10")
        _pick(b, "4")

        data = client.get(f"/{order.code}").json()["data"]

        rows = data["items"]
        assert [r["added_price"] for r in rows] == [30, 0]
        assert [r["issue_price"] for r in rows] == [10, 4]
        assert [r["receipt_price"] for r in rows] == [40, 4]
        assert data["total_price"] == 30  # receipt 44 - issue 14
        assert data["price_editable"] is True

    def test_internal_order_not_editable(self, db, client) -> None:
        item = ManufacturingOrderItemFactory.it()

        data = client.get(f"/{item.order.code}").json()["data"]

        assert data["price_editable"] is False
        assert data["items"][0]["added_price"] is None


class TestReceiptValuation:
    @pytest.mark.parametrize(
        ("added", "override", "expected"),
        [
            pytest.param("0", None, Decimal("5"), id="zero-surcharge"),
            pytest.param("20", None, Decimal("15"), id="surcharge"),
            pytest.param("0", Decimal("9"), Decimal("9"), id="override-zero-surcharge"),
            pytest.param(
                "20", Decimal("9"), Decimal("11"), id="override-plus-surcharge"
            ),
        ],
    )
    def test_unit_price_is_frozen_on_confirm(
        self, db, context, added, override, expected
    ) -> None:
        item = _item(added_price=None, out_unit_price=override)
        _pick(item, "10")
        receipt = _draft_receipt(item.order, context)
        item.added_price = Decimal(added)  # surcharge set after the ZP exists
        item.save()

        warehouse_service.confirm_draft(receipt.code, context=context)

        row = InboundWarehouseOrderItem.objects.get(warehouse_order=receipt)
        assert row.unit_price_at_receipt == expected
        assert row.source_manufacturing_item == item

    def test_split_rows_keep_the_same_unit_price(self, db, context) -> None:
        item = _item(added_price=Decimal("20"))
        _pick(item, "10")
        receipt = _draft_receipt(item.order, context)
        row = InboundWarehouseOrderItem.objects.get(warehouse_order=receipt)

        warehouse_service.offload_items_to_child_order(
            receipt.code, [(row.pk, Decimal("1"))], context=context
        )
        child = InboundWarehouseOrder.objects.get(primary_order=receipt)

        warehouse_service.confirm_draft(receipt.code, context=context)
        warehouse_service.confirm_draft(child.code, context=context)

        prices = set(
            InboundWarehouseOrderItem.objects.filter(
                source_manufacturing_item=item
            ).values_list("unit_price_at_receipt", flat=True)
        )
        assert prices == {Decimal("15")}
        assert InboundWarehouseOrderItem.objects.filter(warehouse_order=child).exists()

    def test_child_receipt_is_blocked_by_unpriced_row(self, db, context) -> None:
        item = _item()
        _pick(item, "10")
        receipt = _draft_receipt(item.order, context)
        row = InboundWarehouseOrderItem.objects.get(warehouse_order=receipt)
        warehouse_service.offload_items_to_child_order(
            receipt.code, [(row.pk, Decimal("1"))], context=context
        )
        child = InboundWarehouseOrder.objects.get(primary_order=receipt)

        with pytest.raises(WarehouseItemBadRequestError):
            warehouse_service.confirm_draft(child.code, context=context)


class TestConfirmGuard:
    @pytest.mark.parametrize(
        ("external", "added", "blocked"),
        [
            pytest.param(True, None, True, id="external-unpriced"),
            pytest.param(True, Decimal("0"), False, id="external-zero-ok"),
            pytest.param(True, Decimal("3"), False, id="external-priced"),
            pytest.param(False, None, False, id="internal-needs-nothing"),
        ],
    )
    def test_confirm_draft(self, db, context, external, added, blocked) -> None:
        out_p = StockProductFactory.it(unit_weight=Decimal("1"))
        order = ManufacturingOrderFactory.it(is_external=external)
        item = ManufacturingOrderItemFactory.it(
            order=order, out_product=out_p, added_price=added
        )
        _pick(item, "10")
        receipt = _draft_receipt(order, context)
        assert (
            warehouse_service.get_inbound_warehouse_order(receipt.code).prices_missing
            is blocked
        )

        if blocked:
            with pytest.raises(WarehouseItemBadRequestError):
                warehouse_service.confirm_draft(receipt.code, context=context)
            receipt.refresh_from_db()
            assert receipt.state == InboundWarehouseOrderState.DRAFT
        else:
            warehouse_service.confirm_draft(receipt.code, context=context)
            receipt.refresh_from_db()
            assert receipt.state == InboundWarehouseOrderState.PENDING

    def test_one_unpriced_row_blocks_all(self, db, context) -> None:
        order = ManufacturingOrderFactory.it(external=True)
        out_p = StockProductFactory.it(unit_weight=Decimal("1"))
        priced = ManufacturingOrderItemFactory.it(
            order=order, out_product=out_p, added_price=Decimal("1")
        )
        ManufacturingOrderItemFactory.it(order=order, out_product=out_p)
        _pick(priced, "10")
        receipt = _draft_receipt(order, context)

        with pytest.raises(WarehouseItemBadRequestError):
            warehouse_service.confirm_draft(receipt.code, context=context)
