import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from ninja.testing import TestClient

from apps.warehouse.api.routes.inbound_orders import routes as inbound_routes
from apps.warehouse.api.routes.outbound_calculations import (
    routes as calculation_routes,
)
from apps.warehouse.api.routes.outbound_orders import routes as outbound_routes
from apps.warehouse.core.services.external_code_duplicates import normalize_code
from apps.warehouse.models.orders import (
    InboundOrderState,
    OutboundCalculationState,
    OutboundOrderState,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    OutboundCalculationFactory,
    OutboundOrderFactory,
)

INBOUND = "/external-code-duplicates"
OUTBOUND = "/external-code-duplicates"


def _find(client, customer, code, party="customer_code", **extra):
    res = client.get(
        OUTBOUND, query_params={"external_code": code, party: customer.code, **extra}
    )
    assert res.status_code == 200
    return res.json()["data"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, ""), ("", ""), ("   ", ""), (" PO-1 ", "po-1"), ("po-1", "po-1")],
)
def test_normalize_code(raw, expected) -> None:
    assert normalize_code(raw) == expected


@pytest.mark.parametrize(
    ("stored", "queried", "is_duplicate"),
    [
        ("PO-1", "PO-1", True),
        ("PO-1", "po-1", True),
        ("  PO-1 ", "PO-1", True),
        ("PO-1", "  po-1", True),
        ("PO-1", "PO-2", False),
        ("PO-1", "", False),
        ("PO-1", "   ", False),
        (None, "PO-1", False),
    ],
)
def test_outbound_endpoint_matching(db, stored, queried, is_duplicate) -> None:
    client = TestClient(outbound_routes)
    customer = CustomerFactory()
    OutboundOrderFactory.it(customer=customer, external_code=stored)

    found = _find(client, customer, queried)

    assert bool(found) is is_duplicate


def test_outbound_other_customer_may_reuse_code(db) -> None:
    client = TestClient(outbound_routes)
    OutboundOrderFactory.it(external_code="PO-1")

    assert _find(client, CustomerFactory(), "PO-1") == []


def test_outbound_endpoint_lists_orders_and_calculations_with_state(db) -> None:
    client = TestClient(outbound_routes)
    customer = CustomerFactory()
    order = OutboundOrderFactory.it(
        customer=customer, external_code="PO-1", state=OutboundOrderState.CANCELLED
    )
    calc = OutboundCalculationFactory.it(customer=customer, external_code="po-1")
    OutboundCalculationFactory.it(
        customer=customer, external_code="PO-1", is_deleted=True
    )

    found = _find(client, customer, "PO-1")

    assert {(d["code"], d["type"]) for d in found} == {
        (order.code, "outbound_order"),
        (calc.code, "outbound_calculation"),
    }
    assert {d["state"] for d in found} >= {"open"}


def test_outbound_endpoint_ignores_inbound_orders(db) -> None:
    client = TestClient(outbound_routes)
    inbound = InboundOrderFactory.it(external_code="PO-1")

    assert _find(client, inbound.supplier, "PO-1") == []


@pytest.mark.parametrize("record", ["order", "calculation"])
def test_outbound_endpoint_excludes_record_and_its_twin(db, record) -> None:
    client = TestClient(outbound_routes)
    customer = CustomerFactory()
    order = OutboundOrderFactory.it(customer=customer, external_code="PO-1")
    calc = OutboundCalculationFactory.it(
        customer=customer,
        external_code="PO-1",
        order=order,
        state=OutboundCalculationState.CLOSED,
    )
    exclude = order.code if record == "order" else calc.code

    assert _find(client, customer, "PO-1", exclude_code=exclude) == []
    assert len(_find(client, customer, "PO-1")) == 2


def test_inbound_endpoint_scoped_to_supplier_and_excludes_self(db) -> None:
    client = TestClient(inbound_routes)
    first = InboundOrderFactory.it(
        external_code="SUP-1", state=InboundOrderState.CANCELLED
    )
    InboundOrderFactory.it(external_code="SUP-1")  # other supplier
    other = InboundOrderFactory.it(supplier=first.supplier, external_code=" sup-1")

    res = client.get(
        INBOUND,
        query_params={"external_code": "SUP-1", "supplier_code": first.supplier.code},
    )
    codes = {d["code"] for d in res.json()["data"]}
    assert codes == {first.code, other.code}

    res = client.get(
        INBOUND,
        query_params={
            "external_code": "SUP-1",
            "supplier_code": first.supplier.code,
            "exclude_code": first.code,
        },
    )
    assert [d["code"] for d in res.json()["data"]] == [other.code]


@pytest.mark.parametrize("path", [INBOUND])
def test_endpoint_requires_params(db, path) -> None:
    res = TestClient(inbound_routes).get(path, query_params={"external_code": "x"})

    assert res.status_code == 422


def test_inbound_detail_and_list_expose_duplicate_flag(db) -> None:
    client = TestClient(inbound_routes)
    first = InboundOrderFactory.it(external_code="SUP-1")
    second = InboundOrderFactory.it(supplier=first.supplier, external_code="sup-1")
    alone = InboundOrderFactory.it(external_code="UNIQUE")

    detail = client.get(f"/{first.code}").json()["data"]
    assert detail["duplicate_external_code"] is True
    assert detail["duplicate_external_codes"] == [second.code]
    assert (
        client.get(f"/{alone.code}").json()["data"]["duplicate_external_code"] is False
    )

    listed = {
        o["code"]: o
        for o in client.get("", query_params={"include_all": True}).json()["data"]
    }
    assert listed[first.code]["duplicate_external_code"] is True
    assert listed[alone.code]["duplicate_external_code"] is False


def test_outbound_order_and_calculation_expose_duplicate_flag(db) -> None:
    customer = CustomerFactory()
    order = OutboundOrderFactory.it(customer=customer, external_code="PO-1")
    calc = OutboundCalculationFactory.it(customer=customer, external_code="PO-1")
    alone = OutboundOrderFactory.it(external_code="PO-1")  # other customer

    order_data = TestClient(outbound_routes).get(f"/{order.code}").json()["data"]
    assert order_data["duplicate_external_codes"] == [calc.code]
    calc_data = TestClient(calculation_routes).get(f"/{calc.code}").json()["data"]
    assert calc_data["duplicate_external_codes"] == [order.code]
    alone_data = TestClient(outbound_routes).get(f"/{alone.code}").json()["data"]
    assert alone_data["duplicate_external_code"] is False


def test_converted_calculation_is_not_its_own_duplicate(db) -> None:
    customer = CustomerFactory()
    order = OutboundOrderFactory.it(customer=customer, external_code="PO-1")
    calc = OutboundCalculationFactory.it(
        customer=customer, external_code="PO-1", order=order
    )

    for routes, code in [
        (outbound_routes, order.code),
        (calculation_routes, calc.code),
    ]:
        data = TestClient(routes).get(f"/{code}").json()["data"]
        assert data["duplicate_external_code"] is False


def test_list_duplicate_flag_does_not_add_queries_per_row(db) -> None:
    client = TestClient(outbound_routes)
    customer = CustomerFactory()

    def count() -> int:
        with CaptureQueriesContext(connection) as ctx:
            assert client.get("").status_code == 200
        return len(ctx)

    OutboundOrderFactory.it(customer=customer, external_code="A-1")
    baseline = count()
    for i in range(5):
        OutboundOrderFactory.it(customer=customer, external_code=f"B-{i}")

    assert count() == baseline
