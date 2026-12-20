from datetime import date, datetime, timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.invoices import routes
from apps.warehouse.core.exceptions import (
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.orders import Invoice, OutboundOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    BankAccountFactory,
    InboundOrderItemFactory,
    InvoiceFactory,
    InvoicePaymentMethodFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState


def test_get_outbound_invoices_returns_only_outbound_invoices_sorted_by_created(
    db,
) -> None:
    client = TestClient(routes)
    customer = CustomerFactory()
    newer_invoice = InvoiceFactory.it(customer=customer, supplier=CustomerFactory())
    older_invoice = InvoiceFactory.it(customer=customer, supplier=CustomerFactory())
    inbound_only_invoice = InvoiceFactory.it(customer=None, supplier=CustomerFactory())

    OutboundOrderFactory.it(customer=customer, invoice=newer_invoice)
    OutboundOrderFactory.it(customer=customer, invoice=older_invoice)
    InboundOrderFactory.it(invoice=inbound_only_invoice)

    now = timezone.now()
    type(newer_invoice).objects.filter(pk=newer_invoice.pk).update(created=now)
    type(older_invoice).objects.filter(pk=older_invoice.pk).update(
        created=now - timedelta(days=1)
    )

    response = client.get("/outbound")

    assert response.status_code == 200
    data = response.json()["data"]
    assert [invoice["code"] for invoice in data] == [
        newer_invoice.code,
        older_invoice.code,
    ]


def test_get_inbound_invoices_returns_only_inbound_invoices_sorted_by_created(
    db,
) -> None:
    client = TestClient(routes)
    supplier = CustomerFactory()
    newer_invoice = InvoiceFactory.it(customer=None, supplier=supplier)
    older_invoice = InvoiceFactory.it(customer=None, supplier=supplier)
    outbound_only_invoice = InvoiceFactory.it(
        customer=CustomerFactory(), supplier=supplier
    )

    InboundOrderFactory.it(invoice=newer_invoice, supplier=supplier)
    InboundOrderFactory.it(invoice=older_invoice, supplier=supplier)
    OutboundOrderFactory.it(invoice=outbound_only_invoice)

    now = timezone.now()
    type(newer_invoice).objects.filter(pk=newer_invoice.pk).update(created=now)
    type(older_invoice).objects.filter(pk=older_invoice.pk).update(
        created=now - timedelta(days=1)
    )

    response = client.get("/inbound")

    assert response.status_code == 200
    data = response.json()["data"]
    assert [invoice["code"] for invoice in data] == [
        newer_invoice.code,
        older_invoice.code,
    ]


def test_create_outbound_invoice_links_selected_orders(db) -> None:
    client = TestClient(routes)
    customer = CustomerFactory()
    supplier = CustomerFactory(is_self=True)
    future_due_date = timezone.localdate() + timedelta(days=14)
    first_order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    second_order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    first_product = StockProductFactory()
    second_product = StockProductFactory()
    WarehouseOrderOutFactory.it(
        order=first_order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )
    WarehouseOrderOutFactory.it(
        order=second_order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )
    OutboundOrderItemFactory(
        order=first_order,
        stock_product=first_product,
        amount=2,
        unit_price=50,
        total_price=100,
        index=0,
    )
    OutboundOrderItemFactory(
        order=second_order,
        stock_product=second_product,
        amount=3,
        unit_price=40,
        total_price=120,
        index=0,
    )

    response = client.post(
        "/outbound",
        json={
            "order_codes": [first_order.code, second_order.code],
            "issued_date": timezone.localdate().isoformat(),
            "due_date": future_due_date.isoformat(),
            "payment_method_name": "Bank transfer",
            "external_code": "EXT-INV-001",
            "taxable_supply_date": timezone.localdate().isoformat(),
            "paid_date": None,
            "note": "Auto generated invoice",
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"].startswith("FV")
    assert data["customer"]["code"] == customer.code
    assert data["supplier"]["code"] == supplier.code
    assert data["currency"] == "CZK"
    assert data["payment_method"]["name"] == "Bank transfer"
    assert [order["code"] for order in data["outbound_orders"]] == [
        first_order.code,
        second_order.code,
    ]
    assert (
        data["outbound_orders"][0]["items"][0]["product"]["code"] == first_product.code
    )
    assert (
        data["outbound_orders"][1]["items"][0]["product"]["code"] == second_product.code
    )

    first_order.refresh_from_db()
    second_order.refresh_from_db()
    assert first_order.invoice_id is not None
    assert first_order.invoice_id == second_order.invoice_id
    assert first_order.state == OutboundOrderState.INVOICED
    assert second_order.state == OutboundOrderState.INVOICED


def test_create_outbound_invoice_uses_customer_default_payment_method(db) -> None:
    client = TestClient(routes)
    payment_method = InvoicePaymentMethodFactory.it(name="Bank transfer")
    customer = CustomerFactory(default_payment_method=payment_method)
    supplier = CustomerFactory(is_self=True)
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    WarehouseOrderOutFactory.it(
        order=order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )

    response = client.post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": "2026-04-01",
            "due_date": "2026-04-15",
            "taxable_supply_date": "2026-04-01",
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["payment_method"]["name"] == payment_method.name
    assert data["supplier"]["code"] == supplier.code


@pytest.mark.parametrize("invoice_due_days", [0, 21])
def test_create_outbound_invoice_uses_customer_default_due_days_when_due_date_missing(
    db,
    invoice_due_days: int,
) -> None:
    client = TestClient(routes)
    payment_method = InvoicePaymentMethodFactory.it(name="Bank transfer")
    customer = CustomerFactory(
        default_payment_method=payment_method,
        invoice_due_days=invoice_due_days,
    )
    CustomerFactory(is_self=True)
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    WarehouseOrderOutFactory.it(
        order=order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )

    issued_date = date(2026, 4, 1)

    response = client.post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": issued_date.isoformat(),
            "taxable_supply_date": issued_date.isoformat(),
        },
    )

    assert response.status_code == 200
    assert (
        response.json()["data"]["due_date"]
        == (issued_date + timedelta(days=invoice_due_days)).isoformat()
    )


def test_create_outbound_invoice_rejects_mixed_customers(db) -> None:
    client = TestClient(routes)
    first_order = OutboundOrderFactory.it(
        invoice=None,
        currency="CZK",
        state=OutboundOrderState.SUBMITTED,
    )
    second_order = OutboundOrderFactory.it(
        invoice=None,
        currency="CZK",
        state=OutboundOrderState.SUBMITTED,
    )
    WarehouseOrderOutFactory.it(
        order=first_order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )
    WarehouseOrderOutFactory.it(
        order=second_order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )

    with pytest.raises(WarehouseItemBadRequestError, match="same customer"):
        client.post(
            "/outbound",
            json={
                "order_codes": [first_order.code, second_order.code],
                "issued_date": "2026-04-01",
                "due_date": "2026-04-15",
                "payment_method_name": "Bank transfer",
                "taxable_supply_date": "2026-04-01",
            },
        )


def test_create_outbound_invoice_requires_completed_warehouse_order(db) -> None:
    client = TestClient(routes)
    CustomerFactory(is_self=True)
    order = OutboundOrderFactory.it(
        invoice=None,
        currency="CZK",
        state=OutboundOrderState.SUBMITTED,
    )

    with pytest.raises(
        WarehouseItemBadRequestError, match="completed warehouse orders"
    ):
        client.post(
            "/outbound",
            json={
                "order_codes": [order.code],
                "issued_date": "2026-04-01",
                "due_date": "2026-04-15",
                "payment_method_name": "Bank transfer",
                "taxable_supply_date": "2026-04-01",
            },
        )


@pytest.mark.parametrize(
    "states, allowed",
    [
        ([OutboundWarehouseOrderState.COMPLETED], True),
        (
            [
                OutboundWarehouseOrderState.COMPLETED,
                OutboundWarehouseOrderState.CANCELLED,
            ],
            True,
        ),
        (
            [
                OutboundWarehouseOrderState.CANCELLED,
                OutboundWarehouseOrderState.COMPLETED,
                OutboundWarehouseOrderState.COMPLETED,
            ],
            True,
        ),
        ([OutboundWarehouseOrderState.CANCELLED], False),
        (
            [
                OutboundWarehouseOrderState.STARTED,
                OutboundWarehouseOrderState.CANCELLED,
            ],
            False,
        ),
        (
            [
                OutboundWarehouseOrderState.PENDING,
                OutboundWarehouseOrderState.COMPLETED,
            ],
            False,
        ),
    ],
)
def test_create_outbound_invoice_ignores_cancelled_warehouse_orders(
    db, states, allowed
) -> None:
    client = TestClient(routes)
    CustomerFactory(is_self=True)
    order = OutboundOrderFactory.it(
        invoice=None, currency="CZK", state=OutboundOrderState.SENT
    )
    OutboundOrderItemFactory.it(order=order)
    for state in states:
        WarehouseOrderOutFactory.it(order=order, state=state)
    payload = {
        "order_codes": [order.code],
        "issued_date": "2026-04-01",
        "due_date": "2026-04-15",
        "payment_method_name": "Bank transfer",
        "taxable_supply_date": "2026-04-01",
    }

    if allowed:
        assert client.post("/outbound", json=payload).status_code == 200
    else:
        with pytest.raises(
            WarehouseItemBadRequestError, match="completed warehouse orders"
        ):
            client.post("/outbound", json=payload)


def test_get_invoice_returns_grouped_outbound_orders(db) -> None:
    client = TestClient(routes)
    customer = CustomerFactory()
    invoice = InvoiceFactory.it(customer=customer, supplier=None, currency="CZK")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK", invoice=invoice)
    product = StockProductFactory()
    OutboundOrderItemFactory(
        order=order,
        stock_product=product,
        amount=1,
        unit_price=99,
        total_price=99,
        index=0,
    )

    response = client.get(f"/{invoice.code}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"] == invoice.code
    assert len(data["outbound_orders"]) == 1
    assert data["outbound_orders"][0]["code"] == order.code


def test_update_invoice_moves_outbound_orders_to_waiting_for_payment(db) -> None:
    client = TestClient(routes)
    customer = CustomerFactory()
    supplier = CustomerFactory(is_self=True)
    invoice = InvoiceFactory.it(customer=customer, supplier=supplier, currency="CZK")
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=invoice,
        state=OutboundOrderState.INVOICED,
    )
    WarehouseOrderOutFactory.it(
        order=order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )
    payment_method = invoice.payment_method
    past_due_date = timezone.localdate() - timedelta(days=2)

    response = client.put(
        f"/{invoice.code}",
        data={
            "customer_code": customer.code,
            "supplier_code": supplier.code,
            "code": invoice.code,
            "issued_date": timezone.localdate().isoformat(),
            "due_date": past_due_date.isoformat(),
            "payment_method_name": str(payment_method),
            "external_code": invoice.external_code,
            "taxable_supply_date": timezone.localdate().isoformat(),
            "currency": "CZK",
            "note": "Past due invoice",
        },
    )

    assert response.status_code == 200
    order.refresh_from_db()
    assert order.state == OutboundOrderState.WAITING_FOR_PAYMENT
    assert response.json()["data"]["due_date"] == past_due_date.isoformat()


def test_update_invoice_accepts_multipart_put_with_document(
    db, settings, tmp_path, user
) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = "/media/"

    client = Client()
    client.force_login(user)
    customer = CustomerFactory()
    supplier = CustomerFactory(is_self=True)
    invoice = InvoiceFactory.it(customer=customer, supplier=supplier, currency="CZK")
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=invoice,
        state=OutboundOrderState.INVOICED,
    )
    WarehouseOrderOutFactory.it(
        order=order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )

    response = client.generic(
        "PUT",
        f"/api/v1/invoices/{invoice.code}",
        encode_multipart(
            BOUNDARY,
            {
                "customer_code": customer.code,
                "supplier_code": supplier.code,
                "code": invoice.code,
                "issued_date": "2026-04-01",
                "due_date": "2026-04-15",
                "payment_method_name": str(invoice.payment_method),
                "taxable_supply_date": "2026-04-01",
                "currency": "CZK",
                "note": "Updated over multipart PUT",
                "invoice_file": SimpleUploadedFile(
                    "invoice.pdf",
                    b"%PDF-1.4 updated over multipart PUT",
                    content_type="application/pdf",
                ),
            },
        ),
        content_type=MULTIPART_CONTENT,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"] == invoice.code
    assert data["note"] == "Updated over multipart PUT"
    assert data["document"]["name"] == "invoice.pdf"
    assert data["document"]["url"].endswith("invoice.pdf")


def test_mark_invoice_paid_moves_outbound_orders_to_completed_paid(db) -> None:
    client = TestClient(routes)
    customer = CustomerFactory()
    supplier = CustomerFactory(is_self=True)
    invoice = InvoiceFactory.it(
        customer=customer,
        supplier=supplier,
        currency="CZK",
        paid_date=None,
    )
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=invoice,
        state=OutboundOrderState.WAITING_FOR_PAYMENT,
    )
    WarehouseOrderOutFactory.it(
        order=order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )

    response = client.post(
        f"/{invoice.code}/mark-paid",
        json={"paid_date": timezone.localdate().isoformat()},
    )

    assert response.status_code == 200
    order.refresh_from_db()
    invoice.refresh_from_db()
    assert invoice.paid_date == timezone.localdate()
    assert order.state == OutboundOrderState.COMPLETED_PAID
    assert response.json()["data"]["paid_date"] == timezone.localdate().isoformat()


def test_get_invoice_returns_grouped_inbound_orders(db) -> None:
    client = TestClient(routes)
    supplier = CustomerFactory()
    customer = CustomerFactory(is_self=True)
    invoice = InvoiceFactory.it(customer=customer, supplier=supplier, currency="CZK")
    order = InboundOrderFactory.it(supplier=supplier, currency="CZK", invoice=invoice)
    product = StockProductFactory()
    InboundOrderItemFactory(
        order=order,
        stock_product=product,
        amount=2,
        unit_price=75,
        total_price=150,
        index=0,
    )

    response = client.get(f"/{invoice.code}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"] == invoice.code
    assert data["outbound_orders"] == []
    assert len(data["inbound_orders"]) == 1
    assert data["inbound_orders"][0]["code"] == order.code
    assert data["inbound_orders"][0]["items"][0]["product"]["name"] == product.name


def test_get_invoice_pdf_returns_pdf_document(db) -> None:
    # weasyprint needs system libs (pango); skip where they are missing (slim CI image)
    try:
        import weasyprint  # type: ignore  # noqa: F401
    except OSError as e:
        pytest.skip(f"weasyprint system libraries missing: {e}")
    client = TestClient(routes)
    customer = CustomerFactory(
        name="ACME s.r.o.",
        street="Ulice 1",
        postal_code="11000",
        city="Praha",
        identification="12345678",
        tax_identification="CZ12345678",
    )
    supplier = CustomerFactory(
        name="Dodavatel s.r.o.",
        street="Dlouha 2",
        postal_code="60200",
        city="Brno",
        identification="87654321",
        tax_identification="CZ87654321",
    )
    invoice = InvoiceFactory.it(customer=customer, supplier=supplier, currency="CZK")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK", invoice=invoice)
    product = StockProductFactory()
    OutboundOrderItemFactory(
        order=order, stock_product=product, total_price=100, unit_price=100
    )

    response = client.get(f"/{invoice.code}/pdf")

    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"payment_method_name": ""},
        {"issued_date": "2026-04-01"},
        {"payment_method_name": "  Cash  "},
    ],
)
def test_update_invoice_requires_only_code(db, extra) -> None:
    client = TestClient(routes)
    invoice = InvoiceFactory.it(currency="EUR", taxable_supply_date=None)

    response = client.put(f"/{invoice.code}", data={"code": invoice.code, **extra})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"] == invoice.code
    assert data["currency"] == "CZK"
    assert data["due_date"] is None
    assert data["taxable_supply_date"] is None
    assert data["issued_date"] == extra.get("issued_date")
    expected_method = extra.get("payment_method_name", "").strip()
    assert (data["payment_method"] or {}).get("name", "") == expected_method


def test_update_invoice_rejects_missing_code(db) -> None:
    client = TestClient(routes)
    invoice = InvoiceFactory.it()

    response = client.put(f"/{invoice.code}", data={})

    assert response.status_code == 422


def test_invoice_without_optional_fields_is_listed_and_rendered(db) -> None:
    client = TestClient(routes)
    invoice = InvoiceFactory.it(
        issued_date=None,
        due_date=None,
        taxable_supply_date=None,
        payment_method=None,
    )
    order = OutboundOrderFactory.it(invoice=invoice)

    listing = client.get("/outbound")
    detail = client.get(f"/{invoice.code}")
    html = client.get(f"/{invoice.code}/html")

    assert order.invoice == invoice
    assert listing.status_code == 200
    assert detail.status_code == 200
    assert detail.json()["data"]["payment_method"] is None
    assert html.status_code == 200


def _invoiceable_order(customer):
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    OutboundOrderItemFactory(
        order=order, amount=1, unit_price=10, total_price=10, index=0
    )
    return order


@pytest.mark.parametrize(
    ("order_count", "reverse", "duplicate", "codes", "expected"),
    [
        (1, False, False, None, "joined"),
        (3, False, False, None, "joined"),
        (3, True, False, None, "joined"),  # selection order is preserved
        (2, False, True, None, "joined"),  # duplicates are removed
        (2, False, False, "MY-CODES", "MY-CODES"),  # explicit value wins
        (2, False, False, "", ""),  # blank = explicit clear
    ],
)
def test_create_outbound_invoice_codes(
    db, order_count, reverse, duplicate, codes, expected
) -> None:
    CustomerFactory(is_self=True)
    customer = CustomerFactory()
    orders = [_invoiceable_order(customer) for _ in range(order_count)]
    order_codes = [order.code for order in orders]
    if reverse:
        order_codes.reverse()
    if duplicate:
        order_codes.append(order_codes[0])
    payload = {
        "order_codes": order_codes,
        "issued_date": "2026-04-01",
        "payment_method_name": "Bank transfer",
        "taxable_supply_date": "2026-04-01",
    }
    if codes is not None:
        payload["codes"] = codes

    response = TestClient(routes).post("/outbound", json=payload)

    assert response.status_code == 200
    if expected == "joined":
        expected = ", ".join(dict.fromkeys(order_codes))
    assert response.json()["data"]["codes"] == expected
    invoice = Invoice.objects.get(code=response.json()["data"]["code"])
    assert invoice.codes == expected
    detail = TestClient(routes).get(f"/{invoice.code}").json()["data"]
    assert detail["codes"] == expected


@pytest.mark.parametrize(
    ("old", "new"),
    [(None, "SO1, SO2"), ("SO1", "SO1, SO2"), ("SO1", None), ("SO1", "")],
)
def test_update_invoice_codes_is_persisted_and_audited(db, old, new) -> None:
    invoice = InvoiceFactory.it(currency="CZK", codes=old)
    data = {"code": invoice.code}
    if new is not None:
        data["codes"] = new

    response = TestClient(routes).put(f"/{invoice.code}", data=data)

    assert response.status_code == 200
    invoice.refresh_from_db()
    assert invoice.codes == new
    assert response.json()["data"]["codes"] == new
    logs = [
        log
        for log in AuditLog.objects.for_object(invoice)  # type: ignore
        if "codes" in (log.changes or {})
    ]
    assert len(logs) == 1
    assert logs[0].changes["codes"] == {"old": old, "new": new}


def test_invoice_list_exposes_codes(db) -> None:
    invoice = InvoiceFactory.it(currency="CZK", codes="SO1, SO2")
    OutboundOrderFactory.it(customer=invoice.customer, invoice=invoice)

    response = TestClient(routes).get("/outbound")

    assert response.status_code == 200
    assert [i["codes"] for i in response.json()["data"]] == ["SO1, SO2"]


def test_backfill_codes_migration(db) -> None:
    migration = import_module("apps.warehouse.migrations.0126_invoice_codes")
    customer = CustomerFactory()
    invoice = InvoiceFactory.it(customer=customer, currency="CZK", codes=None)
    empty_invoice = InvoiceFactory.it(customer=customer, currency="CZK", codes=None)
    first = OutboundOrderFactory.it(customer=customer, invoice=invoice)
    second = OutboundOrderFactory.it(customer=customer, invoice=invoice)

    migration.backfill_codes(apps, None)

    invoice.refresh_from_db()
    empty_invoice.refresh_from_db()
    assert invoice.codes == f"{first.code}, {second.code}"
    assert empty_invoice.codes is None


@pytest.mark.parametrize(
    ("order_codes", "explicit", "expected"),
    [
        (["EXT-A"], None, "EXT-A"),
        ([None, "EXT-B"], None, "EXT-B"),  # blank order skipped
        (["EXT-A", "EXT-B"], None, "EXT-A"),  # first wins
        ([None, None], None, None),
        ([""], None, None),
        (["EXT-A"], "CLIENT-1", "CLIENT-1"),  # explicit wins
        (["EXT-A"], "", "EXT-A"),  # blank falls back
        (["EXT-A"], "   ", "EXT-A"),  # whitespace falls back
        ([None], "  CLIENT-2 ", "CLIENT-2"),  # explicit is stripped
    ],
)
def test_create_outbound_invoice_external_code(
    db, order_codes, explicit, expected
) -> None:
    CustomerFactory(is_self=True)
    customer = CustomerFactory()
    orders = []
    for external_code in order_codes:
        order = _invoiceable_order(customer)
        order.external_code = external_code
        order.save()
        orders.append(order)
    payload = {
        "order_codes": [order.code for order in orders],
        "issued_date": "2026-04-01",
        "payment_method_name": "Bank transfer",
        "taxable_supply_date": "2026-04-01",
    }
    if explicit is not None:
        payload["external_code"] = explicit

    response = TestClient(routes).post("/outbound", json=payload)

    assert response.status_code == 200
    assert response.json()["data"]["external_code"] == expected
    assert Invoice.objects.get().external_code == expected


# --- bank account inheritance ---------------------------------------------------


def test_invoice_inherits_bank_account_from_payment_method(db) -> None:
    client = TestClient(routes)
    account = BankAccountFactory.it(name="Fio")
    method = InvoicePaymentMethodFactory.it(bank_account=account)
    invoice = InvoiceFactory.it(payment_method=method, bank_account=None)

    data = client.get(f"/{invoice.code}").json()["data"]

    assert data["bank_account"] is None
    assert data["effective_bank_account"]["name"] == "Fio"


def test_invoice_bank_account_override_wins(db) -> None:
    client = TestClient(routes)
    method = InvoicePaymentMethodFactory.it(bank_account=BankAccountFactory.it())
    override = BankAccountFactory.it(name="Override")
    invoice = InvoiceFactory.it(payment_method=method, bank_account=override)

    data = client.get(f"/{invoice.code}").json()["data"]

    assert data["bank_account"]["name"] == "Override"
    assert data["effective_bank_account"]["name"] == "Override"


def test_invoice_without_any_bank_account(db) -> None:
    client = TestClient(routes)
    invoice = InvoiceFactory.it(
        payment_method=InvoicePaymentMethodFactory.it(name="Cash")
    )

    data = client.get(f"/{invoice.code}").json()["data"]

    assert data["effective_bank_account"] is None


def test_update_invoice_sets_and_clears_bank_account_with_audit(db) -> None:
    client = TestClient(routes)
    account = BankAccountFactory.it(name="Fio")
    invoice = InvoiceFactory.it()

    res = client.put(
        f"/{invoice.code}", data={"code": invoice.code, "bank_account_id": account.id}
    )
    assert res.status_code == 200
    assert res.json()["data"]["bank_account"]["id"] == account.id
    audit = AuditLog.objects.filter(changes__has_key="bank_account").first()
    assert audit is not None
    assert audit.changes["bank_account"]["new"] == "Fio"

    res = client.put(f"/{invoice.code}", data={"code": invoice.code})
    assert res.json()["data"]["bank_account"] is None


def test_update_invoice_rejects_unknown_bank_account(db) -> None:
    client = TestClient(routes)
    invoice = InvoiceFactory.it()

    with pytest.raises(WarehouseItemBadRequestError):
        client.put(
            f"/{invoice.code}", data={"code": invoice.code, "bank_account_id": 9999}
        )


def test_create_outbound_invoice_with_bank_account_override(db) -> None:
    client = TestClient(routes)
    customer = CustomerFactory()
    CustomerFactory(is_self=True)
    account = BankAccountFactory.it(name="Override")
    order = OutboundOrderFactory.it(
        customer=customer,
        currency="CZK",
        invoice=None,
        state=OutboundOrderState.SUBMITTED,
    )
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )

    response = client.post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": "2026-04-01",
            "due_date": "2026-04-15",
            "taxable_supply_date": "2026-04-01",
            "payment_method_name": "Cash",
            "bank_account_id": account.id,
        },
    )

    assert response.status_code == 200
    assert response.json()["data"]["effective_bank_account"]["name"] == "Override"


def _outbound_invoice(**kwargs) -> Invoice:
    customer = CustomerFactory()
    supplier = Customer.objects.filter(is_self=True).first() or CustomerFactory(
        is_self=True
    )
    invoice = InvoiceFactory.it(customer=customer, supplier=supplier, **kwargs)
    order = OutboundOrderFactory.it(
        customer=customer,
        invoice=invoice,
        state=OutboundOrderState.WAITING_FOR_PAYMENT,
    )
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    return invoice


@pytest.mark.parametrize(
    ("duzp", "paid", "expected"),
    [
        (None, None, "awaiting_payment"),
        (date(2026, 4, 1), None, "awaiting_payment"),
        (date(2026, 4, 1), date(2026, 4, 5), "paid"),
        (None, date(2026, 4, 5), "paid"),
    ],
)
def test_invoice_status_is_derived(db, duzp, paid, expected) -> None:
    client = TestClient(routes)
    invoice = _outbound_invoice(taxable_supply_date=duzp, paid_date=paid)

    detail = client.get(f"/{invoice.code}")
    listing = client.get("/outbound")

    assert detail.json()["data"]["status"] == expected
    assert [i["status"] for i in listing.json()["data"]] == [expected]


def _invoicable_order() -> str:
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
    OutboundOrderItemFactory(
        order=order,
        stock_product=StockProductFactory(),
        amount=1,
        unit_price=10,
        total_price=10,
        index=0,
    )
    return order.code


@pytest.mark.parametrize("duzp", ["2026-03-30", "2026-04-01", "2025-12-31"])
def test_create_outbound_invoice_stores_given_duzp(db, duzp) -> None:
    client = TestClient(routes)

    response = client.post(
        "/outbound",
        json={
            "order_codes": [_invoicable_order()],
            "issued_date": "2026-04-01",
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": duzp,
        },
    )

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["taxable_supply_date"] == duzp
    assert data["status"] == "awaiting_payment"


@pytest.mark.parametrize("body", [{}, {"taxable_supply_date": None}])
def test_create_outbound_invoice_requires_duzp(db, body) -> None:
    client = TestClient(routes)

    response = client.post(
        "/outbound",
        json={
            "order_codes": [_invoicable_order()],
            "issued_date": "2026-04-01",
            **body,
        },
    )

    assert response.status_code == 422
    assert Invoice.objects.count() == 0


@pytest.mark.parametrize("method", ["post", "put"])
def test_confirm_endpoint_is_gone(db, method) -> None:
    client = TestClient(routes)
    invoice = _outbound_invoice(taxable_supply_date=date(2026, 4, 1))

    with pytest.raises(Exception, match="Cannot resolve"):
        getattr(client, method)(f"/{invoice.code}/confirm", json={})


@pytest.mark.parametrize(
    "duzp",
    [None, date(2026, 4, 1)],
)
def test_mark_paid_works_without_any_prior_step(db, duzp) -> None:
    client = TestClient(routes)
    invoice = _outbound_invoice(taxable_supply_date=duzp)

    response = client.post(
        f"/{invoice.code}/mark-paid", json={"paid_date": "2026-03-20"}
    )

    assert response.status_code == 200, response.content
    invoice.refresh_from_db()
    assert invoice.taxable_supply_date == duzp
    assert invoice.paid_date == date(2026, 3, 20)
    assert response.json()["data"]["status"] == "paid"


def test_update_invoice_changes_duzp_freely(db) -> None:
    client = TestClient(routes)
    invoice = InvoiceFactory.it(taxable_supply_date=date(2026, 4, 1))

    response = client.put(
        f"/{invoice.code}",
        data={"code": invoice.code, "taxable_supply_date": "2026-05-02"},
    )

    assert response.status_code == 200, response.content
    invoice.refresh_from_db()
    assert invoice.taxable_supply_date == date(2026, 5, 2)


def test_invoice_without_duzp_prints_today(db) -> None:
    from apps.warehouse.core.services.document_data import _build_invoice

    legacy = _outbound_invoice(taxable_supply_date=None)
    dated = _outbound_invoice(taxable_supply_date=date(2026, 4, 1))

    assert _build_invoice(legacy.code).header["taxable_supply_date"] == (
        timezone.localdate()
    )
    assert _build_invoice(dated.code).header["taxable_supply_date"] == date(
        2026, 4, 1
    )


def _completed_issue_note(order, completed: str | None, state) -> None:
    WarehouseOrderOutFactory.it(
        order=order,
        state=state,
        completed_date=(
            timezone.make_aware(datetime.fromisoformat(completed)) if completed else None
        ),
    )


def test_backfill_duzp_migration(db) -> None:
    migration = import_module(
        "apps.warehouse.migrations.0153_backfill_invoice_taxable_supply_date"
    )
    customer = CustomerFactory()
    done = OutboundWarehouseOrderState.COMPLETED
    cancelled = OutboundWarehouseOrderState.CANCELLED

    # the latest completed issue note wins, cancelled ones are ignored
    latest = InvoiceFactory.it(
        customer=customer, taxable_supply_date=None, issued_date=date(2026, 4, 30)
    )
    order = OutboundOrderFactory.it(customer=customer, invoice=latest)
    _completed_issue_note(order, "2026-04-02T10:00:00", done)
    _completed_issue_note(order, "2026-04-10T10:00:00", done)
    _completed_issue_note(order, "2026-04-20T10:00:00", cancelled)
    # nothing completed -> issued date
    pending = InvoiceFactory.it(
        customer=customer, taxable_supply_date=None, issued_date=date(2026, 5, 1)
    )
    _completed_issue_note(
        OutboundOrderFactory.it(customer=customer, invoice=pending),
        None,
        OutboundWarehouseOrderState.PENDING,
    )
    # already dated -> untouched
    dated = InvoiceFactory.it(
        customer=customer, taxable_supply_date=date(2026, 1, 1)
    )
    _completed_issue_note(
        OutboundOrderFactory.it(customer=customer, invoice=dated),
        "2026-06-01T10:00:00",
        done,
    )

    migration.backfill_duzp(apps, None)

    for invoice in (latest, pending, dated):
        invoice.refresh_from_db()
    assert latest.taxable_supply_date == date(2026, 4, 10)
    assert pending.taxable_supply_date == date(2026, 5, 1)
    assert dated.taxable_supply_date == date(2026, 1, 1)
