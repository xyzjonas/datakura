from datetime import timedelta
from html import escape
from io import BytesIO
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from ninja.testing import TestClient
from PIL import Image

from apps.warehouse.api.routes.inbound_orders import routes
from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseOrderNotEditableError
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.orders import InboundOrder, InboundOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import InboundOrderFactory, InvoiceFactory
from apps.warehouse.tests.factories.order import InboundOrderItemFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import InboundWarehouseOrderFactory


def _build_add_item_payload(_order: InboundOrder) -> dict[str, Any]:
    product = StockProductFactory.it()
    return {
        "product_code": product.code,
        "product_name": product.name,
        "amount": 2,
        "total_price": 20,
    }


def test_get_inbound_order_audits(db) -> None:
    client = TestClient(routes)
    order = InboundOrderFactory.it()

    older_log = audit_service.add_entry(
        order,
        action=AuditAction.CREATE,
        reason=AuditMessages.ORDER_CREATED.CS,
    )
    newer_log = audit_service.add_entry(
        order,
        action=AuditAction.UPDATE,
        reason=AuditMessages.ORDER_UPDATED.CS,
    )

    now = timezone.now()
    AuditLog.objects.filter(pk=older_log.pk).update(created=now - timedelta(minutes=10))  # type: ignore
    AuditLog.objects.filter(pk=newer_log.pk).update(created=now)  # type: ignore

    res = client.get(f"/{order.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 2
    assert data[0]["source"] == "audit"
    assert data[0]["action"] == AuditAction.UPDATE
    assert data[1]["action"] == AuditAction.CREATE


def test_get_inbound_order_audits_formats_transition_state_labels(db) -> None:
    client = TestClient(routes)
    order = InboundOrderFactory.it(state=InboundOrderState.DRAFT)

    audit_service.add_entry(
        order,
        action=AuditAction.TRANSITION,
        reason=AuditMessages.INBOUND_ORDER_STATE_CHANGED.CS.format(
            old_state=InboundOrderState.DRAFT,
            new_state=InboundOrderState.RECEIVING,
        ),
        changes={
            "state": {
                "old": InboundOrderState.DRAFT,
                "new": InboundOrderState.RECEIVING,
            }
        },
    )

    res = client.get(f"/{order.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data[0]["reason"] == (
        "Stav příchozí objednávky se změnil z 'Draft' na 'Receiving'"
    )
    assert data[0]["changes"]["state"] == {"old": "Draft", "new": "Receiving"}


def test_get_inbound_orders_filter_by_stock_product_code(db) -> None:
    client = TestClient(routes)
    shared_product = StockProductFactory()
    other_product = StockProductFactory()

    matching_order = InboundOrderFactory.it(code="ORD-MATCH-0001")
    non_matching_order = InboundOrderFactory.it(code="ORD-OTHER-0001")

    InboundOrderItemFactory(order=matching_order, stock_product=shared_product)
    InboundOrderItemFactory(order=non_matching_order, stock_product=other_product)

    res = client.get(f"/?stock_product_code={shared_product.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    assert data[0]["code"] == matching_order.code


def test_get_inbound_orders_filter_by_stock_product_code_and_search_term(db) -> None:
    client = TestClient(routes)
    shared_product = StockProductFactory()
    secondary_product = StockProductFactory()

    matching_order = InboundOrderFactory.it(code="ORD-MATCH-0002")
    same_product_different_search = InboundOrderFactory.it(code="ORD-DIFF-0002")
    same_search_different_product = InboundOrderFactory.it(code="ORD-MATCH-0999")

    InboundOrderItemFactory(order=matching_order, stock_product=shared_product)
    InboundOrderItemFactory(
        order=same_product_different_search, stock_product=shared_product
    )
    InboundOrderItemFactory(
        order=same_search_different_product, stock_product=secondary_product
    )

    res = client.get(
        f"/?stock_product_code={shared_product.code}&search_term=match-0002"
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    assert data[0]["code"] == matching_order.code


def test_get_inbound_order_includes_invoice(db, settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = "/media/"

    invoice = InvoiceFactory.it(code="INV-API-0001")
    invoice.document.save(
        "invoice.pdf",
        SimpleUploadedFile(
            "invoice.pdf",
            b"%PDF-1.4 api test invoice",
            content_type="application/pdf",
        ),
        save=True,
    )
    order = InboundOrderFactory.it(invoice=invoice)
    client = TestClient(routes)

    res = client.get(f"/{order.code}")

    assert res.status_code == 200
    invoice_data = res.json()["data"]["invoice"]
    assert invoice_data["code"] == invoice.code
    assert invoice_data["payment_method"]["name"] == str(invoice.payment_method)
    assert invoice_data["document"]["name"] == "invoice.pdf"
    assert invoice_data["document"]["url"].endswith("invoice.pdf")


def test_store_inbound_order_invoice(db) -> None:
    client = TestClient(routes)
    order = InboundOrderFactory.it()
    self_customer = CustomerFactory(is_self=True)

    res = client.post(
        f"/{order.code}/invoice",
        data={
            "code": "INV-POST-0001",
            "issued_date": "2026-04-01",
            "due_date": "2026-04-15",
            "payment_method_name": "Bank transfer",
            "external_code": "POST-EXT-001",
            "taxable_supply_date": "2026-04-01",
            "currency": "CZK",
            "note": "Stored through API",
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["invoice"]["code"].startswith("FP")  # typed code is ignored
    assert data["invoice"]["customer"]["code"] == self_customer.code
    assert data["invoice"]["payment_method"]["name"] == "Bank transfer"
    assert data["invoice"]["document"] is None


def test_store_inbound_order_invoice_stores_uploaded_document(
    db, settings, tmp_path
) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = "/media/"

    client = TestClient(routes)
    order = InboundOrderFactory.it()
    self_customer = CustomerFactory(is_self=True)

    res = client.post(
        f"/{order.code}/invoice",
        data={
            "code": "INV-POST-0002",
            "issued_date": "2026-04-01",
            "due_date": "2026-04-15",
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": "2026-04-01",
            "currency": "CZK",
        },
        FILES={
            "invoice_file": SimpleUploadedFile(
                "invoice.pdf",
                b"%PDF-1.4 uploaded by api",
                content_type="application/pdf",
            )
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["invoice"]["code"].startswith("FP")
    assert data["invoice"]["customer"]["code"] == self_customer.code
    assert data["invoice"]["document"]["name"] == "invoice.pdf"
    assert data["invoice"]["document"]["url"].endswith("invoice.pdf")


def test_store_inbound_order_invoice_replaces_existing_document(
    db, settings, tmp_path
) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = "/media/"

    self_customer = CustomerFactory(is_self=True)
    invoice = InvoiceFactory.it(code="INV-POST-0003")
    invoice.document.save(
        "old.pdf",
        SimpleUploadedFile(
            "old.pdf",
            b"%PDF-1.4 old document",
            content_type="application/pdf",
        ),
        save=True,
    )
    order = InboundOrderFactory.it(invoice=invoice)
    client = TestClient(routes)

    res = client.post(
        f"/{order.code}/invoice",
        data={
            "code": "INV-POST-0003",
            "issued_date": "2026-04-01",
            "due_date": "2026-04-15",
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": "2026-04-01",
            "currency": "CZK",
        },
        FILES={
            "invoice_file": SimpleUploadedFile(
                "new.pdf",
                b"%PDF-1.4 replacement document",
                content_type="application/pdf",
            )
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["invoice"]["code"] == "INV-POST-0003"
    assert data["invoice"]["customer"]["code"] == self_customer.code
    assert data["invoice"]["document"]["name"] == "new.pdf"
    assert data["invoice"]["document"]["url"].endswith("new.pdf")


def test_update_inbound_order_item_without_index_keeps_existing_index(db) -> None:
    client = TestClient(routes)
    order = InboundOrderFactory.it()
    product = StockProductFactory()

    add_res = client.post(
        f"/{order.code}/items",
        json={
            "product_code": product.code,
            "product_name": product.name,
            "amount": 2,
            "total_price": 20,
            "index": 3,
        },
    )
    assert add_res.status_code == 200
    assert add_res.json()["data"]["index"] == 3

    update_res = client.put(
        f"/{order.code}/items/3",
        json={
            "product_code": product.code,
            "product_name": product.name,
            "amount": 4,
            "total_price": 48,
        },
    )

    assert update_res.status_code == 200
    assert update_res.json()["data"]["index"] == 3


def test_update_inbound_order_allows_submitted_order_without_warehouse_order(
    db,
) -> None:
    client = TestClient(routes)
    supplier = CustomerFactory()
    order = InboundOrderFactory.it(state=InboundOrderState.SUBMITTED)

    res = client.put(
        f"/{order.code}",
        json={
            "currency": "EUR",
            "description": "Still editable",
            "external_code": "EDIT-001",
            "supplier_code": supplier.code,
            "supplier_name": supplier.name,
        },
    )

    assert res.status_code == 200
    assert res.json()["data"]["description"] == "Still editable"
    assert res.json()["data"]["state"] == InboundOrderState.get_label(
        InboundOrderState.SUBMITTED
    )


@pytest.mark.parametrize(
    ("method", "path_suffix", "payload_factory"),
    [
        (
            "put",
            "",
            lambda order: {
                "currency": "EUR",
                "description": "Blocked update",
                "external_code": "EDIT-002",
                "supplier_code": order.supplier.code,
                "supplier_name": order.supplier.name,
            },
        ),
        (
            "post",
            "/items",
            _build_add_item_payload,
        ),
        (
            "put",
            "/items/{item_index}",
            lambda order: {
                "product_code": order.items.first().stock_product.code,
                "product_name": order.items.first().stock_product.name,
                "amount": 4,
                "total_price": 48,
            },
        ),
        (
            "delete",
            "/items/{item_index}",
            lambda order: None,
        ),
        (
            "post",
            "/invoice",
            lambda order: {
                "code": "INV-POST-LOCKED",
                "issued_date": "2026-04-01",
                "due_date": "2026-04-15",
                "payment_method_name": "Bank transfer",
                "taxable_supply_date": "2026-04-01",
                "currency": "CZK",
            },
        ),
    ],
)
def test_inbound_order_mutation_routes_block_after_warehouse_order_created(
    db,
    method: str,
    path_suffix: str,
    payload_factory,
) -> None:
    client = TestClient(routes)
    order = InboundOrderFactory.it(state=InboundOrderState.SUBMITTED)
    item = InboundOrderItemFactory.it(order=order)
    InboundWarehouseOrderFactory(order=order)

    path = f"/{order.code}{path_suffix}"
    if "{item_index}" in path:
        path = path.format(item_index=item.index)

    kwargs = {}
    payload = payload_factory(order)
    if payload is not None:
        kwargs["json" if path_suffix != "/invoice" else "data"] = payload

    with pytest.raises(WarehouseOrderNotEditableError, match="read only"):
        getattr(client, method)(path, **kwargs)


def test_get_inbound_orders_filter_by_supplier_code_all_states(db) -> None:
    client = TestClient(routes)
    supplier = CustomerFactory.it()
    for state in InboundOrderState:
        InboundOrderFactory.it(supplier=supplier, state=state)
    InboundOrderFactory.it(state=InboundOrderState.SUBMITTED)  # other supplier

    res = client.get(
        f"/?supplier_code={supplier.code}&include_all=true&page=1&page_size=4"
    )

    data = res.json()
    assert data["count"] == len(InboundOrderState)
    assert len(data["data"]) == 4
    assert {o["supplier"]["code"] for o in data["data"]} == {supplier.code}


def test_get_inbound_orders_unknown_supplier_code_is_empty(db) -> None:
    client = TestClient(routes)
    InboundOrderFactory.it(state=InboundOrderState.SUBMITTED)

    assert client.get("/?supplier_code=nope").json()["data"] == []


def test_get_inbound_order_html_is_self_contained(db, settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings_service.set_logo(
        SimpleUploadedFile("l.png", _png_bytes(), content_type="image/png")
    )
    client = TestClient(routes)
    order = InboundOrderFactory.it()

    response = client.get(f"/{order.code}/html")

    assert response.status_code == 200
    html = response.content.decode()
    assert order.code in html
    # nothing fetched from a CDN / third-party host
    assert "cdn.jsdelivr.net" not in html
    assert 'href="http' not in html
    assert 'src="http' not in html
    # the configured logo is inlined
    assert 'src="data:image/png;base64,' in html
    assert ".is-flex" in html  # Bulma inlined


def test_get_inbound_order_html_without_logo(db) -> None:
    client = TestClient(routes)
    order = InboundOrderFactory.it()

    html = client.get(f"/{order.code}/html").content.decode()

    assert order.code in html
    assert "<img" not in html


@pytest.mark.parametrize(
    "buyer",
    [
        {},
        {
            "BUYER_NAME": "Acme Buyer s.r.o.",
            "BUYER_ADDRESS": "Main St 1, Prague",
            "BUYER_ICO": "12345678",
            "BUYER_DIC": "CZ12345678",
            "BUYER_DELIVERY_ADDRESS": "Dock 7, Brno",
            "BUYER_REGISTRATION_NOTE": "Registered at court X",
        },
        {"BUYER_NAME": "Only Name", "BUYER_ICO": "<b>1</b>"},
    ],
    ids=["unset", "all-set", "partial-escaped"],
)
def test_get_inbound_order_html_buyer_block(db, settings, buyer) -> None:
    for key in (
        "BUYER_NAME",
        "BUYER_ADDRESS",
        "BUYER_ICO",
        "BUYER_DIC",
        "BUYER_DELIVERY_ADDRESS",
        "BUYER_REGISTRATION_NOTE",
    ):
        setattr(settings, key, buyer.get(key, ""))
    order = InboundOrderFactory.it()

    html = TestClient(routes).get(f"/{order.code}/html").content.decode()

    for key, value in buyer.items():
        assert escape(value) in html
    assert ("Dodací adresa" in html) == bool(buyer.get("BUYER_DELIVERY_ADDRESS"))
    assert ("IČO: 12345678" in html) == bool(buyer.get("BUYER_ICO") == "12345678")
    assert "<b>1</b>" not in html


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, format="PNG")
    return buffer.getvalue()
