import io
import json
import re
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest
from ninja.testing import TestClient
from django.contrib.auth.models import User
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from apps.warehouse.api.routes.invoices import routes as invoice_routes
from apps.warehouse.core.services import payment_qr
from apps.warehouse.core.services.document_data import SPECS
from apps.warehouse.core.services.document_templates import default_layout
from apps.warehouse.models.document_template import DocumentTarget, DocumentTemplate
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.certification import CertificationFactory
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.manufacturing import (
    ManufacturingOrderFactory,
    ManufacturingOrderItemFactory,
    ManufacturingOrderItemInspectionFactory,
)
from apps.warehouse.tests.factories.packaging import (
    BatchFactory,
    PackageTypeFactory,
    certified_batch_barcode,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.models.orders import BankAccount
from apps.warehouse.tests.factories.order import (
    BankAccountFactory,
    CreditNoteCustomerFactory,
    CreditNoteCustomerItemFactory,
    CreditNoteSupplierFactory,
    CreditNoteSupplierItemFactory,
    InvoicePaymentMethodFactory,
    InvoiceFactory,
    InboundOrderFactory,
    InvoiceItemFactory,
    OutboundCalculationFactory,
    OutboundCalculationItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    InboundWarehouseOrderItemFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseOrderOutFactory,
)

URL = "/api/v1/document-templates"
PIXEL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@pytest.fixture
def admin_client(db, celery_inline) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


@pytest.fixture
def invoice_code(db) -> str:
    customer = CustomerFactory(name="ACME s.r.o.")
    invoice = InvoiceFactory.it(customer=customer, currency="CZK")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK", invoice=invoice)
    OutboundOrderItemFactory(order=order, total_price=100, unit_price=100)
    InvoiceItemFactory.it(invoice=invoice)
    return invoice.code


def _send(client: Client, method: str, url: str, body: dict | None = None):
    return getattr(client, method)(
        url, data=body or {}, content_type="application/json"
    )


class _PdfResult:
    """The outcome of a PDF job as if the PDF came back from a single request"""

    def __init__(self, status_code: int, content: bytes = b"") -> None:
        self.status_code = status_code
        self.content = content


def _pdf(client: Client, target: str, body: dict) -> _PdfResult:
    """Renders through the PDF job API: start, check the state, read the file"""
    started = _send(
        client,
        "post",
        "/api/v1/pdf-jobs",
        {"kind": "document_template", "target": target, **body},
    )
    if started.status_code != 202:
        return _PdfResult(started.status_code)
    job = client.get(f"/api/v1/pdf-jobs/{started.json()['data']['job_id']}").json()
    assert job["data"]["state"] == "succeeded", job
    return _PdfResult(
        200,
        (
            Path(settings.MEDIA_ROOT)
            / job["data"]["url"].removeprefix(settings.MEDIA_URL)
        ).read_bytes(),
    )


def _layout(target: str = "offer") -> dict:
    return default_layout(DocumentTarget(target)).model_dump(mode="json")


# --- permissions -------------------------------------------------------------


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", ""),
        ("get", "/offer"),
        ("put", "/offer"),
        ("delete", "/offer"),
        ("get", "/offer/records"),
        ("post", "/offer/preview"),
        ("post", "/apply-page"),
        ("get", "/export"),
        ("post", "/import"),
        ("post", "/import/preview"),
    ],
)
def test_anonymous_is_unauthorized(db, method, path) -> None:
    assert _send(Client(), method, f"{URL}{path}").status_code == 401


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", ""),
        ("put", "/offer"),
        ("delete", "/offer"),
        ("post", "/apply-page"),
        ("get", "/export"),
        ("post", "/import"),
        ("post", "/import/preview"),
    ],
)
def test_regular_user_is_forbidden(db, method, path) -> None:
    client = Client()
    client.force_login(cast(User, UserFactory()))

    assert _send(client, method, f"{URL}{path}").status_code == 403


# --- targets / get / save / reset ----------------------------------------------


def test_list_targets(admin_client) -> None:
    data = admin_client.get(URL).json()["data"]

    assert {t["target"] for t in data} == {t.value for t in DocumentTarget}
    assert all(t["is_default"] for t in data)


@pytest.mark.parametrize("target", [t.value for t in DocumentTarget])
def test_get_returns_default_layout_and_catalog(admin_client, target) -> None:
    response = admin_client.get(f"{URL}/{target}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["is_default"] is True
    assert data["layout"] == _layout(target)
    catalog = data["catalog"]
    assert {f["key"] for f in catalog["supplier_fields"]} >= {"name", "identification"}
    assert "code" in {f["key"] for f in catalog["header_fields"]}
    has_contact = "contact_name" in {f["key"] for f in catalog["customer_fields"]}
    assert has_contact is (
        target in {"offer", "outbound_order", "delivery_note", "issue_note"}
    )
    assert not any(f["key"].startswith("contact_") for f in catalog["supplier_fields"])
    # the default layout only uses attributes the catalog offers
    offered = {f["key"] for f in catalog["item_columns"]}
    assert {c["key"] for c in data["layout"]["items"]["columns"]} <= offered


def test_get_unknown_target_is_a_validation_error(admin_client) -> None:
    assert admin_client.get(f"{URL}/nope").status_code == 422


def test_save_get_and_reset(admin_client) -> None:
    layout = _layout()
    layout["items"]["columns"] = [{"key": "product_name", "label": "Zboží"}]
    layout["footer"] = {"enabled": True, "text": "Díky"}

    saved = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})
    assert saved.status_code == 200
    assert saved.json()["data"]["is_default"] is False

    loaded = admin_client.get(f"{URL}/offer").json()["data"]
    assert [c["key"] for c in loaded["layout"]["items"]["columns"]] == ["product_name"]
    assert loaded["layout"]["items"]["columns"][0]["label"] == "Zboží"
    assert loaded["layout"]["footer"] == {"enabled": True, "text": "Díky"}
    other = admin_client.get(f"{URL}/delivery_note").json()["data"]
    assert other["is_default"] is True

    reset = admin_client.delete(f"{URL}/offer")
    assert reset.status_code == 200
    assert reset.json()["data"]["is_default"] is True
    assert not DocumentTemplate.objects.exists()


def test_logo_top_right_defaults_to_false_and_roundtrips(admin_client) -> None:
    got = admin_client.get(f"{URL}/offer").json()["data"]
    assert got["layout"]["header"]["logo_top_right"] is False

    layout = _layout()
    layout["header"]["logo_top_right"] = True
    assert (
        _send(admin_client, "put", f"{URL}/offer", {"layout": layout}).status_code
        == 200
    )

    got = admin_client.get(f"{URL}/offer").json()["data"]
    assert got["layout"]["header"]["logo_top_right"] is True


@pytest.mark.parametrize("field", ["logo_left", "title_border"])
def test_new_header_flags_default_to_false_and_roundtrip(admin_client, field) -> None:
    got = admin_client.get(f"{URL}/offer").json()["data"]
    assert got["layout"]["header"][field] is False

    layout = _layout()
    layout["header"][field] = True
    assert (
        _send(admin_client, "put", f"{URL}/offer", {"layout": layout}).status_code
        == 200
    )

    got = admin_client.get(f"{URL}/offer").json()["data"]
    assert got["layout"]["header"][field] is True


@pytest.mark.parametrize("field", ["logo_left", "title_border"])
@pytest.mark.parametrize("value", ["nope", [], {}, 5])
def test_new_header_flags_must_be_boolean(admin_client, field, value) -> None:
    layout = _layout()
    layout["header"][field] = value

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == 422


@pytest.mark.parametrize("value", ["nope", [], {}, 5])
def test_logo_top_right_must_be_boolean(admin_client, value) -> None:
    layout = _layout()
    layout["header"]["logo_top_right"] = value

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == 422
    assert not DocumentTemplate.objects.exists()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda layout: layout["header"].update(left=[{"key": "bogus"}]),
        lambda layout: layout["header"].update(
            middle=[{"parts": [{"key": "name"}, {"key": "bogus"}]}]
        ),
        lambda layout: layout["header"].update(right=[{}]),  # key nor parts
        lambda layout: layout["header"].update(
            right=[{"key": "a", "parts": [{"key": "b"}]}]
        ),
        lambda layout: layout["supplier"].update(fields=[{"key": "contact_name"}]),
        lambda layout: layout["pagination"].update(position="middle"),
        lambda layout: layout["items"].update(columns=[]),
        lambda layout: layout["items"].update(summaries=[{"key": "nope"}]),
        lambda layout: layout["page"].update(font="comic-sans"),
    ],
    ids=[
        "unknown-key",
        "unknown-composite-part",
        "no-key-no-parts",
        "key-and-parts",
        "contact-on-supplier",
        "bad-page-number-position",
        "no-columns",
        "unknown-summary",
        "unknown-font",
    ],
)
def test_invalid_layout_is_not_saved(admin_client, mutate) -> None:
    layout = _layout()
    mutate(layout)

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == 422
    assert not DocumentTemplate.objects.exists()


@pytest.mark.parametrize(
    "image",
    [
        "https://example.com/logo.png",
        "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=",
        "data:text/html;base64,PGI+",
        "file:///etc/passwd",
        "data:image/png;base64," + "A" * 700_001,
    ],
    ids=["remote", "svg", "html", "file", "too-large"],
)
def test_logo_must_be_a_small_raster_data_url(admin_client, image) -> None:
    layout = _layout()
    layout["page"]["logo"] = image

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == 422


def test_label_length_and_field_count_limits(admin_client) -> None:
    layout = _layout()
    layout["header"]["title"] = "x" * 101

    assert (
        _send(admin_client, "put", f"{URL}/offer", {"layout": layout}).status_code
        == 422
    )


def test_save_with_valid_logo(admin_client) -> None:
    layout = _layout()
    layout["page"]["logo"] = PIXEL
    layout["header"]["right"] = [{"key": "logo", "show_label": False}]

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == 200
    assert response.json()["data"]["layout"]["page"]["logo"] == PIXEL


@pytest.mark.parametrize("block", ["header", "supplier", "customer"])
def test_logo_is_selectable_in_every_party_and_header_block(
    admin_client, block
) -> None:
    template = admin_client.get(f"{URL}/offer").json()["data"]

    assert "logo" in {f["key"] for f in template["catalog"][f"{block}_fields"]}


@pytest.mark.parametrize(
    "target, offered",
    [
        ("outbound_invoice", True),
        ("delivery_note", True),
        ("outbound_order", True),
        ("offer", True),
        ("goods_receipt", True),
        ("issue_note", True),
    ],
)
def test_tax_rate_is_selectable_item_column(admin_client, target, offered) -> None:
    template = admin_client.get(f"{URL}/{target}").json()["data"]

    columns = {f["key"]: f["label"] for f in template["catalog"]["item_columns"]}
    assert ("tax_rate" in columns) is offered
    if offered:
        assert columns["tax_rate"] == "Sazba DPH"
    assert "tax_rate" not in {c["key"] for c in template["layout"]["items"]["columns"]}


@pytest.mark.parametrize(
    "target, offered",
    [("issue_note", True), ("goods_receipt", False), ("offer", False)],
)
def test_issue_note_requirement_columns_are_offered(
    admin_client, target, offered
) -> None:
    template = admin_client.get(f"{URL}/{target}").json()["data"]

    keys = {f["key"] for f in template["catalog"]["item_columns"]}
    assert ({"certification", "package_type"} <= keys) is offered


@pytest.mark.parametrize(
    "target, offered",
    [("issue_note", True), ("goods_receipt", True), ("offer", False)],
)
def test_certification_column_is_offered(admin_client, target, offered) -> None:
    template = admin_client.get(f"{URL}/{target}").json()["data"]

    keys = {f["key"] for f in template["catalog"]["item_columns"]}
    assert ("certification" in keys) is offered


def _row_count(html: str, product) -> int:
    return html.count(product.code)


def _rendered(admin_client, target: str, record: str) -> str:
    response = _send(
        admin_client,
        "post",
        f"{URL}/{target}/preview",
        {"record_code": record, "layout": _layout(target)},
    )
    assert response.status_code == 200
    return response.json()["data"]


@pytest.mark.parametrize("target", ["issue_note", "delivery_note"])
@pytest.mark.parametrize("parent_rows", [1, 2, 3])
def test_rows_split_on_the_parent_order_print_as_distinct_rows(
    admin_client, target, parent_rows
) -> None:
    product = StockProductFactory()
    order = OutboundOrderFactory.it(currency="CZK")
    note = WarehouseOrderOutFactory.it(order=order)
    parents = [
        OutboundOrderItemFactory(order=order, stock_product=product, index=i)
        for i in range(parent_rows)
    ]
    for i in range(3):
        OutboundWarehouseOrderItemFactory(
            warehouse_order=note,
            stock_product=product,
            source_order_item=parents[i % parent_rows],
            index=i,
        )

    html = _rendered(admin_client, target, note.code)

    assert _row_count(html, product) == parent_rows


def test_delivery_note_has_only_items_still_on_the_vydejka(admin_client) -> None:
    kept, moved = StockProductFactory(), StockProductFactory()
    order = OutboundOrderFactory.it(currency="CZK")
    note = WarehouseOrderOutFactory.it(order=order)
    second_note = WarehouseOrderOutFactory.it(order=order)
    kept_item = OutboundOrderItemFactory(order=order, stock_product=kept, index=0)
    moved_item = OutboundOrderItemFactory(order=order, stock_product=moved, index=1)
    OutboundWarehouseOrderItemFactory(
        warehouse_order=note, stock_product=kept, source_order_item=kept_item, index=0
    )
    OutboundWarehouseOrderItemFactory(
        warehouse_order=second_note,
        stock_product=moved,
        source_order_item=moved_item,
        index=0,
    )

    first = _rendered(admin_client, "delivery_note", note.code)
    second = _rendered(admin_client, "delivery_note", second_note.code)

    assert (_row_count(first, kept), _row_count(first, moved)) == (1, 0)
    assert (_row_count(second, kept), _row_count(second, moved)) == (0, 1)


def test_delivery_note_of_an_order_code_has_all_rows(admin_client) -> None:
    """The pickup e-mail prints the delivery note of the whole order."""
    order = OutboundOrderFactory.it(currency="CZK")
    products = [StockProductFactory() for _ in range(2)]
    for i, product in enumerate(products):
        OutboundOrderItemFactory(order=order, stock_product=product, index=i)

    html = _rendered(admin_client, "delivery_note", order.code)

    assert all(_row_count(html, product) == 1 for product in products)


def test_goods_receipt_with_certification_column_renders(admin_client) -> None:
    receipt = InboundWarehouseOrderFactory.it()
    InboundWarehouseOrderItemFactory(
        warehouse_order=receipt,
        batch_barcode=certified_batch_barcode("ISO-9001"),
    )
    layout = _layout("goods_receipt")
    layout["items"]["columns"] += [{"key": "certification", "show_label": True}]

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt.code, "layout": layout},
    )

    assert response.status_code == 200
    assert "ISO-9001" in response.json()["data"]


def test_issue_note_with_requirement_columns_renders(admin_client) -> None:
    note = WarehouseOrderOutFactory.it()
    OutboundWarehouseOrderItemFactory(
        warehouse_order=note,
        source_order_item=OutboundOrderItemFactory(order=note.order),
        desired_package_type=PackageTypeFactory(name="B0100"),
        desired_batch=BatchFactory(certification=CertificationFactory(code="ISO-9001")),
    )
    layout = _layout("issue_note")
    layout["items"]["columns"] += [
        {"key": "certification", "show_label": True},
        {"key": "package_type", "show_label": True},
    ]

    response = _send(
        admin_client,
        "post",
        f"{URL}/issue_note/preview",
        {"record_code": note.code, "layout": layout},
    )

    assert response.status_code == 200
    html = response.json()["data"]
    assert "ISO-9001" in html and "B0100" in html


@pytest.mark.parametrize("block", ["item_columns", "summaries"])
def test_logo_is_not_offered_in_the_items_table(admin_client, block) -> None:
    template = admin_client.get(f"{URL}/offer").json()["data"]

    assert "logo" not in {f["key"] for f in template["catalog"][block]}


def test_catalog_lists_bundled_fonts_and_default_page_is_30px(admin_client) -> None:
    template = admin_client.get(f"{URL}/offer").json()["data"]

    fonts = {f["key"] for f in template["catalog"]["fonts"]}
    assert {"system", "roboto", "open-sans", "inter", "lato"} <= fonts
    page = template["layout"]["page"]
    assert [page[f"margin_{s}"] for s in ("top", "right", "bottom", "left")] == [30] * 4
    assert page["font"] == "system"
    assert page["font_size"] == 11


# --- records / preview / pdf -----------------------------------------------------


def test_records_search(admin_client, invoice_code) -> None:
    found = admin_client.get(f"{URL}/outbound_invoice/records").json()["data"]
    assert invoice_code in [r["code"] for r in found]

    filtered = admin_client.get(
        f"{URL}/outbound_invoice/records", {"q": "zzz-nothing"}
    ).json()["data"]
    assert filtered == []


def test_preview_renders_the_draft_layout(admin_client, invoice_code) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["title"] = "Draft invoice"

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code, "layout": layout},
    )

    assert response.status_code == 200
    html = response.json()["data"]
    assert "Draft invoice" in html and invoice_code in html
    assert not DocumentTemplate.objects.exists()


def test_preview_without_a_layout_uses_the_saved_one(
    admin_client, invoice_code
) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["title"] = "Saved invoice"
    _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})

    html = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code},
    ).json()["data"]

    assert "Saved invoice" in html


def test_preview_of_an_invalid_draft_is_rejected(admin_client, invoice_code) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["columns"] = [{"key": "nope"}]

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code, "layout": layout},
    )

    assert response.status_code == 422


def test_pdf_of_the_draft(admin_client, invoice_code) -> None:
    response = _pdf(
        admin_client,
        "outbound_invoice",
        {"record_code": invoice_code, "layout": _layout("outbound_invoice")},
    )

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def _record_code(target: str) -> str:
    if target == "issue_note":
        return WarehouseOrderOutFactory.it(order=OutboundOrderFactory.it()).code
    if target == "goods_receipt":
        return InboundWarehouseOrderFactory.it(order=InboundOrderFactory.it()).code
    return OutboundOrderFactory.it(currency="CZK").code


@pytest.mark.parametrize(
    "target", ["issue_note", "goods_receipt", "delivery_note", "outbound_order"]
)
def test_pdf_of_a_record_with_the_saved_layout(admin_client, target) -> None:
    code = _record_code(target)

    response = _pdf(admin_client, target, {"record_code": code})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


@pytest.mark.parametrize(
    "target", ["issue_note", "goods_receipt", "delivery_note", "outbound_order"]
)
def test_pdf_of_an_unknown_record_is_404(admin_client, target) -> None:
    response = _pdf(admin_client, target, {"record_code": "NOPE-1"})

    assert response.status_code == 404


def test_invoice_codes_are_a_header_field_and_rendered(admin_client) -> None:
    invoice = InvoiceFactory.it(currency="CZK", codes="SO001, SO002")
    template = admin_client.get(f"{URL}/outbound_invoice").json()["data"]
    assert {"key": "codes", "label": "Kódy"}.items() <= next(
        f for f in template["catalog"]["header_fields"] if f["key"] == "codes"
    ).items()
    layout = _layout("outbound_invoice")
    layout["header"]["left"].append({"key": "codes", "label": "Kódy"})

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice.code, "layout": layout},
    )

    assert response.status_code == 200
    assert "SO001, SO002" in response.json()["data"]


def test_invoice_pdf_endpoint_uses_the_saved_layout(admin_client, invoice_code) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["title"] = "Saved invoice"
    _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})

    html = admin_client.get(f"/api/v1/invoices/{invoice_code}/html")

    assert html.status_code == 200
    assert "Saved invoice" in html.content.decode()


def test_composite_barcode_and_pagination_round_trip_and_render(
    admin_client, invoice_code
) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["middle"] = [
        {
            "parts": [{"key": "issued_date"}, {"key": "due_date", "bold": True}],
            "direction": "column",
            "label": "Dates",
            "show_label": False,
        }
    ]
    layout["items"]["columns"] = [
        {"key": "product_code", "barcode": True, "show_label": False}
    ]
    layout["pagination"] = {"enabled": True, "position": "top-right"}

    saved = _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})
    assert saved.status_code == 200
    loaded = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"]
    assert [p["key"] for p in loaded["header"]["middle"][0]["parts"]] == [
        "issued_date",
        "due_date",
    ]
    assert loaded["header"]["middle"][0]["parts"][1]["bold"] is True
    assert loaded["header"]["middle"][0]["direction"] == "column"
    assert loaded["items"]["columns"][0]["barcode"] is True
    assert loaded["pagination"] == {"enabled": True, "position": "top-right"}

    html = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code},
    ).json()["data"]
    assert "@top-right { content: counter(page)" in html
    assert 'class="barcode"' in html.split("<tbody>")[1]


def test_styling_static_text_and_margins_round_trip(admin_client, invoice_code) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["right"] = [
        {"key": "printed_at", "label": "Vystaveno:", "bold": True, "muted": True},
        {"text": "Hello", "font_size": 20},
        {"key": "code", "barcode": True, "barcode_text": True, "font_size": 30},
    ]
    layout["page"] = {
        "margin_top": 0,
        "margin_right": 0,
        "margin_bottom": 0,
        "margin_left": 0,
    }

    assert (
        _send(
            admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout}
        ).status_code
        == 200
    )
    loaded = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"]
    assert loaded["page"] == {
        **layout["page"],
        "font": "system",
        "font_size": 11,
        "logo": None,
        "signature": None,
    }
    right = loaded["header"]["right"]
    assert right[0]["bold"] and right[0]["muted"]
    assert right[1]["text"] == "Hello" and right[1]["font_size"] == 20
    assert right[2]["barcode_text"] is True

    html = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code},
    ).json()["data"]
    assert "margin: 0px 0px 0px 0px;" in html
    assert "Vystaveno:" in html and "Hello" in html and "bc-text" in html


@pytest.mark.parametrize(
    "mutate",
    [
        lambda layout: layout["page"].update(margin_top=-1),
        lambda layout: layout["page"].update(margin_left=201),
        lambda layout: layout["page"].update(font_size=5),
        lambda layout: layout["page"].update(font_size=73),
        lambda layout: layout["text_top"].update(align="justify"),
        lambda layout: layout["header"].update(right=[{"key": "code", "font_size": 3}]),
        lambda layout: layout["header"].update(right=[{"text": ""}]),
    ],
    ids=[
        "negative-margin",
        "huge-margin",
        "tiny-base-font",
        "huge-base-font",
        "unknown-text-align",
        "tiny-font",
        "empty-static-text",
    ],
)
def test_invalid_styling_is_rejected(admin_client, mutate) -> None:
    layout = _layout()
    mutate(layout)

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == 422


# --- page settings shared by all documents ---------------------------------------


def _page_settings(**page) -> dict:
    layout = _layout()
    return {"page": {**layout["page"], **page}, "pagination": layout["pagination"]}


def test_apply_page_settings_to_all(admin_client) -> None:
    body = _page_settings(margin_top=12, font="inter", font_size=14, logo=PIXEL)
    body["pagination"] = {"enabled": True, "position": "top-left"}

    response = _send(admin_client, "post", f"{URL}/apply-page", body)

    assert response.status_code == 200
    data = response.json()["data"]
    assert {t["target"] for t in data} == {t.value for t in DocumentTarget}
    assert all(t["is_default"] is False for t in data)
    for target in DocumentTarget:
        layout = admin_client.get(f"{URL}/{target.value}").json()["data"]["layout"]
        assert layout["page"]["margin_top"] == 12
        assert layout["page"]["font"] == "inter"
        assert layout["page"]["font_size"] == 14
        assert layout["page"]["logo"] == PIXEL
        assert layout["pagination"] == {"enabled": True, "position": "top-left"}


@pytest.mark.parametrize(
    "page",
    [
        {"margin_top": -1},
        {"margin_left": 201},
        {"font": "comic-sans"},
        {"logo": "data:image/svg+xml;base64,AAAA"},
        {"logo": "not a data url"},
    ],
)
def test_apply_page_settings_validates(admin_client, page) -> None:
    response = _send(admin_client, "post", f"{URL}/apply-page", _page_settings(**page))

    assert response.status_code == 422
    assert DocumentTemplate.objects.count() == 0


def test_apply_page_settings_keeps_the_rest_of_the_layout(admin_client) -> None:
    layout = _layout("issue_note")
    layout["header"]["title"] = "Custom"
    _send(admin_client, "put", f"{URL}/issue_note", {"layout": layout})

    _send(admin_client, "post", f"{URL}/apply-page", _page_settings(margin_top=5))

    saved = admin_client.get(f"{URL}/issue_note").json()["data"]["layout"]
    assert saved["header"]["title"] == "Custom"
    assert saved["page"]["margin_top"] == 5


def test_outbound_order_target_is_served(admin_client) -> None:
    data = admin_client.get(f"{URL}/outbound_order").json()["data"]

    assert data["target"] == "outbound_order"
    assert data["is_default"] is True
    assert data["label"] == "Objednávka (OP)"


# --- export / import all -------------------------------------------------------


def _zip(files: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _entry(target: str = "offer", title: str = "Moje nabídka") -> str:
    layout = _layout(target)
    layout["header"]["title"] = title
    return json.dumps({"target": target, "layout": layout})


def _import(
    client: Client, content: bytes, name: str = "templates.zip", path: str = "/import"
):
    return client.post(f"{URL}{path}", {"file": SimpleUploadedFile(name, content)})


def _saved_titles() -> dict[str, str]:
    return {
        t.target: t.layout["header"]["title"] for t in DocumentTemplate.objects.all()
    }


def test_export_contains_only_customised_templates(admin_client) -> None:
    _send(admin_client, "put", f"{URL}/offer", {"layout": _layout("offer")})
    _send(admin_client, "put", f"{URL}/issue_note", {"layout": _layout("issue_note")})

    response = admin_client.get(f"{URL}/export")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    assert "document-templates.zip" in response["Content-Disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert sorted(archive.namelist()) == ["issue_note.json", "offer.json"]
        assert json.loads(archive.read("offer.json")) == {
            "target": "offer",
            "layout": _layout("offer"),
        }


def test_export_without_customisation_is_an_empty_zip(admin_client) -> None:
    response = admin_client.get(f"{URL}/export")

    assert response.status_code == 200
    assert zipfile.ZipFile(io.BytesIO(response.content)).namelist() == []


def test_export_then_import_roundtrip(admin_client) -> None:
    layout = _layout("offer")
    layout["page"]["logo"] = PIXEL
    layout["header"]["title"] = "Čau světe"
    _send(admin_client, "put", f"{URL}/offer", {"layout": layout})
    archive = admin_client.get(f"{URL}/export").content
    DocumentTemplate.objects.all().delete()

    response = _import(admin_client, archive)

    assert response.status_code == 200
    by_target = {t["target"]: t["is_default"] for t in response.json()["data"]}
    assert by_target["offer"] is False
    assert by_target["issue_note"] is True
    assert DocumentTemplate.objects.get(target="offer").layout == layout


def test_import_overwrites_existing_and_keeps_the_rest(admin_client) -> None:
    _send(admin_client, "put", f"{URL}/issue_note", {"layout": _layout("issue_note")})
    DocumentTemplate.objects.update_or_create(
        target="offer", defaults={"layout": _layout("offer")}
    )

    response = _import(admin_client, _zip({"offer.json": _entry("offer", "Nová")}))

    assert response.status_code == 200
    assert _saved_titles()["offer"] == "Nová"
    assert set(_saved_titles()) == {"offer", "issue_note"}


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"definitely not a zip",
        _zip({}),
        _zip({"offer.txt": _entry()}),
        _zip({"unknown.json": _entry()}),
        _zip({"../offer.json": _entry()}),
        _zip({"offer.json": "{not json"}),
        _zip({"offer.json": "[]"}),
        _zip({"offer.json": json.dumps({"target": "offer"})}),
        _zip({"offer.json": json.dumps({"target": "offer", "layout": "x"})}),
        _zip({"offer.json": json.dumps({"target": "offer", "layout": {}})}),
        _zip({"offer.json": _entry("issue_note")}),
    ],
    ids=[
        "empty",
        "not-a-zip",
        "empty-zip",
        "wrong-extension",
        "unknown-target",
        "path-traversal",
        "broken-json",
        "json-not-object",
        "missing-layout",
        "layout-not-object",
        "layout-incomplete",
        "target-mismatch",
    ],
)
@pytest.mark.parametrize("path", ["/import", "/import/preview"])
def test_import_rejects_invalid_archive(admin_client, content, path) -> None:
    response = _import(admin_client, content, path=path)

    assert response.status_code == 422
    assert DocumentTemplate.objects.count() == 0


def test_import_is_all_or_nothing(admin_client) -> None:
    unknown_field = json.loads(_entry("issue_note"))
    unknown_field["layout"]["supplier"]["fields"] = [{"key": "no_such_attribute"}]
    content = _zip(
        {"offer.json": _entry("offer"), "issue_note.json": json.dumps(unknown_field)}
    )

    response = _import(admin_client, content)

    assert response.status_code == 422
    assert DocumentTemplate.objects.count() == 0


def test_import_without_file_is_rejected(admin_client) -> None:
    assert admin_client.post(f"{URL}/import").status_code == 422


def test_import_preview_lists_documents_and_stores_nothing(admin_client) -> None:
    DocumentTemplate.objects.create(target="offer", layout=_layout("offer"))
    content = _zip(
        {"offer.json": _entry("offer"), "issue_note.json": _entry("issue_note")}
    )

    response = _import(admin_client, content, path="/import/preview")

    assert response.status_code == 200
    assert {t["target"]: t["is_default"] for t in response.json()["data"]} == {
        "offer": False,  # a custom layout would be overwritten
        "issue_note": True,
    }
    assert set(_saved_titles()) == {"offer"}
    assert _saved_titles()["offer"] != "Moje nabídka"


@pytest.mark.parametrize(
    "target",
    [t.value for t in DocumentTarget if "amount" in SPECS[t].fields_of("items")],
)
def test_item_catalog_offers_the_base_unit_amount(admin_client, target) -> None:
    res = admin_client.get(f"{URL}/{target}")

    items = {f["key"]: f for f in res.json()["data"]["catalog"]["item_columns"]}
    assert {"base_amount", "base_unit"} <= set(items)


# --- invoice title for several orders / order header --------------------------------


def _invoice_with_orders(*order_codes: str | None) -> str:
    invoice = InvoiceFactory.it(currency="CZK")
    for code in order_codes:
        InvoiceItemFactory.it(invoice=invoice, order_code=code)
    return invoice.code


def _preview(client: Client, target: str, code: str, layout: dict) -> str:
    response = _send(
        client,
        "post",
        f"{URL}/{target}/preview",
        {"record_code": code, "layout": layout},
    )
    assert response.status_code == 200
    return response.json()["data"]


def _title_of(html: str) -> str:
    return html.split('<h1 class="title">')[1].split("</h1>")[0]


@pytest.mark.parametrize(
    ("orders", "title_multi", "expected"),
    [
        (["ORD-1"], "Souhrnný", "Daňový doklad"),
        (["ORD-1", "ORD-1"], "Souhrnný", "Daňový doklad"),
        (["ORD-1", "ORD-2"], "Souhrnný", "Souhrnný"),
        (["ORD-1", "ORD-2", "ORD-3"], "Souhrnný", "Souhrnný"),
        (["ORD-1", "ORD-2"], "", "Daňový doklad"),
        (["ORD-1", None], "Souhrnný", "Daňový doklad"),
        ([None, None], "Souhrnný", "Daňový doklad"),
        ([], "Souhrnný", "Daňový doklad"),
    ],
)
def test_invoice_title_follows_the_number_of_orders(
    admin_client, orders, title_multi, expected
) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["title_multi"] = title_multi

    html = _preview(
        admin_client, "outbound_invoice", _invoice_with_orders(*orders), layout
    )

    assert _title_of(html) == expected


def test_default_invoice_layout_titles_and_order_header(admin_client) -> None:
    layout = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"]

    assert layout["header"]["title"] == "Daňový doklad"
    assert layout["header"]["title_multi"] == "Souhrnný daňový doklad"
    assert layout["items"]["order_header"]["enabled"] is True
    assert [f["key"] for f in layout["items"]["order_header"]["fields"]] == [
        "order_code"
    ]


@pytest.mark.parametrize("target", [t.value for t in DocumentTarget])
def test_order_header_is_offered_for_invoices_only(admin_client, target) -> None:
    template = admin_client.get(f"{URL}/{target}").json()["data"]

    keys = [f["key"] for f in template["catalog"]["order_header_fields"]]
    if target == "outbound_invoice":
        assert keys == [
            "order_code",
            "external_code",
            "items_count",
            "total_amount",
            "total_amount_with_tax",
        ]
        assert template["layout"]["items"]["order_header"]["enabled"] is True
    else:
        assert keys == []
        assert template["layout"]["items"]["order_header"]["enabled"] is False


def test_legacy_saved_layout_without_new_keys_loads(admin_client) -> None:
    layout = _layout("outbound_invoice")
    del layout["header"]["title_multi"]
    del layout["items"]["order_header"]
    DocumentTemplate.objects.create(target="outbound_invoice", layout=layout)

    saved = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"]

    assert saved["header"]["title_multi"] == ""
    assert saved["items"]["order_header"] == {
        "enabled": False,
        "fields": [],
        "align": "left",
    }
    code = _invoice_with_orders("ORD-1", "ORD-2")
    html = _preview(admin_client, "outbound_invoice", code, saved)
    assert "order-row" not in html.split("<body>")[1]
    assert _title_of(html) == "Daňový doklad"


def test_order_header_groups_items_by_order(admin_client) -> None:
    # interleaved orders are grouped, orders keep the order of first appearance
    invoice = InvoiceFactory.it(currency="CZK")
    for index, (order, name) in enumerate(
        [("ORD-2", "Beta"), (None, "Manual"), ("ORD-1", "Alpha"), ("ORD-2", "Gamma")]
    ):
        InvoiceItemFactory.it(
            invoice=invoice, index=index, order_code=order, product_name=name
        )
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["fields"].append(
        {"key": "items_count", "label": "Položek:"}
    )

    html = _preview(admin_client, "outbound_invoice", invoice.code, layout)

    body = html.split("<tbody>")[1]
    positions = [
        body.index(token) for token in ("Manual", "ORD-2", "Beta", "Gamma", "ORD-1")
    ]
    assert positions == sorted(positions)
    assert body.index("Alpha") > body.index("ORD-1")
    assert body.count('class="order-row"') == 2
    assert body.index("Manual") < body.index('class="order-row"')
    assert "Položek:" in body


def test_default_invoice_order_header_is_spread_and_not_bold(admin_client) -> None:
    template = admin_client.get(f"{URL}/outbound_invoice").json()["data"]
    assert template["layout"]["items"]["order_header"]["align"] == "between"

    html = _preview(
        admin_client,
        "outbound_invoice",
        _invoice_with_orders("ORD-1"),
        template["layout"],
    )

    assert 'class="order-fields between"' in html
    assert ".order-row td { padding: 6px 10px; background" in html


@pytest.mark.parametrize("align", ["left", "right", "between"])
def test_order_header_align_is_rendered_and_saved(admin_client, align) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["align"] = align
    html = _preview(
        admin_client, "outbound_invoice", _invoice_with_orders("ORD-1"), layout
    )
    assert f'class="order-fields {align}"' in html

    response = _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})
    assert response.status_code == 200
    saved = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"]
    assert saved["items"]["order_header"]["align"] == align


def test_order_header_invalid_align_is_rejected(admin_client) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["align"] = "center"

    response = _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})

    assert response.status_code == 422


def test_legacy_layout_without_align_renders_left(admin_client) -> None:
    layout = _layout("outbound_invoice")
    del layout["items"]["order_header"]["align"]

    html = _preview(
        admin_client, "outbound_invoice", _invoice_with_orders("ORD-1"), layout
    )

    assert 'class="order-fields left"' in html


@pytest.mark.parametrize(
    "invoice_code, order_codes, expected",
    [
        ("INV-EXT", ["EXT-OP"], "INV-EXT"),  # differs from the OP's
        ("INV-EXT", [None], "INV-EXT"),  # OP has none
        ("", ["EXT-OP"], ""),  # empty invoice value never falls back to the OP
        (None, ["EXT-OP"], ""),
        ("INV-EXT", ["EXT-A", "EXT-B"], "INV-EXT"),  # same on every order row
    ],
)
def test_order_header_external_code_is_the_invoices(
    admin_client, invoice_code, order_codes, expected
) -> None:
    invoice = InvoiceFactory.it(currency="CZK", external_code=invoice_code)
    for i, external in enumerate(order_codes):
        order = OutboundOrderFactory.it(code=f"ORD-{i}", external_code=external)
        InvoiceItemFactory.it(invoice=invoice, index=i, order_code=order.code)
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["fields"] = [
        {"key": "order_code", "label": "Obj:"},  # keeps the row when code is empty
        {"key": "external_code", "label": "Externí:"},
    ]

    html = _preview(admin_client, "outbound_invoice", invoice.code, layout)

    rows = html.split("<tbody>")[1].split('class="order-row"')[1:]
    assert len(rows) == len(order_codes)
    for row in rows:
        cell = row.split("</tr>")[0]
        assert "EXT-A" not in cell and "EXT-B" not in cell and "EXT-OP" not in cell
        assert (expected in cell) if expected else ("INV-EXT" not in cell)


def test_order_header_summary_is_computed_from_the_invoice_rows(admin_client) -> None:
    invoice = InvoiceFactory.it(currency="CZK")
    InvoiceItemFactory.it(
        invoice=invoice, index=0, order_code="ORD-1", total_price=300, unit_price=300
    )
    InvoiceItemFactory.it(
        invoice=invoice,
        index=1,
        order_code="ORD-1",
        total_price=100,
        unit_price=100,
        is_returned=True,
    )
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["fields"] = [
        {"key": "total_amount", "label": "Sub"},
        {"key": "items_count", "label": "Cnt"},
    ]

    body = _preview(admin_client, "outbound_invoice", invoice.code, layout)

    row = body.split('class="order-row"')[1].split("</tr>")[0]
    assert "200.00 CZK" in row  # the returned item counts negatively
    assert "Cnt" in row and '<span class="v">2</span>' in row


def test_order_header_disabled_prints_no_header_row(admin_client) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["enabled"] = False

    html = _preview(
        admin_client,
        "outbound_invoice",
        _invoice_with_orders("ORD-1", "ORD-2"),
        layout,
    )

    assert 'class="order-row"' not in html.split("<body>")[1]


def test_order_header_with_a_single_order_is_still_printed(admin_client) -> None:
    html = _preview(
        admin_client,
        "outbound_invoice",
        _invoice_with_orders("ORD-1"),
        _layout("outbound_invoice"),
    )

    assert html.count('class="order-row"') == 1


@pytest.mark.parametrize(
    "fields",
    [
        [{"key": "nope"}],
        [{"key": "product_name"}],  # an item column, not an order attribute
        [{"parts": [{"key": "order_code"}, {"key": "nope"}]}],
    ],
)
def test_unknown_order_header_key_is_rejected(admin_client, fields) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"] = {"enabled": True, "fields": fields}

    response = _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})

    assert response.status_code == 422
    assert not DocumentTemplate.objects.exists()


def test_order_header_over_the_field_limit_is_rejected(admin_client) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["order_header"]["fields"] = [{"key": "order_code"}] * 11

    response = _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})

    assert response.status_code == 422


def test_order_header_is_ignored_for_other_documents(admin_client) -> None:
    offer = OutboundCalculationFactory.it()
    OutboundCalculationItemFactory(calculation=offer)
    layout = _layout("offer")
    layout["items"]["order_header"] = {
        "enabled": True,
        "fields": [{"key": "order_code"}],
    }

    html = _preview(admin_client, "offer", offer.code, layout)

    assert 'class="order-row"' not in html.split("<body>")[1]


def test_order_header_round_trips_through_save_and_export(admin_client) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["title_multi"] = "Souhrn"
    layout["items"]["order_header"]["fields"].append({"key": "total_amount"})
    assert (
        _send(
            admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout}
        ).status_code
        == 200
    )

    archive = admin_client.get(f"{URL}/export").content
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        exported = json.loads(z.read("outbound_invoice.json"))["layout"]

    assert exported["header"]["title_multi"] == "Souhrn"
    assert [f["key"] for f in exported["items"]["order_header"]["fields"]] == [
        "order_code",
        "total_amount",
    ]


def test_pdf_of_a_multi_order_invoice(admin_client) -> None:
    code = _invoice_with_orders("ORD-1", "ORD-2", None)

    response = _pdf(
        admin_client,
        "outbound_invoice",
        {"record_code": code, "layout": _layout("outbound_invoice")},
    )

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


# --- payment details of the invoice -------------------------------------------------

_PAYMENT_KEYS = [
    "bank_account_number",
    "iban",
    "bank_name",
    "swift",
    "variable_symbol",
    "payment_qr",
]


def test_invoice_payment_attributes_are_in_the_catalog(admin_client) -> None:
    template = admin_client.get(f"{URL}/outbound_invoice").json()["data"]

    keys = [f["key"] for f in template["catalog"]["header_fields"]]

    assert set(_PAYMENT_KEYS) <= set(keys)


def _payment_preview(client: Client, invoice) -> str:
    layout = _layout("outbound_invoice")
    layout["header"]["left"].extend({"key": key} for key in _PAYMENT_KEYS)
    return _preview(client, "outbound_invoice", invoice.code, layout)


def _invoice_with_account(**invoice_kwargs):
    account = BankAccountFactory.it(name="Fio")
    method = InvoicePaymentMethodFactory.it(bank_account=account)
    invoice = InvoiceFactory.it(
        payment_method=method, currency="CZK", code="FV2026001", **invoice_kwargs
    )
    InvoiceItemFactory.it(invoice=invoice, unit_price=100, amount=1, total_price=100)
    return invoice


def test_invoice_renders_account_and_qr(admin_client) -> None:
    invoice = _invoice_with_account(paid_date=None)

    html = _payment_preview(admin_client, invoice)

    assert "19-2000145399/0800" in html
    assert "CZ6508000000192000145399" in html
    assert "GIBACZPX" in html
    assert "2026001" in html
    assert 'class="qr-img"' in html
    assert 'src="data:image/svg+xml;base64,' in html
    # the QR honours the section alignment like the logo does
    style = html.split("</style>")[0]
    assert ".sec-right .logo-img, .sec-right .qr-img { margin-left: auto; }" in style
    assert ".sec-middle .logo-img, .sec-middle .qr-img { margin: 0 auto; }" in style


@pytest.mark.parametrize("paid_date", [None, date(2026, 1, 1)])
def test_invoice_renders_qr_in_every_payment_state(admin_client, paid_date) -> None:
    invoice = _invoice_with_account(paid_date=paid_date)

    html = _payment_preview(admin_client, invoice)

    assert "qr-img" in html.split("</style>")[-1]


@pytest.mark.parametrize(
    "setup",
    ["no_iban", "no_account", "invalid_iban"],
)
def test_invoice_has_no_qr_when_not_payable(admin_client, setup, caplog) -> None:
    invoice = _invoice_with_account(paid_date=None)
    if setup == "no_iban":
        BankAccount.objects.update(iban="")
    elif setup == "invalid_iban":
        BankAccount.objects.update(iban="CZ6508000000192000145398")
    else:
        invoice.payment_method.bank_account = None
        invoice.payment_method.save()

    with caplog.at_level("WARNING"):
        html = _payment_preview(admin_client, invoice)

    assert "qr-img" not in html.split("</style>")[-1]
    reason = {
        "no_iban": "empty IBAN",
        "no_account": "no bank account",
        "invalid_iban": "invalid IBAN",
    }[setup]
    assert f"Payment QR skipped for FV2026001: {reason}" in caplog.text


def test_invoice_qr_failure_is_logged_not_raised(admin_client, caplog, monkeypatch):
    invoice = _invoice_with_account(paid_date=None)

    def boom(payload):
        raise RuntimeError("boom")

    monkeypatch.setattr(payment_qr, "to_svg_data_uri", boom)

    with caplog.at_level("ERROR"):
        html = _payment_preview(admin_client, invoice)

    assert "qr-img" not in html.split("</style>")[-1]
    assert "Payment QR generation failed for FV2026001" in caplog.text


def test_invoice_qr_uses_override_account(admin_client) -> None:
    invoice = _invoice_with_account(paid_date=None)
    invoice.bank_account = BankAccountFactory.it(
        name="Other", iban="DE89370400440532013000", account_number="", bank_code=""
    )
    invoice.save()

    html = _payment_preview(admin_client, invoice)

    assert "DE89370400440532013000" in html
    assert "CZ6508000000192000145399" not in html


def _preview_data(client, code: str) -> dict:
    response = TestClient(invoice_routes).get(f"/{code}/preview")
    assert response.status_code == 200
    return response.json()["data"]


def test_invoice_preview_clean(admin_client) -> None:
    invoice = _invoice_with_account(paid_date=None)

    data = _preview_data(admin_client, invoice.code)

    assert data == {"qr_ok": True, "warnings": [], "errors": []}


def test_invoice_preview_ok_for_paid_invoice(admin_client) -> None:
    invoice = _invoice_with_account(paid_date=date(2026, 1, 1))

    assert _preview_data(admin_client, invoice.code)["qr_ok"] is True


@pytest.mark.parametrize(
    ("setup", "code"),
    [
        ("no_account", "no_bank_account"),
        ("no_iban", "missing_iban"),
        ("invalid_iban", "invalid_iban"),
        ("zero_total", "non_positive_total"),
    ],
)
def test_invoice_preview_reports_issue(admin_client, setup, code) -> None:
    invoice = _invoice_with_account(paid_date=None)
    if setup == "no_account":
        invoice.payment_method.bank_account = None
        invoice.payment_method.save()
    elif setup == "no_iban":
        BankAccount.objects.update(iban="")
    elif setup == "invalid_iban":
        BankAccount.objects.update(iban="CZ6508000000192000145398")
    else:
        invoice.items.update(unit_price=0, total_price=0)

    data = _preview_data(admin_client, invoice.code)

    assert data["qr_ok"] is False
    assert data["warnings"] == []
    assert [e["code"] for e in data["errors"]] == [code]
    assert data["errors"][0]["severity"] == "error"
    assert data["errors"][0]["message"]


def test_invoice_preview_reports_generation_failure(admin_client, monkeypatch) -> None:
    invoice = _invoice_with_account(paid_date=None)

    def boom(payload):
        raise RuntimeError("boom")

    monkeypatch.setattr(payment_qr, "to_svg_data_uri", boom)

    data = _preview_data(admin_client, invoice.code)

    assert data["qr_ok"] is False
    assert [e["code"] for e in data["errors"]] == ["qr_generation_failed"]
    assert "boom" in data["errors"][0]["message"]


def test_invoice_preview_unknown_invoice_is_404(admin_client) -> None:
    assert admin_client.get("/api/v1/invoices/NOPE/preview").status_code == 404


# --- row styling: underline + spacing ----------------------------------------------


def test_row_styling_defaults_and_round_trips(admin_client, invoice_code) -> None:
    layout = _layout("outbound_invoice")
    assert layout["header"]["right"][0]["underline"] is False
    assert layout["header"]["right"][0]["margin_bottom"] == 0
    layout["header"]["right"][0].update(underline=True, margin_bottom=40)
    layout["items"]["summaries"][0].update(underline=True, margin_bottom=7)

    assert (
        _send(
            admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout}
        ).status_code
        == 200
    )
    loaded = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"]
    assert loaded["header"]["right"][0]["underline"] is True
    assert loaded["header"]["right"][0]["margin_bottom"] == 40
    assert loaded["items"]["summaries"][0]["margin_bottom"] == 7
    html = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code},
    ).json()["data"]
    assert 'class="line underlined" style="margin-bottom: 40px"' in html
    assert 'class="underlined" style="margin-bottom: 7px"' in html


@pytest.mark.parametrize(
    "margin, status",
    [(-1, 422), (0, 200), (100, 200), (101, 422), ("12px", 422)],
)
def test_row_margin_bottom_bounds(admin_client, margin, status) -> None:
    layout = _layout()
    layout["header"]["right"][0]["margin_bottom"] = margin

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == status


def test_row_underline_must_be_boolean(admin_client) -> None:
    layout = _layout()
    layout["customer"]["fields"][0]["underline"] = "maybe"

    assert (
        _send(admin_client, "put", f"{URL}/offer", {"layout": layout}).status_code
        == 422
    )


# --- party titles are the first row -----------------------------------------------


def _legacy_layout(supplier_title: str, customer_title: str = "") -> dict:
    layout = _layout("offer")
    for block, title in (("supplier", supplier_title), ("customer", customer_title)):
        layout[block]["fields"] = [{"key": "name", "show_label": False}]
        layout[block]["title"] = title
    return layout


@pytest.mark.parametrize("target", [t.value for t in DocumentTarget])
def test_default_party_blocks_start_with_a_heading_row(admin_client, target) -> None:
    layout = admin_client.get(f"{URL}/{target}").json()["data"]["layout"]

    for block in ("supplier", "customer"):
        assert "title" not in layout[block]
        first = layout[block]["fields"][0]
        assert first["text"] and first["bold"] and first["muted"]
        assert first["font_size"] == 12 and first["show_label"] is False


@pytest.mark.parametrize(
    "supplier_title, customer_title, expected_first",
    [
        ("Dodavatel", "Odběratel", ["Dodavatel", "Odběratel"]),
        ("Prodávající", "", ["Prodávající", "name"]),  # empty title -> no row
        ("   ", "", ["name", "name"]),  # blank title -> no row
    ],
)
def test_legacy_saved_party_title_becomes_a_leading_row(
    admin_client, supplier_title, customer_title, expected_first
) -> None:
    DocumentTemplate.objects.create(
        target="offer", layout=_legacy_layout(supplier_title, customer_title)
    )

    layout = admin_client.get(f"{URL}/offer").json()["data"]["layout"]

    firsts = [
        layout[b]["fields"][0].get("text") or layout[b]["fields"][0]["key"]
        for b in ("supplier", "customer")
    ]
    assert firsts == expected_first
    assert "title" not in layout["supplier"]


def test_legacy_party_title_in_an_import_archive(admin_client) -> None:
    entry = json.dumps({"target": "offer", "layout": _legacy_layout("Dodavatel")})

    assert _import(admin_client, _zip({"offer.json": entry})).status_code == 200

    fields = DocumentTemplate.objects.get(target="offer").layout["supplier"]["fields"]
    assert fields[0]["text"] == "Dodavatel" and fields[1]["key"] == "name"


# --- header on pages 2+ ----------------------------------------------------------------


def test_page_header_defaults_to_empty_and_round_trips(admin_client) -> None:
    assert _layout()["header"]["page_header"] == []
    layout = _layout()
    layout["header"]["page_header"] = [{"key": "code", "show_label": False}]

    assert (
        _send(admin_client, "put", f"{URL}/offer", {"layout": layout}).status_code
        == 200
    )

    loaded = admin_client.get(f"{URL}/offer").json()["data"]["layout"]
    assert loaded["header"]["page_header"][0]["key"] == "code"


@pytest.mark.parametrize(
    "rows, status",
    [
        ([], 200),
        ([{"key": "code"}] * 5, 200),
        ([{"key": "code"}] * 6, 422),  # at most 5 rows
        ([{"key": "nope"}], 422),  # not a header attribute of the document
        ([{"text": ""}], 422),
    ],
)
def test_page_header_validation(admin_client, rows, status) -> None:
    layout = _layout()
    layout["header"]["page_header"] = rows

    response = _send(admin_client, "put", f"{URL}/offer", {"layout": layout})

    assert response.status_code == status
    assert (DocumentTemplate.objects.count() == 1) is (status == 200)


def test_page_header_is_not_printed_in_the_preview(admin_client, invoice_code) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["page_header"] = [{"key": "code", "show_label": False}]

    html = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code, "layout": layout},
    ).json()["data"]

    assert "@media screen { .page-header { display: none; } }" in html


@pytest.mark.parametrize("requires, printed", [(True, True), (False, False)])
def test_preview_prints_origin_country_only_for_customers_requiring_it(
    admin_client, requires, printed
) -> None:
    customer = CustomerFactory(requires_origin_country=requires)
    invoice = InvoiceFactory.it(customer=customer, currency="CZK")
    InvoiceItemFactory.it(invoice=invoice)
    layout = _layout("outbound_invoice")
    layout["items"]["columns"] = [
        {"key": "product_name", "label": "PRODCOL"},
        {"key": "origin_country", "label": "ORIGINCOL"},
    ]

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice.code, "layout": layout},
    )

    assert response.status_code == 200
    html = response.json()["data"]
    assert "PRODCOL" in html
    assert ("ORIGINCOL" in html) is printed


@pytest.mark.parametrize("requires", [True, False])
def test_pdf_renders_with_origin_column_for_any_customer_flag(
    admin_client, requires
) -> None:
    order = OutboundOrderFactory.it(
        customer=CustomerFactory(requires_origin_country=requires), currency="CZK"
    )
    layout = _layout("outbound_order")
    layout["items"]["columns"] = [{"key": "origin_country", "label": "ORIGINCOL"}]

    response = _pdf(
        admin_client, "outbound_order", {"record_code": order.code, "layout": layout}
    )

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


@pytest.mark.parametrize("target", ["credit_note_issued", "credit_note_received"])
def test_credit_note_offers_invoice_and_external_code(admin_client, target) -> None:
    template = admin_client.get(f"{URL}/{target}").json()["data"]

    fields = {f["key"]: f["label"] for f in template["catalog"]["header_fields"]}
    assert fields["invoice_code"] == "Faktura"
    assert fields["external_code"] == "Externí kód"
    header = template["layout"]["header"]
    keys = {f["key"] for block in ("left", "middle", "right") for f in header[block]}
    assert {"invoice_code", "external_code"} <= keys


@pytest.mark.parametrize(
    "target, note_factory, item_factory, order_factory",
    [
        (
            "credit_note_issued",
            CreditNoteCustomerFactory,
            CreditNoteCustomerItemFactory,
            OutboundOrderFactory,
        ),
        (
            "credit_note_received",
            CreditNoteSupplierFactory,
            CreditNoteSupplierItemFactory,
            InboundOrderFactory,
        ),
    ],
)
def test_credit_note_preview_prints_references_negative_totals_and_vat_recap(
    admin_client, target, note_factory, item_factory, order_factory
) -> None:
    invoice = InvoiceFactory.it()
    order = order_factory.it(currency="CZK", invoice=invoice, external_code="CUST-4711")
    note = note_factory.it(order=order)
    item_factory.it(credit_note=note, amount=3, unit_price=100, tax_rate=21)

    response = _send(
        admin_client,
        "post",
        f"{URL}/{target}/preview",
        {"record_code": note.code, "layout": _layout(target)},
    )

    assert response.status_code == 200
    html = response.json()["data"]
    assert invoice.code in html
    assert "CUST-4711" in html
    assert "-3" in html  # quantity prints negative
    assert "-300" in html  # row total and base negative
    assert "-363" in html  # total with tax negative
    assert TAX_TABLE in html  # VAT recap of the default layout
    assert "-63" in html  # VAT of the recap


@pytest.mark.parametrize("direction", ["row", "column"])
@pytest.mark.parametrize(
    ("show_label", "label", "printed"),
    [(True, "PARTLBL", True), (True, "", False), (False, "PARTLBL", False)],
)
def test_preview_prints_composite_part_labels(
    admin_client, invoice_code, direction, show_label, label, printed
) -> None:
    layout = _layout("outbound_invoice")
    layout["header"]["middle"] = [
        {
            "direction": direction,
            "show_label": False,
            "parts": [
                {"key": "issued_date", "label": label, "show_label": show_label},
                {"key": "due_date", "show_label": False},
            ],
        }
    ]

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_invoice/preview",
        {"record_code": invoice_code, "layout": layout},
    )

    assert response.status_code == 200
    assert ("PARTLBL" in response.json()["data"]) is printed


@pytest.mark.parametrize(
    "target",
    [
        t
        for t, spec in SPECS.items()
        if "origin_country" in {c.key for c in spec.item_columns}
    ],
)
def test_catalog_offers_origin_iso_and_name(admin_client, target) -> None:
    columns = {
        f["key"]: f["label"]
        for f in admin_client.get(f"{URL}/{target}").json()["data"]["catalog"][
            "item_columns"
        ]
    }

    assert columns["origin_country"] == "Země původu - ISO"
    assert columns["origin_country_name"] == "Země původu"


@pytest.mark.parametrize(
    "country, printed",
    [("CZ", "Česko"), ("DE", "Německo"), (None, None)],
)
def test_preview_prints_origin_country_name(admin_client, country, printed) -> None:
    order = OutboundOrderFactory.it(
        customer=CustomerFactory(requires_origin_country=True), currency="CZK"
    )
    OutboundOrderItemFactory.it(order=order, required_origin_country=country)
    layout = _layout("outbound_order")
    layout["items"]["columns"] = [
        {"key": "origin_country_name", "label": "ORIGINCOL"},
        {"key": "origin_country", "label": "ISOCOL"},
    ]

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_order/preview",
        {"record_code": order.code, "layout": layout},
    )

    assert response.status_code == 200
    html = response.json()["data"]
    assert "ORIGINCOL" in html
    for name in ("Česko", "Německo"):
        assert (name in html) is (name == printed)


def test_preview_hides_origin_name_for_customers_not_requiring_it(
    admin_client,
) -> None:
    order = OutboundOrderFactory.it(
        customer=CustomerFactory(requires_origin_country=False), currency="CZK"
    )
    OutboundOrderItemFactory.it(order=order, required_origin_country="CZ")
    layout = _layout("outbound_order")
    layout["items"]["columns"] = [
        {"key": "product_name", "label": "PRODCOL"},
        {"key": "origin_country_name", "label": "ORIGINCOL"},
    ]

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_order/preview",
        {"record_code": order.code, "layout": layout},
    )

    html = response.json()["data"]
    assert "PRODCOL" in html
    assert "ORIGINCOL" not in html


# --- QR size -----------------------------------------------------------------------


def _qr_layout(qr_size: int | None, key: str = "payment_qr") -> dict:
    layout = _layout("outbound_invoice")
    layout["header"]["left"].append({"key": key, "qr_size": qr_size})
    return layout


def test_catalog_flags_qr_attributes(admin_client) -> None:
    template = admin_client.get(f"{URL}/outbound_invoice").json()["data"]

    flags = {f["key"]: f["is_qr"] for f in template["catalog"]["header_fields"]}

    assert flags["payment_qr"] is True
    assert flags["code"] is False


@pytest.mark.parametrize(
    "size, status",
    [(39, 422), (40, 200), (110, 200), (400, 200), (401, 422), (0, 422), (-5, 422)],
)
def test_qr_size_bounds(admin_client, size, status) -> None:
    response = _send(
        admin_client, "put", f"{URL}/outbound_invoice", {"layout": _qr_layout(size)}
    )

    assert response.status_code == status


def test_qr_size_is_saved_and_reloaded(admin_client) -> None:
    _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": _qr_layout(150)})

    left = admin_client.get(f"{URL}/outbound_invoice").json()["data"]["layout"][
        "header"
    ]["left"]

    assert left[-1]["qr_size"] == 150


@pytest.mark.parametrize(
    "size, style",
    [
        (200, 'style="width: 200px; height: 200px"'),
        (None, None),
    ],
)
def test_invoice_renders_qr_with_the_chosen_size(admin_client, size, style) -> None:
    invoice = _invoice_with_account(paid_date=None)

    html = _preview(
        admin_client, "outbound_invoice", invoice.code, _qr_layout(size)
    ).split("</style>")[-1]

    assert 'class="qr-img"' in html
    assert ("width: 200px" in html) is (style is not None)
    if style:
        assert style in html
    # the default size stays in the stylesheet
    assert "width: 110px; height: 110px" not in html


def test_qr_size_is_ignored_for_a_non_qr_attribute(admin_client) -> None:
    invoice = _invoice_with_account(paid_date=None)

    html = _preview(
        admin_client, "outbound_invoice", invoice.code, _qr_layout(200, key="iban")
    ).split("</style>")[-1]

    assert "width: 200px" not in html


def test_qr_size_applies_to_a_qr_part_of_a_composite(admin_client) -> None:
    invoice = _invoice_with_account(paid_date=None)
    layout = _layout("outbound_invoice")
    layout["header"]["left"].append(
        {
            "parts": [
                {"key": "iban", "qr_size": 300},
                {"key": "payment_qr", "qr_size": 90},
            ]
        }
    )

    html = _preview(admin_client, "outbound_invoice", invoice.code, layout).split(
        "</style>"
    )[-1]

    assert 'style="width: 90px; height: 90px"' in html
    assert "300px" not in html


# --- dimensional report (manufacturing order) ------------------------------------

REPORT_TARGETS = ["dimensional_report_cs", "dimensional_report_en"]


@pytest.fixture
def manufacturing_code(db) -> str:
    order = ManufacturingOrderFactory.it(
        outbound_order=OutboundOrderFactory.it(
            customer=CustomerFactory(name="Report Customer a.s.")
        )
    )
    ManufacturingOrderItemInspectionFactory.it(
        item=ManufacturingOrderItemFactory.it(order=order, part_number="PN-77"),
        columns=["Diameter", "Length"],
        rows=[["1.00", "2.00"], ["3.00", None]],
    )
    return order.code


@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_targets_are_listed_with_report_catalog(admin_client, target) -> None:
    listed = admin_client.get(URL).json()["data"]
    assert target in {t["target"] for t in listed}

    data = admin_client.get(f"{URL}/{target}").json()["data"]

    assert data["is_default"] is True
    assert data["layout"]["when_where"]["enabled"] is True
    assert data["layout"]["signature"]["enabled"] is True
    assert data["layout"]["items"]["enabled"] is False
    assert {"part_number", "material", "surface"} <= {
        f["key"] for f in data["catalog"]["report_fields"]
    }


def test_other_documents_have_no_report_catalog(admin_client) -> None:
    data = admin_client.get(f"{URL}/offer").json()["data"]

    assert data["catalog"]["report_fields"] == []


@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_records_search(admin_client, manufacturing_code, target) -> None:
    found = admin_client.get(f"{URL}/{target}/records").json()["data"]
    assert manufacturing_code in [r["code"] for r in found]

    assert (
        admin_client.get(f"{URL}/{target}/records", {"q": "zzz"}).json()["data"] == []
    )


@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_layout_roundtrip_with_signature(admin_client, target) -> None:
    layout = _layout(target)
    layout["page"]["signature"] = PIXEL
    layout["signature"]["signee"] = "Ing. Novák"
    layout["when_where"].update(place="Brno", align="right")

    saved = _send(admin_client, "put", f"{URL}/{target}", {"layout": layout})

    assert saved.status_code == 200
    stored = admin_client.get(f"{URL}/{target}").json()["data"]
    assert stored["is_default"] is False
    assert stored["layout"]["page"]["signature"] == PIXEL
    assert stored["layout"]["signature"]["signee"] == "Ing. Novák"
    assert stored["layout"]["when_where"]["align"] == "right"


@pytest.mark.parametrize(
    "signature",
    [
        "data:text/html;base64,PGI+",
        "data:image/svg+xml;base64,PHN2Zz4=",
        "http://example.com/a.png",
        "data:image/png;base64," + "A" * 700_001,
    ],
)
def test_bad_signature_image_is_rejected(admin_client, signature) -> None:
    layout = _layout("dimensional_report_cs")
    layout["page"]["signature"] = signature

    response = _send(
        admin_client, "put", f"{URL}/dimensional_report_cs", {"layout": layout}
    )

    assert response.status_code == 422
    assert not DocumentTemplate.objects.exists()


def test_report_layout_with_unknown_attribute_is_rejected(admin_client) -> None:
    layout = _layout("dimensional_report_cs")
    layout["report"]["left"] = [{"key": "nope"}]

    response = _send(
        admin_client, "put", f"{URL}/dimensional_report_cs", {"layout": layout}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("align", ["left", "middle", "right"])
def test_report_preview(admin_client, manufacturing_code, align) -> None:
    layout = _layout("dimensional_report_cs")
    layout["when_where"].update(place="Ostrava", align=align)

    html = _send(
        admin_client,
        "post",
        f"{URL}/dimensional_report_cs/preview",
        {"record_code": manufacturing_code, "layout": layout},
    ).json()["data"]

    assert "Rozměrový protokol" in html
    assert "Report Customer a.s." in html
    assert "PN-77" in html
    assert f'class="when-where {align}"' in html and "Ostrava, " in html
    assert "Diameter" in html and "<td>3.00</td>" in html


def test_report_preview_in_english(admin_client, manufacturing_code) -> None:
    html = _send(
        admin_client,
        "post",
        f"{URL}/dimensional_report_en/preview",
        {"record_code": manufacturing_code},
    ).json()["data"]

    assert "Dimensional report" in html
    assert "Part number" in html and "Rozměrový" not in html


@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_pdf(admin_client, manufacturing_code, target) -> None:
    response = _pdf(admin_client, target, {"record_code": manufacturing_code})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_of_unknown_manufacturing_order_is_404(admin_client, target) -> None:
    response = _send(
        admin_client, "post", f"{URL}/{target}/preview", {"record_code": "nope"}
    )
    assert response.status_code == 404
    assert _pdf(admin_client, target, {"record_code": "nope"}).status_code == 404


def test_report_survives_export_and_import(admin_client) -> None:
    layout = _layout("dimensional_report_en")
    layout["page"]["signature"] = PIXEL
    layout["signature"]["signee"] = "J. Doe"
    _send(admin_client, "put", f"{URL}/dimensional_report_en", {"layout": layout})
    archive = admin_client.get(f"{URL}/export").content
    DocumentTemplate.objects.all().delete()

    response = admin_client.post(
        f"{URL}/import", {"file": SimpleUploadedFile("t.zip", archive)}
    )

    assert response.status_code == 200
    stored = DocumentTemplate.objects.get(target="dimensional_report_en").layout
    assert stored["page"]["signature"] == PIXEL
    assert stored["signature"]["signee"] == "J. Doe"


def test_apply_page_settings_keeps_the_signature_of_each_document(
    admin_client,
) -> None:
    layout = _layout("dimensional_report_cs")
    layout["page"]["signature"] = PIXEL
    _send(admin_client, "put", f"{URL}/dimensional_report_cs", {"layout": layout})
    page = {**_layout("offer")["page"], "logo": PIXEL, "signature": PIXEL}

    response = _send(
        admin_client,
        "post",
        f"{URL}/apply-page",
        {"page": page, "pagination": {"enabled": False}},
    )

    assert response.status_code == 200
    layouts = {t.target: t.layout for t in DocumentTemplate.objects.all()}
    assert layouts["dimensional_report_cs"]["page"]["signature"] == PIXEL
    assert layouts["dimensional_report_cs"]["page"]["logo"] == PIXEL
    assert layouts["offer"]["page"]["signature"] is None
    assert layouts["offer"]["page"]["logo"] == PIXEL


# --- declaration of conformity ----------------------------------------------------

CONFORMITY_TARGETS = ["conformity_declaration_cs", "conformity_declaration_en"]


@pytest.fixture
def conformity_code(db) -> str:
    order = OutboundOrderFactory.it(
        customer=CustomerFactory(name="Conformity Customer a.s.")
    )
    WarehouseOrderOutFactory.it(
        order=order,
        code="WOUT-CONF",
        state=OutboundWarehouseOrderState.COMPLETED,
        completed_date="2026-03-04T10:00:00Z",
    )
    return order.code


@pytest.mark.parametrize("target", CONFORMITY_TARGETS)
def test_conformity_targets_are_listed_and_default(admin_client, target) -> None:
    listed = _send(admin_client, "get", URL).json()["data"]
    detail = _send(admin_client, "get", f"{URL}/{target}").json()["data"]

    assert target in [t["target"] for t in listed]
    assert detail["is_default"] is True
    assert detail["layout"]["text_top"]["enabled"] is True
    assert "{{issue_notes}}" in detail["layout"]["text_top"]["text"]
    assert [p["key"] for p in detail["catalog"]["text_placeholders"]] == [
        "issue_notes",
    ]


@pytest.mark.parametrize("target", CONFORMITY_TARGETS)
def test_conformity_layout_is_saved(admin_client, target) -> None:
    layout = _layout(target)
    layout["text_bottom"] = {"enabled": True, "text": "Custom {{issue_notes}}"}

    response = _send(admin_client, "put", f"{URL}/{target}", {"layout": layout})

    assert response.status_code == 200
    assert response.json()["data"]["is_default"] is False
    stored = DocumentTemplate.objects.get(target=target).layout
    assert stored["text_bottom"]["text"] == "Custom {{issue_notes}}"


@pytest.mark.parametrize(
    "length, status", [(5000, 200), (5001, 422)]
)  # boundary of the text length
def test_conformity_text_length_limit(admin_client, length, status) -> None:
    layout = _layout("conformity_declaration_cs")
    layout["text_top"]["text"] = "x" * length

    response = _send(
        admin_client, "put", f"{URL}/conformity_declaration_cs", {"layout": layout}
    )

    assert response.status_code == status


def test_conformity_layout_with_unknown_attribute_is_rejected(admin_client) -> None:
    layout = _layout("conformity_declaration_cs")
    layout["header"]["left"] = [{"key": "nope"}]

    response = _send(
        admin_client, "put", f"{URL}/conformity_declaration_cs", {"layout": layout}
    )

    assert response.status_code == 422
    assert not DocumentTemplate.objects.exists()


def test_conformity_preview(admin_client, conformity_code) -> None:
    html = _send(
        admin_client,
        "post",
        f"{URL}/conformity_declaration_cs/preview",
        {"record_code": conformity_code},
    ).json()["data"]

    assert "Prohlášení o shodě" in html
    assert "Conformity Customer a.s." in html
    assert "DL č. WOUT-CONF ze dne 04. 03. 2026" in html


def test_conformity_preview_in_english_with_unsaved_layout(
    admin_client, conformity_code
) -> None:
    layout = _layout("conformity_declaration_en")
    layout["text_top"]["text"] = "Issued {{issue_notes}} <i>"

    html = _send(
        admin_client,
        "post",
        f"{URL}/conformity_declaration_en/preview",
        {"record_code": conformity_code, "layout": layout},
    ).json()["data"]

    assert "Issued DN no. WOUT-CONF dated 04. 03. 2026 &lt;i&gt;" in html
    assert "Declaration of conformity" in html


@pytest.mark.parametrize("target", CONFORMITY_TARGETS)
def test_conformity_records_are_customer_orders(
    admin_client, conformity_code, target
) -> None:
    mo = ManufacturingOrderFactory.it()

    found = admin_client.get(f"{URL}/{target}/records").json()["data"]
    searched = admin_client.get(f"{URL}/{target}/records", {"q": "zzz"}).json()["data"]

    codes = [r["code"] for r in found]
    assert conformity_code in codes and mo.code not in codes
    assert searched == []


@pytest.mark.parametrize("target", CONFORMITY_TARGETS)
def test_conformity_of_manufacturing_order_code_is_404(
    admin_client, target, db
) -> None:
    mo = ManufacturingOrderFactory.it()

    response = _send(
        admin_client, "post", f"{URL}/{target}/preview", {"record_code": mo.code}
    )

    assert response.status_code == 404


def test_conformity_preview_without_issue_notes_is_empty(admin_client, db) -> None:
    order = OutboundOrderFactory.it()

    html = _send(
        admin_client,
        "post",
        f"{URL}/conformity_declaration_cs/preview",
        {"record_code": order.code},
    ).json()["data"]

    assert "DL č." not in html and "{{issue_notes}}" not in html


def test_conformity_preview_of_unknown_record_is_404(admin_client, db) -> None:
    response = _send(
        admin_client,
        "post",
        f"{URL}/conformity_declaration_cs/preview",
        {"record_code": "NOPE"},
    )

    assert response.status_code == 404


@pytest.mark.parametrize("target", CONFORMITY_TARGETS)
def test_conformity_pdf(admin_client, conformity_code, target) -> None:
    response = _pdf(admin_client, target, {"record_code": conformity_code})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


@pytest.mark.parametrize("align", ["left", "middle", "right"])
def test_conformity_text_block_align_is_stored(admin_client, align) -> None:
    layout = _layout("conformity_declaration_cs")
    layout["text_bottom"]["align"] = align

    response = _send(
        admin_client, "put", f"{URL}/conformity_declaration_cs", {"layout": layout}
    )

    assert response.status_code == 200
    stored = DocumentTemplate.objects.get(target="conformity_declaration_cs").layout
    assert stored["text_bottom"]["align"] == align


# --- VAT recap table -----------------------------------------------------------------

TAX_TABLE = '<table class="tax-summary">'


def _with_tax_summary(target: str, enabled: bool) -> dict:
    layout = _layout(target)
    layout["items"]["tax_summary"] = enabled
    return layout


def test_tax_summary_is_on_in_the_default_invoice_and_credit_note_layouts_only(
    admin_client,
) -> None:
    flags = {}
    for target in (
        "outbound_invoice",
        "offer",
        "credit_note_issued",
        "credit_note_received",
    ):
        data = admin_client.get(f"{URL}/{target}").json()["data"]
        flags[target] = (
            data["layout"]["items"]["tax_summary"],
            data["catalog"]["has_tax_summary"],
        )

    assert flags == {
        "outbound_invoice": (True, True),
        "offer": (False, False),
        "credit_note_issued": (True, True),
        "credit_note_received": (True, True),
    }


def test_tax_summary_roundtrips(admin_client) -> None:
    response = _send(
        admin_client,
        "put",
        f"{URL}/outbound_invoice",
        {"layout": _with_tax_summary("outbound_invoice", False)},
    )

    assert response.status_code == 200
    saved = admin_client.get(f"{URL}/outbound_invoice").json()["data"]
    assert saved["layout"]["items"]["tax_summary"] is False


def test_saved_layout_without_the_key_has_it_off(admin_client) -> None:
    layout = _layout("outbound_invoice")
    del layout["items"]["tax_summary"]
    DocumentTemplate.objects.create(target="outbound_invoice", layout=layout)

    data = admin_client.get(f"{URL}/outbound_invoice").json()["data"]

    assert data["layout"]["items"]["tax_summary"] is False


def test_tax_summary_must_be_boolean(admin_client) -> None:
    layout = _layout("outbound_invoice")
    layout["items"]["tax_summary"] = "maybe"

    response = _send(admin_client, "put", f"{URL}/outbound_invoice", {"layout": layout})

    assert response.status_code == 422


@pytest.mark.parametrize("enabled", [True, False])
def test_invoice_renders_the_tax_summary_only_when_on(
    admin_client, invoice_code, enabled
) -> None:
    html = _preview(
        admin_client,
        "outbound_invoice",
        invoice_code,
        _with_tax_summary("outbound_invoice", enabled),
    )

    assert (TAX_TABLE in html) is enabled
    if enabled:
        assert "Sazba" in html and "Základ" in html and "DPH" in html
        # fits its content (not the global 100% table width) and is pinned right
        match = re.search(r"\.tax-summary \{([^}]*)\}", html)
        assert match is not None
        assert "width: auto" in match.group(1)
        assert "margin: 12px 0 0 auto" in match.group(1)


def test_other_documents_ignore_the_tax_summary_flag(admin_client) -> None:
    code = _record_code("outbound_order")

    html = _preview(
        admin_client,
        "outbound_order",
        code,
        _with_tax_summary("outbound_order", True),
    )

    assert TAX_TABLE not in html


@pytest.mark.parametrize("with_address", [True, False])
def test_delivery_note_preview_has_the_ship_to_block(
    admin_client, with_address
) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, index=0)
    order.shipping.name = "Jan Novak" if with_address else ""
    order.shipping.street = "Dlouha 5" if with_address else ""
    order.shipping.city = "Praha" if with_address else ""
    order.shipping.save()

    layout = _layout("delivery_note")
    layout["ship_to"] = {"enabled": True}
    html = _send(
        admin_client,
        "post",
        f"{URL}/delivery_note/preview",
        {"record_code": order.code, "layout": layout},
    ).json()["data"]

    assert ('class="footer footer-ship"' in html) is with_address
    assert ("Dlouha 5" in html) is with_address


def test_catalog_offers_total_weight_summary(admin_client) -> None:
    summaries = {
        f["key"]: f["label"]
        for f in admin_client.get(f"{URL}/outbound_order").json()["data"]["catalog"][
            "summaries"
        ]
    }

    assert summaries["total_weight"] == "Celková hmotnost"


def test_preview_prints_total_order_weight(admin_client) -> None:
    order = OutboundOrderFactory.it(customer=CustomerFactory(), currency="CZK")
    OutboundOrderItemFactory.it(
        order=order,
        amount=Decimal("4"),
        stock_product=StockProductFactory.it(unit_weight=Decimal("2.5")),
    )
    layout = _layout("outbound_order")
    layout["items"]["summaries"] = [{"key": "total_weight", "label": "WEIGHTROW"}]

    response = _send(
        admin_client,
        "post",
        f"{URL}/outbound_order/preview",
        {"record_code": order.code, "layout": layout},
    )

    assert response.status_code == 200
    html = response.json()["data"]
    assert "WEIGHTROW" in html
    assert "10" in html


@pytest.mark.parametrize(
    "target",
    [
        "outbound_invoice",
        "credit_note_issued",
        "delivery_note",
        "outbound_order",
        "offer",
        "issue_note",
    ],
)
def test_catalog_offers_item_weight_column(admin_client, target) -> None:
    columns = {
        f["key"]: f["label"]
        for f in admin_client.get(f"{URL}/{target}").json()["data"]["catalog"][
            "item_columns"
        ]
    }

    assert columns["weight"] == "Hmotnost"


@pytest.mark.parametrize(
    "target, offered",
    [
        ("delivery_note", True),
        ("issue_note", True),
        ("outbound_order", False),
        ("offer", False),
        ("outbound_invoice", False),
    ],
)
def test_catalog_offers_the_ship_to_block_on_outgoing_stock_documents(
    admin_client, target, offered
) -> None:
    template = admin_client.get(f"{URL}/{target}").json()["data"]

    assert template["catalog"]["has_ship_to"] is offered
    assert template["layout"]["ship_to"] == {"enabled": False}


@pytest.mark.parametrize("target", ["delivery_note", "issue_note"])
@pytest.mark.parametrize("enabled", [True, False])
def test_ship_to_toggle_is_persisted(admin_client, target, enabled) -> None:
    layout = _layout(target)
    layout["ship_to"] = {"enabled": enabled}

    saved = _send(admin_client, "put", f"{URL}/{target}", {"layout": layout})

    assert saved.status_code == 200
    loaded = admin_client.get(f"{URL}/{target}").json()["data"]
    assert loaded["layout"]["ship_to"] == {"enabled": enabled}


def test_saved_layout_without_ship_to_has_it_off(admin_client) -> None:
    layout = _layout("delivery_note")
    del layout["ship_to"]
    DocumentTemplate.objects.create(target="delivery_note", layout=layout)

    loaded = admin_client.get(f"{URL}/delivery_note").json()["data"]

    assert loaded["layout"]["ship_to"] == {"enabled": False}


@pytest.mark.parametrize("target", ["delivery_note", "issue_note"])
def test_shipping_fields_are_selectable_and_printed(admin_client, target) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, index=0)
    note = WarehouseOrderOutFactory.it(order=order)
    order.shipping.package_number = "PKG-777"
    order.shipping.save()
    layout = _layout(target)
    layout["header"]["left"] = [
        {"key": "package_number"},
        {"key": "shipped_date"},
        {"key": "shipping_type"},
    ]
    layout["customer"]["fields"] = [{"key": "package_number"}]

    saved = _send(admin_client, "put", f"{URL}/{target}", {"layout": layout})
    html = _send(
        admin_client,
        "post",
        f"{URL}/{target}/preview",
        {"record_code": note.code, "layout": layout},
    )

    assert saved.status_code == 200
    assert html.status_code == 200
    assert "PKG-777" in html.json()["data"]
