"""Goods taken back from a customer are not on the order documents and new invoices."""

from decimal import Decimal

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.invoices import routes as invoice_routes
from apps.warehouse.api.routes.outbound_orders import routes as order_routes
from apps.warehouse.core.services.document_data import _build_outbound_order
from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory

pytestmark = pytest.mark.django_db

D = Decimal

# (amount, total, [returned amounts]) -> (kept amount, kept total)
CASES = [
    pytest.param(10, "200", [], (10, "200"), id="no-return"),
    pytest.param(10, "200", [3], (7, "140"), id="partial"),
    pytest.param(10, "200", [3, 2], (5, "100"), id="two-partial-returns"),
    pytest.param(10, "200", [10], (0, "0"), id="fully-returned"),
    pytest.param(3, "10", [1], (2, "6.6667"), id="rounding"),
]


def _order(amount, total, returns, *, currency="CZK", document_total=None):
    """Sold row `amount` for `total` plus one returned row per entry of `returns`."""
    order = OutboundOrderFactory.it(
        customer=CustomerFactory(),
        currency=currency,
        invoice=None,
        state=OutboundOrderState.SENT,
    )
    unit = D(total) / D(amount)
    sold = OutboundOrderItemFactory(
        order=order,
        index=0,
        amount=amount,
        unit_price=unit,
        total_price=D(total),
        document_total_price=document_total,
    )
    for position, returned in enumerate(returns, start=1):
        share = (D(total) * returned / amount).quantize(D("0.0001"))
        OutboundOrderItemFactory(
            order=order,
            index=position,
            amount=returned,
            unit_price=unit,
            total_price=share,
            document_total_price=None
            if document_total is None
            else (D(document_total) * returned / amount).quantize(D("0.0001")),
            is_returned=True,
            returned_from=sold,
        )
    return order


@pytest.mark.parametrize(("amount", "total", "returns", "kept"), CASES)
def test_order_api_exposes_kept_values(amount, total, returns, kept) -> None:
    order = _order(amount, total, returns)

    response = TestClient(order_routes).get(f"/{order.code}")

    assert response.status_code == 200
    items = {i["index"]: i for i in response.json()["data"]["items"]}
    assert items[0]["kept_amount"] == kept[0]
    assert items[0]["kept_total_price"] == pytest.approx(float(kept[1]))
    assert items[0]["kept_document_total_price"] == pytest.approx(float(kept[1]))
    # the stored (sold) values stay untouched
    assert items[0]["amount"] == amount
    assert items[0]["total_price"] == float(total)
    # returned rows are a confirmation only - nothing is kept of them
    for index, row in items.items():
        if index:
            assert row["is_returned"] and row["kept_amount"] == 0
            assert row["kept_total_price"] == 0


@pytest.mark.parametrize(("amount", "total", "returns", "kept"), CASES)
def test_order_document_lists_kept_rows_only(amount, total, returns, kept) -> None:
    order = _order(amount, total, returns)

    data = _build_outbound_order(order.code)

    assert all("vratka" not in r["product_name"] for r in data.items)
    if kept[0] == 0:
        assert data.items == []
        assert data.summaries["total_amount"] == 0
    else:
        assert [r["amount"] for r in data.items] == [kept[0]]
        assert data.summaries["total_amount"] == pytest.approx(
            D(kept[1]), abs=D("0.001")
        )


def test_foreign_currency_uses_the_kept_document_total() -> None:
    order = _order(10, "200", [4], currency="EUR", document_total="500")

    data = _build_outbound_order(order.code)

    assert [r["amount"] for r in data.items] == [6]
    assert data.summaries["total_amount"] == D("300")


def test_returns_of_other_rows_leave_rows_untouched() -> None:
    order = _order(10, "200", [4])
    OutboundOrderItemFactory(
        order=order, index=9, amount=2, unit_price=D("5"), total_price=D("10")
    )

    data = _build_outbound_order(order.code)

    assert sorted(r["amount"] for r in data.items) == [2, 6]
    assert data.summaries["total_amount"] == D("130")


@pytest.mark.parametrize(("amount", "total", "returns", "kept"), CASES)
def test_new_invoice_copies_kept_rows_only(amount, total, returns, kept) -> None:
    order = _order(amount, total, returns)
    order.state = OutboundOrderState.SUBMITTED
    order.save()
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    CustomerFactory(is_self=True)

    response = TestClient(invoice_routes).post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": timezone.localdate().isoformat(),
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": timezone.localdate().isoformat(),
        },
    )

    assert response.status_code == 200
    rows = response.json()["data"]["items"]
    assert not any(r["is_returned"] for r in rows)
    if kept[0] == 0:
        assert rows == []
    else:
        assert [r["amount"] for r in rows] == [kept[0]]
        assert D(str(rows[0]["total_price"])) == D(kept[1]).quantize(D("0.01"))
