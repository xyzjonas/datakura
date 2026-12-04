from decimal import Decimal

import pytest
from django.apps import apps
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.invoices import routes
from apps.warehouse.core.exceptions import (
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.invoice_money import invoice_total, row_total, to_cents
from apps.warehouse.core.services.document_data import SPECS
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.orders import Invoice, InvoiceItem, OutboundOrderState
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InvoiceFactory,
    InvoiceItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory


def D(value: str) -> Decimal:
    return Decimal(value)


def _row_sum(data: dict) -> Decimal:
    """Independent re-computation of the total from the rows of an API response."""
    return sum(
        (
            (-1 if row["is_returned"] else 1) * D(str(row["total_price"]))
            for row in data["items"]
        ),
        D("0"),
    )


def _create_invoice_for(order_rows: list[dict], **order_kwargs) -> dict:
    """POST /outbound for a fresh completed order with the given item rows."""
    client = TestClient(routes)
    customer = CustomerFactory()
    CustomerFactory(is_self=True)
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
        **order_kwargs,
    )
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    for index, row in enumerate(order_rows):
        OutboundOrderItemFactory(order=order, index=index, **row)
    response = client.post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": timezone.localdate().isoformat(),
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": timezone.localdate().isoformat(),
        },
    )
    assert response.status_code == 200
    return response.json()["data"]


@pytest.fixture
def invoice(db) -> Invoice:
    invoice = InvoiceFactory.it()
    InvoiceItemFactory.it(
        invoice=invoice, index=0, amount=D("3"), unit_price=D("10.50"),
        total_price=D("31.50"),
    )  # fmt: skip
    InvoiceItemFactory.it(
        invoice=invoice, index=1, amount=D("2"), unit_price=D("0.10"),
        total_price=D("0.20"),
    )  # fmt: skip
    return invoice


# --- money helpers ------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [
        ("0.004", "0.00"),
        ("0.005", "0.01"),  # half up, not banker's
        ("0.015", "0.02"),
        ("0.025", "0.03"),
        ("2.675", "2.68"),  # classic float trap
        (2.675, "2.68"),  # a float must not fall for it either
        ("-0.005", "-0.01"),
        ("100", "100.00"),
    ],
)
def test_to_cents_rounds_half_up(value, expected) -> None:
    assert to_cents(value) == D(expected)


def test_row_total_is_rounded_to_cents() -> None:
    assert row_total(D("3"), D("0.335")) == D("1.01")
    assert row_total(D("0.3333"), D("10.00")) == D("3.33")


# --- snapshot on create -------------------------------------------------------------


def test_create_invoice_snapshots_rounded_rows_and_total_matches_rows(db) -> None:
    data = _create_invoice_for(
        [
            {"amount": 3, "unit_price": D("33.3333"), "total_price": D("99.9999")},
            {"amount": 1, "unit_price": D("10.005"), "total_price": D("10.005")},
            {"amount": 1, "unit_price": D("0.004"), "total_price": D("0.004")},
        ]
    )

    assert [(r["unit_price"], r["total_price"]) for r in data["items"]] == [
        (33.33, 100.0),
        (10.01, 10.01),
        (0.0, 0.0),
    ]
    assert D(str(data["total_price"])) == D("110.01") == _row_sum(data)


def test_create_invoice_uses_document_currency_prices(db) -> None:
    data = _create_invoice_for(
        [
            {
                "amount": 2,
                "unit_price": D("2.5"),
                "total_price": D("5"),
                "document_unit_price": D("0.1049"),
                "document_total_price": D("0.2098"),
            }
        ]
    )

    assert data["items"][0]["unit_price"] == 0.10
    assert data["items"][0]["total_price"] == 0.21
    assert data["total_price"] == 0.21


def test_many_half_cent_rows_sum_exactly_to_the_rows(db) -> None:
    # naive sum of the unrounded rows is 100.05, of the rounded rows 100.10
    data = _create_invoice_for(
        [
            {"amount": 1, "unit_price": D("10.005"), "total_price": D("10.005")}
            for _ in range(10)
        ]
    )

    assert all(r["total_price"] == 10.01 for r in data["items"])
    assert D(str(data["total_price"])) == D("100.10")


def test_returned_rows_are_not_copied_original_rows_are_reduced(db) -> None:
    client = TestClient(routes)
    CustomerFactory(is_self=True)
    order = OutboundOrderFactory.it(
        customer=CustomerFactory(),
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    sold = OutboundOrderItemFactory(
        order=order, index=0, amount=5, unit_price=D("10"), total_price=D("50")
    )
    OutboundOrderItemFactory(
        order=order,
        index=1,
        amount=1,
        unit_price=D("10"),
        total_price=D("10"),
        is_returned=True,
        returned_from=sold,
    )

    response = client.post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": timezone.localdate().isoformat(),
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": timezone.localdate().isoformat(),
        },
    )

    data = response.json()["data"]
    assert [r["is_returned"] for r in data["items"]] == [False]
    assert (
        D(str(data["items"][0]["amount"])),
        D(str(data["items"][0]["total_price"])),
    ) == (
        D("4"),
        D("40"),
    )
    assert D(str(data["total_price"])) == D("40.00") == _row_sum(data)


def test_invoice_is_detached_from_later_order_changes(db) -> None:
    data = _create_invoice_for(
        [{"amount": 2, "unit_price": D("50"), "total_price": D("100")}]
    )
    item = InvoiceItem.objects.get(pk=data["items"][0]["id"])
    source = item.source_item
    assert source is not None
    product = source.stock_product

    source.amount = D("99")
    source.total_price = D("9999")
    source.save()
    product.name = "Renamed"
    product.save()

    detail = TestClient(routes).get(f"/{data['code']}").json()["data"]
    assert detail["items"][0]["amount"] == 2
    assert detail["items"][0]["total_price"] == 100
    assert detail["items"][0]["product_name"] != "Renamed"
    assert detail["total_price"] == 100
    assert detail["is_manually_edited"] is False


def test_deleting_the_source_order_row_keeps_the_invoice_row(db) -> None:
    data = _create_invoice_for(
        [{"amount": 2, "unit_price": D("50"), "total_price": D("100")}]
    )
    item = InvoiceItem.objects.get(pk=data["items"][0]["id"])
    assert item.source_item is not None
    item.source_item.delete()

    item.refresh_from_db()
    assert item.source_item is None
    assert item.total_price == D("100.00")


def test_store_invoice_for_an_order_snapshots_rows(db) -> None:
    from apps.warehouse.api.routes.outbound_orders import routes as order_routes

    customer = CustomerFactory()
    order = OutboundOrderFactory.it(
        customer=customer, currency="CZK", invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )  # fmt: skip
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    OutboundOrderItemFactory(
        order=order, amount=2, unit_price=D("1.005"), total_price=D("2.01")
    )

    response = TestClient(order_routes).post(
        f"/{order.code}/invoice",
        data={"customer_code": customer.code, "code": "STORED-1"},
    )

    assert response.status_code == 200
    rows = list(InvoiceItem.objects.filter(invoice__code="STORED-1"))
    assert [(r.unit_price, r.total_price) for r in rows] == [(D("1.01"), D("2.01"))]


# --- editing ------------------------------------------------------------------------


def _put_items(invoice: Invoice, items: list[dict]):
    return TestClient(routes).put(f"/{invoice.code}/items", json={"items": items})


def test_edit_items_recomputes_row_total_and_flags_the_invoice(invoice) -> None:
    first, second = invoice.items.all()

    response = _put_items(invoice, [{"id": first.pk, "amount": 4, "unit_price": 10.25}])

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["is_manually_edited"] is True
    assert data["items"][0]["amount"] == 4
    assert data["items"][0]["unit_price"] == 10.25
    assert data["items"][0]["total_price"] == 41.0
    # the untouched row stays as it was
    assert data["items"][1]["total_price"] == 0.2
    assert D(str(data["total_price"])) == D("41.20") == _row_sum(data)
    invoice.refresh_from_db()
    assert invoice.is_manually_edited is True
    assert AuditLog.objects.filter(object_id=str(invoice.pk)).exists()


def test_edit_items_without_a_real_change_does_not_flag_the_invoice(invoice) -> None:
    first, _ = invoice.items.all()

    response = _put_items(invoice, [{"id": first.pk, "amount": 3, "unit_price": 10.5}])

    assert response.status_code == 200
    assert response.json()["data"]["is_manually_edited"] is False
    invoice.refresh_from_db()
    assert invoice.is_manually_edited is False


def test_edit_keeps_an_untouched_frozen_total_even_if_it_is_not_amount_x_price(
    db,
) -> None:
    # e.g. 3 x 33.33 = 99.99 but the order row was 100.00 -> 100.00 is what was invoiced
    invoice = InvoiceFactory.it()
    odd = InvoiceItemFactory.it(
        invoice=invoice, amount=D("3"), unit_price=D("33.33"), total_price=D("100.00")
    )
    other = InvoiceItemFactory.it(invoice=invoice, amount=D("1"), unit_price=D("1.00"),
                               total_price=D("1.00"))  # fmt: skip

    data = _put_items(
        invoice,
        [
            {"id": odd.pk, "amount": 3, "unit_price": 33.33},
            {"id": other.pk, "amount": 2, "unit_price": 1.0},
        ],
    ).json()["data"]

    assert [r["total_price"] for r in data["items"]] == [100.0, 2.0]
    assert data["total_price"] == 102.0


@pytest.mark.parametrize(
    "amount, unit_price, expected_unit, expected_total",
    [
        (1, 0.005, "0.01", "0.01"),
        (3, 0.335, "0.34", "1.02"),  # unit price is rounded first, the row from it
        (0.3333, 10, "10.00", "3.33"),
        (1, 0, "0.00", "0.00"),
        (1000, 0.01, "0.01", "10.00"),
        (7, 19.99, "19.99", "139.93"),
    ],
)
def test_edit_rounds_every_price_to_cents(
    invoice, amount, unit_price, expected_unit, expected_total
) -> None:
    first, _ = invoice.items.all()

    data = _put_items(
        invoice, [{"id": first.pk, "amount": amount, "unit_price": unit_price}]
    ).json()["data"]

    assert D(str(data["items"][0]["unit_price"])) == D(expected_unit)
    assert D(str(data["items"][0]["total_price"])) == D(expected_total)
    first.refresh_from_db()
    assert first.total_price == D(expected_total)


def test_edited_total_always_equals_sum_of_rows_to_the_cent(db) -> None:
    invoice = InvoiceFactory.it()
    items = [
        InvoiceItemFactory.it(
            invoice=invoice,
            index=i,
            amount=D("1"),
            unit_price=D("1.00"),
            total_price=D("1.00"),
        )  # fmt: skip
        for i in range(25)
    ]

    data = _put_items(
        invoice,
        [
            {"id": item.pk, "amount": 1 + i / 7, "unit_price": 0.01 * (i + 1) + 0.005}
            for i, item in enumerate(items)
        ],
    ).json()["data"]

    expected = invoice_total(invoice.items.all())
    assert D(str(data["total_price"])) == expected == _row_sum(data)
    assert expected == expected.quantize(D("0.01"))


def test_edit_can_change_a_returned_row_and_it_stays_subtracted(db) -> None:
    invoice = InvoiceFactory.it()
    sold = InvoiceItemFactory.it(invoice=invoice, index=0, total_price=D("100.00"))
    back = InvoiceItemFactory.it(
        invoice=invoice, index=1, is_returned=True, amount=D("1"),
        unit_price=D("30.00"), total_price=D("30.00"),
    )  # fmt: skip

    data = _put_items(invoice, [{"id": back.pk, "amount": 2, "unit_price": 30}]).json()[
        "data"
    ]

    assert D(str(data["total_price"])) == D("40.00")
    assert sold.pk


@pytest.mark.parametrize(
    "item",
    [
        {"amount": 0, "unit_price": 1},
        {"amount": -1, "unit_price": 1},
        {"amount": 1, "unit_price": -0.01},
    ],
)
def test_edit_rejects_non_positive_amount_and_negative_price(invoice, item) -> None:
    first, _ = invoice.items.all()

    response = _put_items(invoice, [{"id": first.pk, **item}])

    assert response.status_code == 422
    first.refresh_from_db()
    assert first.total_price == D("31.50")


def test_edit_rejects_empty_item_list(invoice) -> None:
    assert _put_items(invoice, []).status_code == 422


def test_edit_rejects_items_of_another_invoice_and_changes_nothing(invoice) -> None:
    first, _ = invoice.items.all()
    foreign = InvoiceItemFactory.it(invoice=InvoiceFactory.it())

    with pytest.raises(WarehouseItemBadRequestError, match="do not belong"):
        _put_items(
            invoice,
            [
                {"id": first.pk, "amount": 9, "unit_price": 9},
                {"id": foreign.pk, "amount": 9, "unit_price": 9},
            ],
        )

    first.refresh_from_db()
    invoice.refresh_from_db()
    assert first.amount == D("3")
    assert invoice.is_manually_edited is False


def test_edit_rejects_duplicate_item_ids(invoice) -> None:
    first, _ = invoice.items.all()

    with pytest.raises(WarehouseItemBadRequestError, match="more than once"):
        _put_items(
            invoice,
            [
                {"id": first.pk, "amount": 1, "unit_price": 1},
                {"id": first.pk, "amount": 2, "unit_price": 2},
            ],
        )


def test_edit_items_of_unknown_invoice_is_not_found(db) -> None:
    with pytest.raises(NotFoundException):
        TestClient(routes).put(
            "/NOPE/items", json={"items": [{"id": 1, "amount": 1, "unit_price": 1}]}
        )


def test_edit_items_of_invoice_without_rows_is_rejected(db) -> None:
    inbound = InvoiceFactory.it(customer=None)

    with pytest.raises(WarehouseItemBadRequestError):
        _put_items(inbound, [{"id": 1, "amount": 1, "unit_price": 1}])


# --- flag in lists / documents -------------------------------------------------------


def test_list_exposes_the_manual_edit_flag(db) -> None:
    edited = InvoiceFactory.it(is_manually_edited=True)
    untouched = InvoiceFactory.it()
    for inv in (edited, untouched):
        OutboundOrderFactory.it(invoice=inv, customer=inv.customer)

    data = TestClient(routes).get("/outbound").json()["data"]

    assert {row["code"]: row["is_manually_edited"] for row in data} == {
        edited.code: True,
        untouched.code: False,
    }


def test_document_uses_the_edited_invoice_rows_not_the_orders(db) -> None:
    data = _create_invoice_for(
        [{"amount": 2, "unit_price": D("50"), "total_price": D("100")}]
    )
    row = data["items"][0]
    TestClient(routes).put(
        f"/{data['code']}/items",
        json={"items": [{"id": row["id"], "amount": 3, "unit_price": 33.335}]},
    )

    document = SPECS[DocumentTarget.OUTBOUND_INVOICE].build(data["code"])

    assert len(document.items) == 1
    assert document.items[0]["amount"] == 3
    assert document.items[0]["unit_price"] == 33.34
    assert document.items[0]["total_price"] == D("100.02")
    assert document.summaries["total_amount"] == D("100.02")


def test_document_total_equals_rows_with_returned_rows(db) -> None:
    invoice = InvoiceFactory.it()
    InvoiceItemFactory.it(invoice=invoice, total_price=D("10.01"))
    InvoiceItemFactory.it(invoice=invoice, total_price=D("0.02"), is_returned=True)
    InvoiceItemFactory.it(invoice=invoice, total_price=D("5.55"))

    document = SPECS[DocumentTarget.OUTBOUND_INVOICE].build(invoice.code)

    assert document.summaries["total_amount"] == D("15.54")
    assert sum(r["total_price"] for r in document.items) == D("15.54")


# --- backfill of invoices issued before the rows existed -------------------------------


def test_backfill_freezes_rows_of_existing_outbound_invoices(db) -> None:
    from importlib import import_module

    migration = import_module("apps.warehouse.migrations.0114_backfill_invoice_items")
    invoice = InvoiceFactory.it()
    order = OutboundOrderFactory.it(invoice=invoice, currency="CZK")
    product = StockProductFactory()
    OutboundOrderItemFactory(
        order=order, stock_product=product, amount=2,
        unit_price=D("1.005"), total_price=D("2.0100"),
    )  # fmt: skip
    OutboundOrderItemFactory(
        order=order, index=1, is_returned=True, unit_price=D("1"), total_price=D("0.125"),
    )  # fmt: skip
    inbound_only = InvoiceFactory.it(customer=None)

    migration.backfill_invoice_items(apps, None)
    migration.backfill_invoice_items(apps, None)  # idempotent

    rows = list(invoice.items.all())
    assert [
        (r.product_code, r.unit_price, r.total_price, r.is_returned) for r in rows
    ] == [
        (product.code, D("1.01"), D("2.01"), False),
        (rows[1].product_code, D("1.00"), D("0.13"), True),
    ]
    assert invoice.is_manually_edited is False
    assert not inbound_only.items.exists()
