import re
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest import mock

import pytest

from apps.warehouse.core.exceptions import (
    InvalidDocumentLayoutError,
    NotFoundException,
)
from apps.warehouse.core.schemas.document_templates import (
    DocumentLayoutSchema,
    DocumentPageSettingsSchema,
    HeaderBlockSchema,
    LayoutFieldSchema,
    LayoutPartSchema,
    PageSchema,
    PaginationSchema,
)
from apps.warehouse.core.services.document_data import SPECS, Kind
from apps.warehouse.core.services.document_fonts import FONTS, FONTS_DIR, WEIGHTS
from apps.warehouse.core.services.document_templates import (
    default_layout,
    document_template_service as service,
    format_value,
    render_inline_markup,
)
from apps.warehouse.models.document_template import DocumentTarget, DocumentTemplate
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.customer import (
    ContactPersonFactory,
    CustomerFactory,
)
from apps.warehouse.tests.factories.manufacturing import (
    ManufacturingOrderFactory,
    ManufacturingOrderItemFactory,
    ManufacturingOrderItemInspectionFactory,
)
from apps.warehouse.tests.factories.product import (
    ProductTypeFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.order import (
    OutboundOrderShippingFactory,
    ShippingTypeFactory,
    CreditNoteCustomerFactory,
    CreditNoteCustomerItemFactory,
    CreditNoteSupplierFactory,
    CreditNoteSupplierItemFactory,
    InboundOrderFactory,
    InvoiceFactory,
    InvoiceItemFactory,
    OutboundCalculationFactory,
    OutboundCalculationItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    InboundWarehouseOrderFactory,
    WarehouseOrderOutFactory,
)

PIXEL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


# documents made of an items table (the reports have their own tests)
TABLE_TARGETS = [
    t
    for t in DocumentTarget
    if t
    not in (
        DocumentTarget.DIMENSIONAL_REPORT_CS,
        DocumentTarget.DIMENSIONAL_REPORT_EN,
        DocumentTarget.CONFORMITY_DECLARATION_CS,
        DocumentTarget.CONFORMITY_DECLARATION_EN,
    )
]


def freeze_time(moment: datetime):
    return mock.patch("django.utils.timezone.now", return_value=moment)


def parts(*keys: str, **options) -> list[LayoutPartSchema]:
    return [LayoutPartSchema(key=k, show_label=False, **options) for k in keys]


def fields(*keys: str) -> list[LayoutFieldSchema]:
    return [LayoutFieldSchema(key=k, label=k.upper()) for k in keys]


@pytest.fixture
def records(db) -> dict[DocumentTarget, str]:
    """One printable record per target -> its code."""
    customer = CustomerFactory(
        name="ACME <b>s.r.o.</b>",
        street="Hlavní 1",
        city="Praha",
        postal_code="11000",
        identification="12345678",
        tax_identification="",
    )
    invoice = InvoiceFactory.it(customer=customer, currency="CZK")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK", invoice=invoice)
    OutboundOrderItemFactory(order=order, total_price=100, unit_price=100)
    InvoiceItemFactory.it(invoice=invoice)
    calculation = OutboundCalculationFactory.it(customer=customer, currency="CZK")
    OutboundCalculationItemFactory(calculation=calculation)
    issued_note = CreditNoteCustomerFactory.it(order=order)
    CreditNoteCustomerItemFactory.it(credit_note=issued_note)
    received_note = CreditNoteSupplierFactory.it(order=InboundOrderFactory.it())
    CreditNoteSupplierItemFactory.it(credit_note=received_note)
    manufacturing = ManufacturingOrderFactory.it(outbound_order=order)
    ManufacturingOrderItemInspectionFactory.it(
        item=ManufacturingOrderItemFactory.it(order=manufacturing)
    )
    return {
        DocumentTarget.GOODS_RECEIPT: InboundWarehouseOrderFactory.it(
            order=InboundOrderFactory.it()
        ).code,
        DocumentTarget.ISSUE_NOTE: WarehouseOrderOutFactory.it(order=order).code,
        DocumentTarget.OUTBOUND_ORDER: order.code,
        DocumentTarget.DELIVERY_NOTE: order.code,
        DocumentTarget.OUTBOUND_INVOICE: invoice.code,
        DocumentTarget.OFFER: calculation.code,
        DocumentTarget.CREDIT_NOTE_ISSUED: issued_note.code,
        DocumentTarget.CREDIT_NOTE_RECEIVED: received_note.code,
        DocumentTarget.DIMENSIONAL_REPORT_CS: manufacturing.code,
        DocumentTarget.DIMENSIONAL_REPORT_EN: manufacturing.code,
        DocumentTarget.CONFORMITY_DECLARATION_CS: order.code,
        DocumentTarget.CONFORMITY_DECLARATION_EN: order.code,
    }


# --- formatting ------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, kind, currency, expected",
    [
        (None, Kind.TEXT, None, ""),
        ("", Kind.MONEY, "CZK", ""),
        ("abc", Kind.TEXT, None, "abc"),
        (date(2026, 3, 7), Kind.DATE, None, "07. 03. 2026"),
        (
            datetime(2026, 3, 7, 14, 5, tzinfo=timezone.utc),
            Kind.DATE,
            None,
            "07. 03. 2026",
        ),
        (date(2026, 3, 7), Kind.DATETIME, None, "07. 03. 2026"),
        (Decimal("3.5000"), Kind.QUANTITY, None, "3.5"),
        (3, Kind.QUANTITY, None, "3"),
        (Decimal("1250"), Kind.MONEY, "CZK", "1250.00 CZK"),
        (-12.345, Kind.MONEY, None, "-12.35"),
        (0, Kind.MONEY, "EUR", "0.00 EUR"),
        (21, Kind.PERCENT, None, "21 %"),
        (Decimal("12.00"), Kind.PERCENT, None, "12 %"),
        (Decimal("10.5"), Kind.PERCENT, None, "10.5 %"),
        (0, Kind.PERCENT, None, "0 %"),
        (Decimal("0.00"), Kind.PERCENT, None, "0 %"),
        (None, Kind.PERCENT, None, ""),
        ("not a date", Kind.DATE, None, "not a date"),
    ],
)
def test_format_value(value, kind, currency, expected) -> None:
    assert format_value(value, kind, currency) == expected


def test_format_datetime_prints_the_date_only() -> None:
    value = datetime(2026, 3, 7, 14, 5, tzinfo=timezone.utc)

    assert format_value(value, Kind.DATETIME) == "07. 03. 2026"


# --- defaults / storage ------------------------------------------------------------


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_default_layout_is_valid_for_every_target(target) -> None:
    assert set(SPECS) == set(DocumentTarget)

    service.validate(target, default_layout(target))


@pytest.mark.django_db
def test_get_layout_default_then_saved_then_reset() -> None:
    target = DocumentTarget.OFFER
    layout, is_default = service.get_layout(target)
    assert is_default and layout == default_layout(target)

    custom = default_layout(target)
    custom.items.columns = fields("product_name", "total_price")
    service.save_template(target, custom)
    saved, is_default = service.get_layout(target)
    assert not is_default
    assert [c.key for c in saved.items.columns] == ["product_name", "total_price"]
    assert DocumentTemplate.objects.filter(target=target).count() == 1

    service.save_template(target, custom)  # saving again updates in place
    assert DocumentTemplate.objects.filter(target=target).count() == 1

    assert service.reset_template(target).is_default
    assert not DocumentTemplate.objects.exists()


@pytest.mark.django_db
def test_list_targets_flags_customised() -> None:
    service.save_template(DocumentTarget.OFFER, default_layout(DocumentTarget.OFFER))

    flags = {t.target: t.is_default for t in service.list_targets()}

    assert flags[DocumentTarget.OFFER] is False
    assert all(v for k, v in flags.items() if k != DocumentTarget.OFFER)


def test_unknown_target() -> None:
    with pytest.raises(NotFoundException):
        service.validate("nope", DocumentLayoutSchema())  # type: ignore[arg-type]


# --- validation --------------------------------------------------------------------


def _with(**changes) -> DocumentLayoutSchema:
    layout = default_layout(DocumentTarget.ISSUE_NOTE)
    for path, value in changes.items():
        block, attr = path.split("__")
        setattr(getattr(layout, block), attr, value)
    return layout


@pytest.mark.parametrize(
    "layout, message",
    [
        (_with(header__left=fields("nope")), "Unknown attribute"),
        (
            _with(header__middle=[LayoutFieldSchema(parts=parts("name", "nope"))]),
            "Unknown attribute.*nope",
        ),
        (_with(items__columns=fields("nope")), "Unknown attribute"),
        (_with(items__summaries=fields("nope")), "Unknown attribute"),
        (_with(items__columns=[]), "at least 1 column"),
    ],
)
def test_invalid_layouts_are_rejected(layout, message) -> None:
    with pytest.raises(InvalidDocumentLayoutError, match=message):
        service.validate(DocumentTarget.ISSUE_NOTE, layout)


def test_empty_items_table_is_fine_when_disabled() -> None:
    layout = _with(items__columns=[], items__enabled=False)

    service.validate(DocumentTarget.ISSUE_NOTE, layout)


def test_party_fields_are_shared_but_header_fields_are_per_document() -> None:
    layout = _with(header__right=fields("issued_date"))  # invoice-only attribute

    with pytest.raises(InvalidDocumentLayoutError):
        service.validate(DocumentTarget.ISSUE_NOTE, layout)
    layout.header.right = fields("order_code")
    layout.customer.fields = fields("email", "phone", "country")
    service.validate(DocumentTarget.ISSUE_NOTE, layout)


# --- rendering ---------------------------------------------------------------------


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_default_render_of_every_target(records, target) -> None:
    html = service.render_record_html(target, records[target])

    assert records[target] in html
    assert "data:image/svg+xml;base64," in html  # the barcode
    if target in (
        DocumentTarget.CONFORMITY_DECLARATION_CS,
        DocumentTarget.CONFORMITY_DECLARATION_EN,
    ):  # text only
        assert "text-block" in html
    else:
        assert "<table" in html


def test_render_uses_the_saved_layout_unless_a_draft_is_given(records) -> None:
    target = DocumentTarget.OFFER
    code = records[target]
    saved = default_layout(target)
    saved.header.title = "Saved title"
    service.save_template(target, saved)
    draft = default_layout(target)
    draft.header.title = "Draft title"

    assert "Saved title" in service.render_record_html(target, code)
    assert "Draft title" in service.render_record_html(target, code, draft)
    assert "Saved title" in service.render_record_html(target, code)  # not persisted


def test_render_rejects_an_invalid_draft(records) -> None:
    draft = default_layout(DocumentTarget.OFFER)
    draft.items.columns = fields("nope")

    with pytest.raises(InvalidDocumentLayoutError):
        service.render_record_html(
            DocumentTarget.OFFER, records[DocumentTarget.OFFER], draft
        )


def test_default_header_prints_code_as_text_and_barcode(records) -> None:
    target = DocumentTarget.OFFER

    html = service.render_record_html(target, records[target])

    assert html.count(records[target]) >= 2  # title + the barcode alt text
    assert 'class="barcode"' in html


def test_party_attributes_follow_the_layout_order_and_skip_empty(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.supplier.enabled = False
    layout.customer.fields = [
        LayoutFieldSchema(key="identification", label="IČO:"),
        LayoutFieldSchema(key="tax_identification", label="DIČ:"),  # empty -> skipped
        LayoutFieldSchema(key="name"),
        LayoutFieldSchema(key="address"),
    ]

    html = service.render_record_html(target, records[target], layout)

    assert "DIČ:" not in html
    ico, name, address = (
        html.index(t) for t in ("12345678", "ACME", "Hlavní 1, 11000 Praha")
    )
    assert ico < name < address
    assert "&lt;b&gt;s.r.o.&lt;/b&gt;" in html  # data are escaped


def test_disabled_blocks_are_not_printed(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.supplier.enabled = False
    layout.customer.enabled = False
    layout.items.enabled = False
    layout.header.left = []
    layout.header.right = []

    html = service.render_record_html(target, records[target], layout)

    assert 'class="party"' not in html
    assert "<table>" not in html
    assert "data:image/svg+xml" not in html


def test_items_columns_and_summaries_follow_the_layout(records) -> None:
    target = DocumentTarget.OUTBOUND_INVOICE
    layout = default_layout(target)
    layout.items.columns = [
        LayoutFieldSchema(key="total_price", label="Sum"),
        LayoutFieldSchema(key="order_code", label="Order"),
    ]
    layout.items.summaries = [
        LayoutFieldSchema(key="items_count", label="Lines"),
        LayoutFieldSchema(key="total_amount", label="Grand total"),
    ]

    html = service.render_record_html(target, records[target], layout)

    assert html.index(">Sum<") < html.index(">Order<")
    assert "Product" not in html and "Cena / MJ" not in html
    assert "100.00 CZK" in html
    assert html.index("Lines") < html.index("Grand total")


@pytest.mark.parametrize(
    "target",
    [
        t
        for t in TABLE_TARGETS
        # credit notes are tax documents: they print the rate by default
        if t
        not in (
            DocumentTarget.ISSUE_NOTE,
            DocumentTarget.CREDIT_NOTE_ISSUED,
            DocumentTarget.CREDIT_NOTE_RECEIVED,
        )
    ],
)
def test_tax_rate_column_is_offered_but_not_in_default_layout(target) -> None:
    columns = {f.key: f for f in SPECS[target].item_columns}

    assert columns["tax_rate"].label == "Sazba DPH"
    assert columns["tax_rate"].kind is Kind.PERCENT
    assert "tax_rate" not in {c.key for c in default_layout(target).items.columns}


def test_issue_note_offers_everything_the_delivery_note_does() -> None:
    issue, delivery = (
        SPECS[t] for t in (DocumentTarget.ISSUE_NOTE, DocumentTarget.DELIVERY_NOTE)
    )

    for block in ("header", "customer", "items", "summaries"):
        assert set(delivery.fields_of(block)) <= set(issue.fields_of(block)), block


def test_invoice_order_code_column_position_is_unchanged() -> None:
    keys = [f.key for f in SPECS[DocumentTarget.OUTBOUND_INVOICE].item_columns]

    assert keys.index("order_code") == 4
    assert keys.index("tax_rate") > keys.index("unit_price_with_tax")


@pytest.mark.parametrize(
    "target",
    [t for t in TABLE_TARGETS if t is not DocumentTarget.ISSUE_NOTE],
)
def test_tax_rate_column_is_rendered(records, target) -> None:
    layout = default_layout(target)
    layout.items.columns = [
        LayoutFieldSchema(key="product_code", label="Code"),
        LayoutFieldSchema(key="tax_rate", label="VAT"),
    ]

    html = service.render_record_html(target, records[target], layout)

    assert ">VAT<" in html


@pytest.mark.django_db
def test_returned_goods_are_not_listed_and_reduce_the_total() -> None:
    customer = CustomerFactory()
    order = OutboundOrderFactory.it(customer=customer, currency="CZK")
    sold = OutboundOrderItemFactory(
        order=order, amount=10, total_price=100, unit_price=10
    )
    OutboundOrderItemFactory(
        order=order,
        amount=3,
        total_price=30,
        unit_price=10,
        is_returned=True,
        returned_from=sold,
    )
    layout = default_layout(DocumentTarget.DELIVERY_NOTE)
    layout.items.columns = fields("product_name", "total_price")
    layout.items.summaries = fields("total_amount")

    html = service.render_record_html(DocumentTarget.DELIVERY_NOTE, order.code, layout)

    assert "(vratka)" not in html
    assert "-30.00 CZK" not in html
    assert "70.00 CZK" in html


def _logo_layout(section: str, block: str = "header") -> DocumentLayoutSchema:
    layout = default_layout(DocumentTarget.OFFER)
    layout.page.logo = PIXEL
    logo = [LayoutFieldSchema(key="logo", show_label=False)]
    if block == "header":
        setattr(layout.header, section, logo)
    else:
        getattr(layout, block).fields = logo
    return layout


@pytest.mark.parametrize(
    "section, block",
    [
        ("left", "header"),
        ("middle", "header"),
        ("right", "header"),
        ("", "supplier"),
        ("", "customer"),
    ],
)
def test_logo_is_printed_wherever_it_is_placed(records, section, block) -> None:
    target = DocumentTarget.OFFER
    layout = _logo_layout(section, block)

    html = service.render_record_html(target, records[target], layout)

    assert html.count(f'src="{PIXEL}"') == 1
    assert 'class="logo-img"' in html


@pytest.mark.parametrize("flag", [True, False])
@pytest.mark.parametrize("has_logo", [True, False])
def test_logo_top_right_is_in_the_title_row_only_with_flag_and_logo(
    records, flag, has_logo
) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.header.title = "Nabidka"
    layout.header.logo_top_right = flag
    layout.page.logo = PIXEL if has_logo else None

    html = service.render_record_html(target, records[target], layout)
    body = html.split("</style>")[1]

    assert ('class="title-row"' in body) is (flag and has_logo)
    assert (f'src="{PIXEL}"' in body) is (flag and has_logo)
    assert "<h1" in body  # the title is always printed


@pytest.mark.parametrize("border", [True, False])
@pytest.mark.parametrize("has_logo", [True, False])
@pytest.mark.parametrize("logo_left", [True, False])
@pytest.mark.parametrize("title", ["Nabidka", ""])
def test_title_row_classes_follow_logo_left_and_border(
    records, logo_left, has_logo, border, title
) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.header.title = title
    layout.header.logo_top_right = True
    layout.header.logo_left = logo_left
    layout.header.title_border = border
    layout.page.logo = PIXEL if has_logo else None

    html = service.render_record_html(target, records[target], layout)
    body = html.split("</style>")[1]

    assert ('class="title-row' in body) is (has_logo or border)
    assert ("title-row logo-left" in body) is (logo_left and has_logo)
    assert ("title-border" in body) is border
    assert (f'src="{PIXEL}"' in body) is has_logo


def test_new_header_flags_default_to_off() -> None:
    header = default_layout(DocumentTarget.OFFER).header

    assert header.logo_left is False
    assert header.title_border is False


@pytest.mark.parametrize("field", ["logo_left", "title_border"])
def test_new_header_flags_survive_export_and_import(records, field) -> None:
    layout = default_layout(DocumentTarget.OFFER)
    setattr(layout.header, field, True)
    service.save_template(DocumentTarget.OFFER, layout)

    archive = service.export_archive()
    service.reset_template(DocumentTarget.OFFER)
    service.import_archive(archive)

    assert getattr(service.get_layout(DocumentTarget.OFFER)[0].header, field)


def test_logo_top_right_survives_export_and_import(records) -> None:
    layout = default_layout(DocumentTarget.OFFER)
    layout.header.logo_top_right = True
    service.save_template(DocumentTarget.OFFER, layout)

    archive = service.export_archive()
    service.reset_template(DocumentTarget.OFFER)
    service.import_archive(archive)

    assert service.get_layout(DocumentTarget.OFFER)[0].header.logo_top_right


def test_logo_can_be_placed_twice(records) -> None:
    target = DocumentTarget.OFFER
    layout = _logo_layout("left")
    layout.supplier.fields = [LayoutFieldSchema(key="logo", show_label=False)]

    html = service.render_record_html(target, records[target], layout)

    assert html.count(f'src="{PIXEL}"') == 2


def test_logo_without_an_uploaded_image_prints_nothing(records) -> None:
    target = DocumentTarget.OFFER
    layout = _logo_layout("left")
    layout.page.logo = None

    html = service.render_record_html(target, records[target], layout)

    assert "logo-img" not in html.split("</style>")[1]


def test_uploaded_logo_is_not_printed_unless_placed(records) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.page.logo = PIXEL

    html = service.render_record_html(target, records[target], layout)

    assert PIXEL not in html


def test_logo_is_never_turned_into_a_barcode(records) -> None:
    target = DocumentTarget.OFFER
    layout = _logo_layout("left")
    layout.header.left = [
        LayoutFieldSchema(key="logo", barcode=True, barcode_text=True)
    ]

    html = service.render_record_html(target, records[target], layout)

    assert f'src="{PIXEL}"' in html
    assert 'class="barcode"' not in html


def test_footer_and_empty_footer(records) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.footer.enabled = True
    layout.footer.text = "Thank <you>"

    html = service.render_record_html(target, records[target], layout)
    assert "Thank &lt;you&gt;" in html

    layout.footer.text = "   "
    html = service.render_record_html(target, records[target], layout)
    assert 'class="footer"' not in html


def test_parties_are_separated_by_a_divider_not_cards(records) -> None:
    target = DocumentTarget.OFFER

    html = service.render_record_html(target, records[target])

    assert ".party + .party {" in html
    assert "border-left: 1px solid" in html
    assert "border-radius" not in html
    assert "background: #f6f8fb" not in html


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_long_unbroken_text_wraps_in_every_target(records, target) -> None:
    html = service.render_record_html(target, records[target])

    assert "overflow-wrap: anywhere;" in html


@pytest.mark.parametrize("length", [1, 300, 5000])
def test_footer_with_long_unbroken_text_renders_html_and_pdf(records, length) -> None:
    target = DocumentTarget.OFFER
    layout, _ = service.get_layout(target)
    layout.footer.enabled = True
    layout.footer.text = "x" * length

    html = service.render_record_html(target, records[target], layout)
    pdf = service.render_record_pdf(target, records[target], layout)

    assert "x" * length in html
    assert pdf.startswith(b"%PDF")


@pytest.mark.parametrize(
    "text",
    [
        "**Platnost zaslané nabídky je 7 dnů.** **Uvádějte číslo.**\nDruhý řádek. \nTřetí řádek.",
        "line one\n\nline three <b>",
        "trailing newline\n",
    ],
)
def test_multiline_footer_uses_br_not_pre_wrap(records, text) -> None:
    # pre-wrap + inline tags + newlines crashed WeasyPrint's layout (AssertionError)
    target = DocumentTarget.OFFER
    layout, _ = service.get_layout(target)
    layout.footer.enabled = True
    layout.footer.text = text

    html = service.render_record_html(target, records[target], layout)
    pdf = service.render_record_pdf(target, records[target], layout)

    assert "pre-wrap" not in html
    assert "<br>" in html or "\n" not in text.strip()
    assert "\nDruhý" not in html
    assert pdf.startswith(b"%PDF")


def test_numeric_cells_stay_on_one_line(records) -> None:
    html = service.render_record_html(
        DocumentTarget.OFFER, records[DocumentTarget.OFFER]
    )

    assert ".right { text-align: right; white-space: nowrap; }" in html


@pytest.mark.django_db
def test_legacy_logo_block_is_migrated_to_an_attribute() -> None:
    layout = default_layout(DocumentTarget.OFFER).model_dump(mode="json")
    layout.pop("page")
    layout["logo"] = {"enabled": True, "image": PIXEL, "align": "right"}
    DocumentTemplate.objects.create(target=DocumentTarget.OFFER, layout=layout)

    loaded, _ = service.get_layout(DocumentTarget.OFFER)

    assert loaded.page.logo == PIXEL
    assert loaded.header.right[0].key == "logo"


@pytest.mark.django_db
def test_legacy_disabled_logo_is_not_placed() -> None:
    layout = default_layout(DocumentTarget.OFFER).model_dump(mode="json")
    layout["logo"] = {"enabled": False, "image": PIXEL, "align": "left"}
    DocumentTemplate.objects.create(target=DocumentTarget.OFFER, layout=layout)

    loaded, _ = service.get_layout(DocumentTarget.OFFER)

    assert all(f.key != "logo" for f in loaded.header.left)


# --- fonts --------------------------------------------------------------------------


def test_default_font_is_the_system_one_without_embedding(records) -> None:
    target = DocumentTarget.OFFER

    html = service.render_record_html(target, records[target])

    assert 'font-family: "DejaVu Sans", sans-serif;' in html
    assert "@font-face" not in html


@pytest.mark.parametrize("key", [k for k, f in FONTS.items() if f.bundled])
def test_bundled_font_is_embedded_never_linked(records, key) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.page.font = key

    html = service.render_record_html(target, records[target], layout)

    assert html.count("@font-face") == 2  # regular + bold
    assert html.count("data:font/woff2;base64,") == 2
    assert f"font-family: {FONTS[key].stack};" in html
    assert "http://" not in html and "https://" not in html


@pytest.mark.parametrize("key", list(FONTS))
def test_pdf_renders_with_every_font(records, key) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.page.font = key

    assert service.render_record_pdf(target, records[target], layout).startswith(
        b"%PDF"
    )


def test_every_bundled_font_has_files_and_a_license() -> None:
    for font in FONTS.values():
        if font.bundled:
            for weight in WEIGHTS:
                assert (FONTS_DIR / font.key / f"{font.key}-{weight}.woff2").is_file()
            assert (FONTS_DIR / font.key / "LICENSE").is_file()


def test_unknown_font_is_rejected() -> None:
    with pytest.raises(ValueError):
        PageSchema(font="comic-sans")


def test_code_that_cannot_be_a_barcode_is_still_printed(records) -> None:
    from apps.warehouse.core.services.document_templates import barcode_svg

    assert not barcode_svg.is_encodable("PŘ-1")
    html = service.render_record_html(
        DocumentTarget.OFFER, records[DocumentTarget.OFFER]
    )  # sanity: normal codes render a barcode image
    assert 'class="barcode"' in html


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_list_records(records, target) -> None:
    codes = [r.code for r in service.list_records(target)]

    # delivery notes are listed (and printed) per výdejka
    expected = records[
        DocumentTarget.ISSUE_NOTE if target == DocumentTarget.DELIVERY_NOTE else target
    ]
    assert expected in codes
    assert service.list_records(target, "zzz-no-such-record") == []


def test_pdf_is_rendered(records) -> None:
    pdf = service.render_record_pdf(DocumentTarget.OFFER, records[DocumentTarget.OFFER])

    assert pdf.startswith(b"%PDF")


# --- header sections, caption toggle, composites, barcode modifier ------------------


def _layout_with_header(
    target=DocumentTarget.OFFER, **sections
) -> DocumentLayoutSchema:
    layout = default_layout(target)
    layout.header.left = layout.header.middle = layout.header.right = []
    for name, refs in sections.items():
        setattr(layout.header, name, refs)
    return layout


def test_header_sections_are_placed_left_middle_right(records) -> None:
    target = DocumentTarget.OFFER
    layout = _layout_with_header(
        left=[LayoutFieldSchema(key="external_code", label="L:")],
        middle=[LayoutFieldSchema(key="state", label="M:")],
        right=[LayoutFieldSchema(key="currency", label="R:")],
    )

    html = service.render_record_html(target, records[target], layout)

    assert html.index('class="sec-left"') < html.index("L:")
    assert html.index("L:") < html.index('class="sec-middle"') < html.index("M:")
    assert html.index("M:") < html.index('class="sec-right"') < html.index("R:")


def test_empty_middle_section_keeps_the_right_one_on_the_right(records) -> None:
    target = DocumentTarget.OFFER
    layout = _layout_with_header(right=[LayoutFieldSchema(key="currency", label="R:")])

    html = service.render_record_html(target, records[target], layout)

    assert 'class="sec-left"' in html and 'class="sec-middle"' in html


@pytest.mark.parametrize(
    "show_label, label, printed",
    [(True, "Měna:", True), (False, "Měna:", False), (True, "", False)],
)
def test_caption_can_be_hidden(records, show_label, label, printed) -> None:
    target = DocumentTarget.OFFER
    layout = _layout_with_header(
        right=[LayoutFieldSchema(key="currency", label=label, show_label=show_label)]
    )

    html = service.render_record_html(target, records[target], layout)

    assert ("Měna:" in html) is printed
    assert "CZK" in html  # the value stays


def test_caption_can_be_hidden_in_every_block(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.customer.fields = [
        LayoutFieldSchema(key="identification", label="ICO-CAP", show_label=False)
    ]
    layout.items.columns = [
        LayoutFieldSchema(key="product_code", label="COL-CAP", show_label=False)
    ]
    layout.items.summaries = [
        LayoutFieldSchema(key="items_count", label="SUM-CAP", show_label=False)
    ]

    html = service.render_record_html(target, records[target], layout)

    assert "CAP" not in html
    assert "12345678" in html


def test_composite_row_chains_values_on_one_line(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.customer.fields = [
        LayoutFieldSchema(
            parts=parts(
                "street", "postal_code", "city", "tax_identification"
            ),  # last empty
            label="Adresa:",
            separator=" | ",
        )
    ]

    html = service.render_record_html(target, records[target], layout)

    assert "Adresa:" in html
    chained = re.sub(r"<[^>]+>", "", html.split("Adresa:")[1].split("</p>")[0])
    assert chained.split() == ["Hlavní", "1", "|", "11000", "|", "Praha"]
    assert "EMPTY" not in chained


def test_composite_column_stacks_values(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.items.columns = [
        LayoutFieldSchema(
            parts=parts("product_code", "product_name"),
            direction="column",
            show_label=False,
        )
    ]

    html = service.render_record_html(target, records[target], layout)

    row = html.split("<tbody>")[1].split("</tbody>")[0]
    assert row.count("<div>") == 2
    assert "<th></th>" in html  # no caption -> empty header cell


def test_composite_without_filled_values_is_skipped(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.customer.fields = [
        LayoutFieldSchema(parts=parts("tax_identification"), label="EMPTY-COMPOSITE")
    ]

    html = service.render_record_html(target, records[target], layout)

    assert "EMPTY-COMPOSITE" not in html


@pytest.mark.parametrize(
    "ref",
    [
        {},  # neither key nor parts
        {"key": "name", "parts": [{"key": "name"}]},  # both
        {"key": "name", "text": "x"},  # attribute and static text
        {"parts": [{"key": "a", "text": "b"}]},  # a part cannot be both
        {"parts": [{}]},
        {"key": "name", "font_size": 5},
        {"key": "name", "font_size": 73},
        {"parts": [{"key": "a"}], "barcode": True},  # barcode is per part
        {"parts": [{"key": "a"}] * 11},  # too many parts
        {"key": "name", "direction": "diagonal"},
    ],
)
def test_malformed_field_is_rejected(ref) -> None:
    with pytest.raises(ValueError):
        LayoutFieldSchema(**ref)


def test_barcode_modifier_works_on_any_attribute_even_in_a_table_cell(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.header.left = layout.header.right = []
    layout.items.columns = [
        LayoutFieldSchema(key="product_code", barcode=True),
        LayoutFieldSchema(key="product_name"),
    ]

    html = service.render_record_html(target, records[target], layout)

    body = html.split("<tbody>")[1]
    assert body.count('class="barcode"') == 1  # one row, product_code only
    assert "data:image/svg+xml;base64," not in html.split("<tbody>")[0]


def test_barcode_modifier_on_unencodable_value_falls_back_to_text(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = _layout_with_header(target)
    customer = CustomerFactory(name="Přílišžluťoučký")
    layout.customer.fields = [LayoutFieldSchema(key="name", barcode=True)]
    layout.supplier.enabled = False
    code = records[target]
    from apps.warehouse.models.orders import OutboundOrder

    OutboundOrder.objects.filter(code=code).update(customer=customer)

    html = service.render_record_html(target, code, layout)

    assert "Přílišžluťoučký" in html
    assert 'class="barcode"' not in html


def test_barcode_on_a_composite_encodes_each_part(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = _layout_with_header(
        target,
        left=[LayoutFieldSchema(parts=parts("code", "external_code", barcode=True))],
    )

    html = service.render_record_html(target, records[target], layout)

    assert html.count('class="barcode"') >= 1


# --- customer contact person ----------------------------------------------------------


@pytest.fixture
def order_with_contact(db) -> str:
    customer = CustomerFactory()
    contact = ContactPersonFactory(
        customer=customer,
        title_pre="Ing.",
        first_name="Jana",
        middle_name="",
        last_name="Nováková",
        title_post="",
        email="jana@example.com",
        phone="+420 111 222 333",
        street="Kontaktní 5",
        city="Brno",
        postal_code="60200",
        state="CZ",
        note="Ring twice",
    )
    return OutboundOrderFactory.it(customer=customer, contact=contact).code


@pytest.mark.parametrize(
    "key, expected",
    [
        ("contact_name", "Ing. Jana Nováková"),
        ("contact_email", "jana@example.com"),
        ("contact_phone", "+420 111 222 333"),
        ("contact_address", "Kontaktní 5, 60200 Brno"),
        ("contact_street", "Kontaktní 5"),
        ("contact_city", "Brno"),
        ("contact_postal_code", "60200"),
        ("contact_country", "CZ"),
        ("contact_note", "Ring twice"),
    ],
)
def test_customer_block_can_print_the_selected_contact(
    order_with_contact, key, expected
) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.customer.fields = [LayoutFieldSchema(key=key)]

    html = service.render_record_html(target, order_with_contact, layout)

    assert expected in html


def test_contact_attributes_are_offered_only_for_documents_with_a_contact() -> None:
    def customer_keys(target):
        return {f.key for f in service.get_template(target).catalog.customer_fields}

    for target in (
        DocumentTarget.DELIVERY_NOTE,
        DocumentTarget.OFFER,
        DocumentTarget.ISSUE_NOTE,
    ):
        assert "contact_name" in customer_keys(target)
    for target in (DocumentTarget.OUTBOUND_INVOICE, DocumentTarget.GOODS_RECEIPT):
        assert "contact_name" not in customer_keys(target)
        layout = default_layout(target)
        layout.customer.fields = [LayoutFieldSchema(key="contact_name")]
        with pytest.raises(InvalidDocumentLayoutError):
            service.validate(target, layout)


def test_supplier_block_has_no_contact_attributes() -> None:
    layout = default_layout(DocumentTarget.DELIVERY_NOTE)
    layout.supplier.fields = [LayoutFieldSchema(key="contact_name")]

    with pytest.raises(InvalidDocumentLayoutError):
        service.validate(DocumentTarget.DELIVERY_NOTE, layout)


def test_order_without_a_contact_prints_nothing_for_contact_attributes(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.customer.fields = [LayoutFieldSchema(key="contact_name", label="KONTAKT")]

    html = service.render_record_html(target, records[target], layout)

    assert "KONTAKT" not in html


# --- pagination -----------------------------------------------------------------------


def test_pagination_is_off_by_default(records) -> None:
    html = service.render_record_html(
        DocumentTarget.OFFER, records[DocumentTarget.OFFER]
    )

    assert "counter(page)" not in html


@pytest.mark.parametrize(
    "position",
    [
        "top-left",
        "top-center",
        "top-right",
        "bottom-left",
        "bottom-center",
        "bottom-right",
    ],
)
def test_pagination_prints_the_page_number_in_the_chosen_place(
    records, position
) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.pagination = PaginationSchema(enabled=True, position=position)

    html = service.render_record_html(target, records[target], layout)

    assert f"@{position} {{ content: counter(page)" in html


def test_pagination_position_is_restricted() -> None:
    with pytest.raises(ValueError):
        PaginationSchema(position="center; } body { display: none")  # type: ignore[arg-type]


def test_pdf_with_pagination_is_rendered(records) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.pagination = PaginationSchema(enabled=True)

    assert service.render_record_pdf(target, records[target], layout).startswith(
        b"%PDF"
    )


# --- layouts saved before sections / composites existed -------------------------------


@pytest.mark.parametrize("show_barcode", [True, False])
@pytest.mark.django_db
def test_layout_saved_with_the_old_header_still_loads(show_barcode) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target).model_dump(mode="json")
    layout["header"] = {
        "title": "Nabídka",
        "show_barcode": show_barcode,
        "fields": [{"key": "created", "label": "Vytvořeno"}],
    }
    DocumentTemplate.objects.create(target=target, layout=layout)

    loaded, is_default = service.get_layout(target)

    assert not is_default
    assert [f.key for f in loaded.header.right] == ["created"]
    assert [f.barcode for f in loaded.header.left] == [False, True][: 1 + show_barcode]
    assert loaded.header.middle == []
    service.validate(target, loaded)


# --- font size, bold / muted, barcode text, static text, printed, margins -------------


def _customer_line(target, records, ref) -> str:
    layout = default_layout(target)
    layout.supplier.enabled = False
    layout.customer.fields = [ref]
    return service.render_record_html(target, records[target], layout)


def test_font_size_bold_and_muted_style_the_value(records) -> None:
    html = _customer_line(
        DocumentTarget.DELIVERY_NOTE,
        records,
        LayoutFieldSchema(key="identification", font_size=20, bold=True, muted=True),
    )

    assert '<span class="v bold muted" style="font-size: 20px">12345678</span>' in html


def test_unstyled_value_has_no_inline_style(records) -> None:
    html = _customer_line(
        DocumentTarget.DELIVERY_NOTE, records, LayoutFieldSchema(key="identification")
    )

    assert '<span class="v">12345678</span>' in html


def test_font_size_scales_the_barcode_too(records) -> None:
    html = _customer_line(
        DocumentTarget.DELIVERY_NOTE,
        records,
        LayoutFieldSchema(key="identification", barcode=True, font_size=30),
    )

    # the barcode height is in em, so the size of the wrapper scales it
    assert 'style="font-size: 30px"><span class="bc"><img class="barcode"' in html
    assert (
        "em;" in html
        and ".barcode { display: block; margin: 0 auto; height: 3.6em" in html
    )


@pytest.mark.parametrize("barcode_text, printed", [(True, True), (False, False)])
def test_barcode_text_prints_the_value_under_the_barcode(
    records, barcode_text, printed
) -> None:
    html = _customer_line(
        DocumentTarget.DELIVERY_NOTE,
        records,
        LayoutFieldSchema(
            key="identification", barcode=True, barcode_text=barcode_text
        ),
    )

    assert ('<span class="bc-text">12345678</span>' in html) is printed


def test_barcode_text_is_ignored_without_a_barcode_or_when_not_encodable(
    records,
) -> None:
    plain = _customer_line(
        DocumentTarget.DELIVERY_NOTE,
        records,
        LayoutFieldSchema(key="identification", barcode_text=True),
    )
    assert "bc-text" not in plain.split("</style>")[1]

    unencodable = _customer_line(
        DocumentTarget.DELIVERY_NOTE,
        records,
        LayoutFieldSchema(text="Příliš", barcode=True, barcode_text=True),
    )
    assert "bc-text" not in unencodable.split("</style>")[1]
    assert "Příliš" in unencodable


def test_composite_parts_have_their_own_options(records) -> None:
    ref = LayoutFieldSchema(
        label="Who",
        show_label=True,
        parts=[
            LayoutPartSchema(key="identification", show_label=False, bold=True),
            LayoutPartSchema(key="tax_identification", show_label=False),  # empty
            LayoutPartSchema(key="name", label="Name:", show_label=True, muted=True),
            LayoutPartSchema(text="STATIC", show_label=False, font_size=9),
            LayoutPartSchema(key="postal_code", show_label=False, barcode=True),
        ],
        separator=" / ",
    )

    html = _customer_line(DocumentTarget.DELIVERY_NOTE, records, ref)

    assert "Who" in html
    assert '<span class="v bold">12345678</span>' in html
    assert '<span class="v muted">' in html
    assert '<span class="v" style="font-size: 9px">STATIC</span>' in html
    assert html.count('class="barcode"') >= 1


def test_composite_style_applies_to_the_whole_value(records) -> None:
    ref = LayoutFieldSchema(
        parts=parts("identification", "city"), bold=True, font_size=12
    )

    html = _customer_line(DocumentTarget.DELIVERY_NOTE, records, ref)

    assert (
        '<span class="v bold" style="font-size: 12px"><span class="v">12345678' in html
    )


def test_static_text_is_escaped_and_can_have_a_caption(records) -> None:
    html = _customer_line(
        DocumentTarget.DELIVERY_NOTE,
        records,
        LayoutFieldSchema(text="Thanks <b>!</b>", label="Note:"),
    )

    assert "Note:" in html
    assert "Thanks &lt;b&gt;!&lt;/b&gt;" in html


def test_static_text_works_in_a_table_cell(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.items.columns = [LayoutFieldSchema(text="PCS", label="Unit")]

    html = service.render_record_html(target, records[target], layout)

    assert "<td>" in html and ">PCS<" in html


def test_printed_timestamp_is_evaluated_at_print_time(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = _layout_with_header(
        target, right=[LayoutFieldSchema(key="printed_at", label="Vystaveno:")]
    )
    first = datetime(2030, 1, 2, 3, 4, tzinfo=timezone.utc)
    later = datetime(2031, 5, 6, 7, 8, tzinfo=timezone.utc)

    with freeze_time(first):
        one = service.render_record_html(target, records[target], layout)
    with freeze_time(later):
        two = service.render_record_html(target, records[target], layout)

    assert "Vystaveno:" in one
    assert "02. 01. 2030" in one and "02. 01. 2030" not in two
    assert "06. 05. 2031" in two


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_printed_timestamp_is_offered_in_every_block(target) -> None:
    catalog = service.get_template(target).catalog

    for block in (
        catalog.header_fields,
        catalog.supplier_fields,
        catalog.customer_fields,
        catalog.item_columns,
        catalog.summaries,
    ):
        assert "printed_at" in {f.key for f in block}


def test_printed_timestamp_in_items_and_summaries(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.items.columns = fields("printed_at")
    layout.items.summaries = fields("printed_at")

    with freeze_time(datetime(2032, 9, 9, 9, 9, tzinfo=timezone.utc)):
        html = service.render_record_html(target, records[target], layout)

    assert html.count("09. 09. 2032") == 2


def test_default_page_margins_and_custom_ones(records) -> None:
    target = DocumentTarget.OFFER
    default = service.render_record_html(target, records[target])
    layout = default_layout(target)
    layout.page = PageSchema(
        margin_top=0, margin_right=1, margin_bottom=20, margin_left=200
    )
    custom = service.render_record_html(target, records[target], layout)

    assert "margin: 30px 30px 30px 30px;" in default
    assert "margin: 0px 1px 20px 200px;" in custom


@pytest.mark.parametrize(
    "field", ["margin_top", "margin_right", "margin_bottom", "margin_left"]
)
@pytest.mark.parametrize("value", [-1, 201])
def test_page_margins_are_bounded(field, value) -> None:
    with pytest.raises(ValueError):
        PageSchema(**{field: value})


def test_pdf_without_margins_is_rendered(records) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.page = PageSchema(
        margin_top=0, margin_right=0, margin_bottom=0, margin_left=0
    )

    assert service.render_record_pdf(target, records[target], layout).startswith(
        b"%PDF"
    )


@pytest.mark.django_db
def test_layout_saved_with_string_part_composites_still_loads() -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target).model_dump(mode="json")
    layout["customer"]["fields"] = [
        {"parts": ["street", "city"], "barcode": True, "separator": " - "}
    ]
    layout["header"]["left"] = [{"parts": ["code"], "direction": "column"}]
    layout["items"]["columns"] = [{"parts": ["product_code"]}]
    del layout["page"]
    DocumentTemplate.objects.create(target=target, layout=layout)

    loaded, _ = service.get_layout(target)

    field = loaded.customer.fields[0]
    assert [(p.key, p.barcode, p.show_label) for p in field.parts] == [
        ("street", True, False),
        ("city", True, False),
    ]
    assert not field.barcode and field.separator == " - "
    assert loaded.header.left[0].direction == "column"
    assert loaded.page == PageSchema()
    service.validate(target, loaded)


# --- delivery code (customer's code, ours otherwise) --------------------------------


@pytest.mark.parametrize(
    "customer_code, expected",
    [
        (None, "OUR-1"),
        ("", "OUR-1"),
        ("THEIRS-9", "THEIRS-9"),
    ],
)
def test_delivery_code_falls_back_to_the_internal_code(customer_code, expected) -> None:
    from apps.warehouse.core.services.document_data import _price_item

    row = _price_item(
        {
            "index": 0,
            "amount": 1,
            "product": {"code": "OUR-1", "name": "Thing", "unit": "ks"},
            "customer_product_code": customer_code,
        },
        unit_price=1,
        total_price=1,
    )

    assert row["delivery_code"] == expected


@pytest.mark.parametrize(
    "target",
    [
        DocumentTarget.OUTBOUND_INVOICE,
        DocumentTarget.DELIVERY_NOTE,
        DocumentTarget.OFFER,
        DocumentTarget.ISSUE_NOTE,
    ],
)
def test_delivery_code_is_offered_for_customer_facing_documents(target) -> None:
    assert "delivery_code" in SPECS[target].fields_of("items")


@pytest.mark.parametrize("requires_own_codes", [True, False])
def test_delivery_note_prints_customer_code_only_when_required(
    db, requires_own_codes
) -> None:
    from apps.warehouse.tests.factories.product import (
        CustomerProductCodeFactory,
        StockProductFactory,
    )

    customer = CustomerFactory(requires_own_codes=requires_own_codes)
    product = StockProductFactory()
    CustomerProductCodeFactory.it(customer=customer, product=product, code="THEIRS-42")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK")
    OutboundOrderItemFactory(order=order, stock_product=product)
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.items.columns = [LayoutFieldSchema(key="delivery_code", label="Kód")]

    html = str(service.render_record_html(target, order.code, layout))

    expected = "THEIRS-42" if requires_own_codes else product.code
    assert f">{expected}</span>" in html
    assert ("THEIRS-42" in html) is requires_own_codes


@pytest.mark.parametrize("requires_own_codes", [True, False])
def test_issue_note_takes_the_delivery_code_from_the_parent_order(
    db, requires_own_codes
) -> None:
    from apps.warehouse.tests.factories.product import (
        CustomerProductCodeFactory,
        StockProductFactory,
    )

    customer = CustomerFactory(requires_own_codes=requires_own_codes)
    product = StockProductFactory()
    CustomerProductCodeFactory.it(customer=customer, product=product, code="THEIRS-42")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK")
    order_item = OutboundOrderItemFactory(order=order, stock_product=product)
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=note, source_order_item=order_item
    )
    target = DocumentTarget.ISSUE_NOTE
    layout = default_layout(target)
    layout.items.columns = [LayoutFieldSchema(key="delivery_code", label="Kód")]

    html = str(service.render_record_html(target, note.code, layout))

    expected = "THEIRS-42" if requires_own_codes else product.code
    assert f">{expected}</span>" in html
    assert ("THEIRS-42" in html) is requires_own_codes


# --- OP has its own template, separate from the delivery note ----------------------


def test_outbound_order_and_delivery_note_are_customised_independently(records) -> None:
    op, note = DocumentTarget.OUTBOUND_ORDER, DocumentTarget.DELIVERY_NOTE
    layout = default_layout(op)
    layout.header.title = "Objednávka OP"

    service.save_template(op, layout)

    assert service.get_layout(op)[0].header.title == "Objednávka OP"
    assert service.get_layout(note) == (default_layout(note), True)
    assert "Objednávka OP" in service.render_record_html(op, records[op])
    assert "Objednávka OP" not in service.render_record_html(note, records[note])


# --- footer formatting -------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("plain", "plain"),
        ("**bold**", "<strong>bold</strong>"),
        ("*italic*", "<em>italic</em>"),
        ("__under__", "<u>under</u>"),
        ("**b** and *i*", "<strong>b</strong> and <em>i</em>"),
        ("**bold** *both*", "<strong>bold</strong> <em>both</em>"),
        ("** spaced **", "** spaced **"),
        ("a * b * c", "a * b * c"),  # lone asterisks stay
        ("2*3*4", "2*3*4"),
        ("**unclosed", "**unclosed"),
        ("", ""),
        ("<script>alert(1)</script>", "&lt;script&gt;alert(1)&lt;/script&gt;"),
        ("**<b>x</b>**", "<strong>&lt;b&gt;x&lt;/b&gt;</strong>"),
        ("line 1\nline 2", "line 1\nline 2"),
        ("**two\nlines**", "<strong>two\nlines</strong>"),
    ],
)
def test_render_inline_markup(text, expected) -> None:
    assert render_inline_markup(text) == expected


def test_footer_is_rendered_with_basic_formatting(records) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.footer.enabled = True
    layout.footer.text = "Thanks **a lot** <i>x</i>"

    html = service.render_record_html(target, records[target], layout)

    assert "Thanks <strong>a lot</strong> &lt;i&gt;x&lt;/i&gt;" in html


# --- layout CSS: table cells centred, party blocks centred but text left-aligned ---------------


def test_table_cells_centred_and_party_text_left_aligned(records) -> None:
    target = DocumentTarget.OFFER

    html = service.render_record_html(target, records[target])

    assert "vertical-align: middle" in html
    assert not re.search(r"\.party \{[^}]*text-align: center", html)
    assert re.search(r"\.party-rows \{[^}]*text-align: left", html)
    assert re.search(r'<div class="party">\s*<div>\s*<div class="party-rows">', html)


# --- footer sticks to the bottom of the (last) page --------------------------------


def _footer_layout(target: DocumentTarget) -> DocumentLayoutSchema:
    layout = default_layout(target)
    layout.footer.enabled = True
    layout.footer.text = "Footer"
    return layout


@pytest.mark.parametrize(
    "free, expected_margin",
    [(500, "calc(6px + 498px)"), (3, "calc(6px + 1px)"), (2, None), (0, None)],
)
def test_pdf_footer_gap_is_measured_and_applied(records, free, expected_margin) -> None:
    target = DocumentTarget.OFFER
    printed: list[str] = []

    def fake_print(content_html: str, label: str = "") -> bytes:
        printed.append(content_html)
        return b"%PDF"

    with (
        mock.patch(
            "apps.warehouse.core.services.document_templates.free_space_below",
            return_value=free,
        ),
        mock.patch(
            "apps.warehouse.core.services.document_templates.print_html_to_pdf",
            side_effect=fake_print,
        ),
    ):
        service.render_record_pdf(target, records[target], _footer_layout(target))

    assert len(printed) == 1
    if expected_margin:
        assert f'style="margin-top: {expected_margin}"' in printed[0]
    else:
        assert 'class="footer" style' not in printed[0]


def test_footer_gap_is_applied_inline_only_when_given(records) -> None:
    target = DocumentTarget.OFFER
    layout = _footer_layout(target)

    plain = service.render_record_html(target, records[target], layout)
    pushed = service.render_record_html(target, records[target], layout, footer_gap=321)

    assert 'style="margin-top: calc(6px + 321px)"' in pushed
    assert 'class="footer" style' not in plain


def test_footer_sits_at_the_bottom_of_a_short_document(records) -> None:
    from apps.warehouse.core.services.pdf import free_space_below

    target = DocumentTarget.OFFER
    layout = _footer_layout(target)
    html = service.render_record_html(target, records[target], layout)
    gap = free_space_below(html, "footer")
    assert gap > 300  # a short document leaves most of the page free

    pushed = service.render_record_html(
        target, records[target], layout, footer_gap=gap - 2
    )

    assert free_space_below(pushed, "footer") <= 4
    from weasyprint import HTML  # type: ignore[import-untyped]

    assert len(HTML(string=pushed).render().pages) == 1  # no spill-over page


def test_footer_gap_without_a_footer_is_zero(records) -> None:
    from apps.warehouse.core.services.pdf import free_space_below

    html = service.render_record_html(
        DocumentTarget.OFFER, records[DocumentTarget.OFFER]
    )

    assert free_space_below(html, "footer") == 0


# --- page settings shared by all documents -----------------------------------------


def test_apply_page_settings_to_all_documents(records) -> None:
    settings = DocumentPageSettingsSchema(
        page=PageSchema(margin_top=10, margin_left=55, font="inter", logo=PIXEL),
        pagination=PaginationSchema(enabled=True, position="top-center"),
    )
    custom = default_layout(DocumentTarget.OFFER)
    custom.header.title = "Keep me"
    service.save_template(DocumentTarget.OFFER, custom)

    targets = service.apply_page_settings_to_all(settings)

    assert {t.target for t in targets} == set(DocumentTarget)
    assert all(not t.is_default for t in targets)
    for target in DocumentTarget:
        layout, _ = service.get_layout(target)
        assert layout.page == settings.page
        assert layout.pagination == settings.pagination
    # nothing else is touched
    assert service.get_layout(DocumentTarget.OFFER)[0].header.title == "Keep me"
    assert (
        service.get_layout(DocumentTarget.ISSUE_NOTE)[0].header
        == default_layout(DocumentTarget.ISSUE_NOTE).header
    )


# --- header sizing, party text alignment ----------------------------------------------


def test_header_sections_do_not_inherit_the_nowrap_of_table_cells(records) -> None:
    target = DocumentTarget.OFFER

    html = service.render_record_html(target, records[target])

    # a class shared with the right-aligned table cells would stop long text from wrapping
    assert 'class="sec-right"' in html
    assert not re.search(r'<div class="right"', html)
    assert ".header-sections > div { flex: 0 1 auto" in html


@pytest.mark.parametrize(
    "middle, expected",
    [
        ([LayoutFieldSchema(key="state", label="M:")], True),
        ([], False),
    ],
)
def test_centered_header_layout_only_with_a_printed_middle(
    records, middle, expected
) -> None:
    target = DocumentTarget.OFFER
    layout = _layout_with_header(
        left=[LayoutFieldSchema(key="external_code", label="L:")], middle=middle
    )

    html = service.render_record_html(target, records[target], layout)

    assert ('class="header-sections has-middle"' in html) is expected


def test_party_text_is_left_aligned_inside_the_centered_block(records) -> None:
    target = DocumentTarget.OFFER

    html = service.render_record_html(target, records[target])

    assert re.search(r"\.party-rows \{[^}]*text-align: left", html)
    assert html.count('<div class="party-rows">') == 2


# --- norm of the product ------------------------------------------------------------


@pytest.mark.parametrize("target", TABLE_TARGETS)
def test_norm_is_offered_as_an_item_column(target) -> None:
    assert SPECS[target].fields_of("items")["norm"].label == "Norma"


@pytest.mark.parametrize(
    "product, expected",
    [
        ({"code": "A", "name": "n", "norm": {"label": "DIN 84"}}, "DIN 84"),
        ({"code": "A", "name": "n", "norm": None}, None),
        ({"code": "A", "name": "n"}, None),
    ],
)
def test_priced_item_row_carries_the_norm_label(product, expected) -> None:
    from apps.warehouse.core.services.document_data import _price_item

    row = _price_item(
        {"index": 0, "amount": 1, "product": product},
        unit_price=1,
        total_price=1,
    )

    assert row["norm"] == expected


@pytest.mark.parametrize("with_norm", [True, False])
def test_delivery_note_prints_the_product_norm(db, with_norm) -> None:
    from apps.warehouse.tests.factories.product import NormFactory, StockProductFactory

    product = StockProductFactory(norm=NormFactory(code="84") if with_norm else None)
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, stock_product=product)
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.items.columns = [LayoutFieldSchema(key="norm", label="Norma")]
    service.validate(target, layout)

    html = str(service.render_record_html(target, order.code, layout))

    assert ("DIN 84" in html) is with_norm


def test_issue_note_prints_the_product_norm(db) -> None:
    from apps.warehouse.tests.factories.product import NormFactory, StockProductFactory

    product = StockProductFactory(norm=NormFactory(code="933"))
    order = OutboundOrderFactory.it(currency="CZK")
    order_item = OutboundOrderItemFactory(order=order, stock_product=product)
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=note, source_order_item=order_item
    )
    target = DocumentTarget.ISSUE_NOTE
    layout = default_layout(target)
    layout.items.columns = [LayoutFieldSchema(key="norm", label="Norma")]

    html = str(service.render_record_html(target, note.code, layout))

    assert "DIN 933" in html


# --- prices incl. VAT ---------------------------------------------------------------


@pytest.mark.parametrize(
    "target",
    [t for t in DocumentTarget if "unit_price" in SPECS[t].fields_of("items")],
)
def test_unit_price_with_tax_is_offered_as_an_item_column(target) -> None:
    assert SPECS[target].fields_of("items")["unit_price_with_tax"].label == "Cena s DPH"
    assert SPECS[target].fields_of("items")["total_price_with_tax"].label == (
        "Cena celkem s DPH"
    )
    assert SPECS[target].fields_of("summaries")["total_amount_with_tax"].label == (
        "Celkem s DPH"
    )


@pytest.mark.parametrize(
    "target",
    [t for t in DocumentTarget if "unit_price" not in SPECS[t].fields_of("items")],
)
def test_unpriced_documents_offer_no_tax_columns(target) -> None:
    assert "unit_price_with_tax" not in SPECS[target].fields_of("items")
    assert "total_amount_with_tax" not in SPECS[target].fields_of("summaries")


@pytest.mark.parametrize(
    "amount, rate, expected",
    [
        ("100", "21", "121.00"),
        ("100", "0", "100.00"),
        ("100", "12", "112.00"),
        ("0.99", "21", "1.20"),  # 1.1979 rounds half up
        ("10.00", "10.5", "11.05"),
        ("100", None, "121.00"),  # unknown rate -> the default one
        ("-100", "21", "-121.00"),  # returned goods
    ],
)
def test_with_tax(amount, rate, expected) -> None:
    from apps.warehouse.core.services.document_data import _with_tax

    assert _with_tax(Decimal(amount), rate) == Decimal(expected)


def test_summary_with_tax_adds_each_row_by_its_own_rate() -> None:
    from apps.warehouse.core.services.document_data import (
        _price_item,
        _priced_summaries,
    )

    def row(rate, price, returned=False):
        return _price_item(
            {
                "index": 0,
                "amount": 1,
                "is_returned": returned,
                "product": {"code": "A", "name": "n", "tax_rate": rate},
            },
            unit_price=price,
            total_price=price,
        )

    items = [row(21, 100), row(12, 100), row(0, 50), row(21, 100, returned=True)]

    summaries = _priced_summaries(items)

    assert summaries["total_amount"] == Decimal("150")
    # 121 + 112 + 50 - 121
    assert summaries["total_amount_with_tax"] == Decimal("162.00")
    assert items[1]["unit_price_with_tax"] == Decimal("112.00")
    assert [i["total_price_with_tax"] for i in items] == [
        Decimal("121.00"),
        Decimal("112.00"),
        Decimal("50.00"),
        Decimal("-121.00"),
    ]


@pytest.mark.parametrize(
    "rows, expected",
    [
        # 3 x 0.10 at 21 %: per-sum 0.30 * 1.21 = 0.363 -> 0.36 (per-row would be 0.37)
        ([("0.10", 21)] * 3, "0.36"),
        # 10 x 0.01 at 21 %: per-sum 0.121 -> 0.12 (per-row would be 0.10)
        ([("0.01", 21)] * 10, "0.12"),
        # rates are grouped: 100 * 1.21 + 50 * 1.12 + 10 * 1.00
        ([("100", 21), ("50", 12), ("10", 0)], "187.00"),
        # unknown rate falls back to the default one
        ([("100", None)], "121.00"),
        # returned goods (negative rows) are subtracted inside their rate group
        ([("100", 21), ("-40", 21)], "72.60"),
        # half up on the sum
        ([("0.50", 21), ("0.50", 21)], "1.21"),
        ([], "0"),
    ],
)
def test_summary_with_tax_applies_vat_to_the_sums_per_rate(rows, expected) -> None:
    from apps.warehouse.core.services.document_data import _priced_summaries

    items = [{"total_price": Decimal(p), "tax_rate": r, "amount": 1} for p, r in rows]

    assert _priced_summaries(items)["total_amount_with_tax"] == Decimal(expected)


@pytest.mark.parametrize(
    "rows, expected",
    [
        # single 21 % row + total row
        (
            [("100", 21)],
            [(21, "100", "21.00", "121.00"), (None, "100", "21.00", "121.00")],
        ),
        # mixed rates sorted by rate, totals sum the rows
        (
            [("100", 21), ("50", 12)],
            [
                (12, "50", "6.00", "56.00"),
                (21, "100", "21.00", "121.00"),
                (None, "150", "27.00", "177.00"),
            ],
        ),
        # unknown rate -> default rate, merged with the explicit one
        (
            [("100", None), ("100", 21)],
            [(21, "200", "42.00", "242.00"), (None, "200", "42.00", "242.00")],
        ),
        # returned item (negative) is subtracted inside its rate
        (
            [("100", 21), ("-40", 21)],
            [(21, "60", "12.60", "72.60"), (None, "60", "12.60", "72.60")],
        ),
        # VAT on the rate sum, not per row: 3 x 0.10 -> 0.363 -> 0.36
        (
            [("0.10", 21)] * 3,
            [(21, "0.30", "0.06", "0.36"), (None, "0.30", "0.06", "0.36")],
        ),
        ([], []),
    ],
)
def test_tax_summary_rows(rows, expected) -> None:
    from apps.warehouse.core.services.document_data import (
        _priced_summaries,
        tax_summary_rows,
    )

    items = [{"total_price": Decimal(p), "tax_rate": r, "amount": 1} for p, r in rows]

    result = tax_summary_rows(items)

    assert [
        (
            r["tax_rate"],
            r["base"],
            r["tax"],
            r["total"],
        )
        for r in result
    ] == [
        (None if rate is None else Decimal(rate), Decimal(b), Decimal(t), Decimal(tot))
        for rate, b, t, tot in expected
    ]
    if result:
        assert result[-1]["total"] == _priced_summaries(items)["total_amount_with_tax"]


def test_summary_with_tax_of_no_items_is_zero() -> None:
    from apps.warehouse.core.services.document_data import _priced_summaries

    assert _priced_summaries([])["total_amount_with_tax"] == Decimal("0")


def _tax_layout(target):
    layout = default_layout(target)
    layout.items.columns = [
        LayoutFieldSchema(key="unit_price", label="net"),
        LayoutFieldSchema(key="unit_price_with_tax", label="Cena s DPH"),
    ]
    layout.items.summaries = [
        LayoutFieldSchema(key="total_amount_with_tax", label="Celkem s DPH")
    ]
    service.validate(target, layout)
    return layout


@pytest.mark.parametrize("rate", ["21", "12", "0"])
def test_delivery_note_prints_prices_with_tax_of_the_product_type(db, rate) -> None:
    from apps.warehouse.tests.factories.product import (
        ProductTypeFactory,
        StockProductFactory,
    )

    product = StockProductFactory(type=ProductTypeFactory(tax_rate=Decimal(rate)))
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(
        order=order, stock_product=product, amount=1, unit_price=100, total_price=100
    )
    target = DocumentTarget.DELIVERY_NOTE

    html = str(service.render_record_html(target, order.code, _tax_layout(target)))

    expected = f"{100 + Decimal(rate):.2f}"
    assert html.count(f"{expected} CZK") >= 1
    assert "Celkem s DPH" in html


def test_invoice_prints_prices_with_tax_of_the_current_product_type(db) -> None:
    from apps.warehouse.tests.factories.product import (
        ProductTypeFactory,
        StockProductFactory,
    )

    product = StockProductFactory(type=ProductTypeFactory(tax_rate=Decimal("12")))
    invoice = InvoiceFactory.it(currency="CZK")
    InvoiceItemFactory.it(
        invoice=invoice,
        product_code=product.code,
        unit_price=Decimal("100"),
        total_price=Decimal("100"),
    )
    # a row of a product that no longer exists falls back to the default rate
    InvoiceItemFactory.it(
        invoice=invoice,
        product_code="GONE",
        unit_price=Decimal("100"),
        total_price=Decimal("100"),
    )
    target = DocumentTarget.OUTBOUND_INVOICE

    data = SPECS[target].build(invoice.code)

    assert [i["unit_price_with_tax"] for i in data.items] == [
        Decimal("112.00"),
        Decimal("121.00"),
    ]
    assert [i["total_price_with_tax"] for i in data.items] == [
        Decimal("112.00"),
        Decimal("121.00"),
    ]
    assert data.summaries["total_amount_with_tax"] == Decimal("233.00")
    html = str(service.render_record_html(target, invoice.code, _tax_layout(target)))
    assert "233.00 CZK" in html


def test_goods_receipt_prints_prices_with_tax(db) -> None:
    receipt = InboundWarehouseOrderFactory.it(order=InboundOrderFactory.it())
    target = DocumentTarget.GOODS_RECEIPT

    data = SPECS[target].build(receipt.code)

    for item in data.items:
        assert item["unit_price_with_tax"] is not None
        assert item["total_price_with_tax"] is not None


# --- real PDF layout: nothing may leave the printable area ------------------------

LONG = "W" * 300


def _overflow(html: str) -> list[tuple[str, float]]:
    """(text, right edge) of every text box sticking out of the printable area."""
    from weasyprint import HTML  # type: ignore

    out: list[tuple[str, float]] = []
    for page in HTML(string=html).render().pages:
        box = page._page_box  # noqa: SLF001
        limit = box.content_box_x() + box.width + 1

        def walk(b) -> None:
            if hasattr(b, "text") and b.position_x + b.width > limit:
                out.append((b.text[:20], b.position_x + b.width))
            for child in getattr(b, "children", None) or []:
                walk(child)

        walk(box)
    return out


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_long_unbroken_text_stays_inside_the_pdf_page(target) -> None:
    customer = CustomerFactory(name=LONG, street=LONG, city=LONG, identification=LONG)
    invoice = InvoiceFactory.it(customer=customer, currency="CZK", note=LONG)
    order = OutboundOrderFactory.it(
        customer=customer, currency="CZK", invoice=invoice, note=LONG
    )
    OutboundOrderItemFactory(order=order, total_price=100, unit_price=100)
    InvoiceItemFactory.it(invoice=invoice)
    calculation = OutboundCalculationFactory.it(customer=customer, currency="CZK")
    OutboundCalculationItemFactory(calculation=calculation)
    issued_note = CreditNoteCustomerFactory.it(order=order)
    CreditNoteCustomerItemFactory.it(credit_note=issued_note)
    received_note = CreditNoteSupplierFactory.it(order=InboundOrderFactory.it())
    CreditNoteSupplierItemFactory.it(credit_note=received_note)
    codes = {
        DocumentTarget.GOODS_RECEIPT: InboundWarehouseOrderFactory.it(
            order=InboundOrderFactory.it()
        ).code,
        DocumentTarget.ISSUE_NOTE: WarehouseOrderOutFactory.it(order=order).code,
        DocumentTarget.OUTBOUND_ORDER: order.code,
        DocumentTarget.DELIVERY_NOTE: order.code,
        DocumentTarget.OUTBOUND_INVOICE: invoice.code,
        DocumentTarget.OFFER: calculation.code,
        DocumentTarget.CREDIT_NOTE_ISSUED: issued_note.code,
        DocumentTarget.CREDIT_NOTE_RECEIVED: received_note.code,
    }
    report = ManufacturingOrderFactory.it(outbound_order=order)
    ManufacturingOrderItemInspectionFactory.it(
        item=ManufacturingOrderItemFactory.it(
            order=report, part_number=LONG, material=LONG
        ),
        columns=[LONG, LONG],
        rows=[[LONG, LONG]],
    )
    codes[DocumentTarget.DIMENSIONAL_REPORT_CS] = report.code
    codes[DocumentTarget.DIMENSIONAL_REPORT_EN] = report.code
    codes[DocumentTarget.CONFORMITY_DECLARATION_CS] = order.code
    codes[DocumentTarget.CONFORMITY_DECLARATION_EN] = order.code
    layout, _ = service.get_layout(target)
    layout.footer.enabled = True
    layout.footer.text = LONG

    html = service.render_record_html(target, codes[target], layout)

    assert LONG in html
    assert _overflow(html) == []


# --- code in title -------------------------------------------------------------------


@pytest.mark.parametrize("target", list(DocumentTarget))
@pytest.mark.parametrize("flag", [False, True])
def test_code_in_title_is_optional_for_every_target(records, target, flag) -> None:
    layout = default_layout(target)
    layout.header.title = "Titulek"
    layout.header.show_code_in_title = flag

    html = service.render_record_html(target, records[target], layout)

    assert (f'<h1 class="title">Titulek {records[target]}</h1>' in html) is flag
    assert ('<h1 class="title">Titulek</h1>' in html) is (not flag)


def test_code_in_title_also_follows_the_multi_order_title(records) -> None:
    from apps.warehouse.core.services.document_templates import _title

    header = HeaderBlockSchema(
        title="Faktura", title_multi="Souhrn", show_code_in_title=True
    )
    one = mock.Mock(code="FV1", items=[{"order_code": "A"}])
    many = mock.Mock(code="FV1", items=[{"order_code": "A"}, {"order_code": "B"}])
    no_title = HeaderBlockSchema(show_code_in_title=True)

    assert _title(header, one) == "Faktura FV1"
    assert _title(header, many) == "Souhrn FV1"
    assert _title(no_title, one) == "FV1"  # no stray leading space


# --- row styling: underline + spacing ------------------------------------------------


@pytest.mark.parametrize("target", TABLE_TARGETS)
@pytest.mark.parametrize("underline", [False, True])
@pytest.mark.parametrize("margin", [0, 24])
def test_row_underline_and_spacing_in_every_block(
    records, target, underline, margin
) -> None:
    layout = default_layout(target)
    style = {"underline": underline, "margin_bottom": margin}
    layout.header.left[0] = layout.header.left[0].model_copy(update=style)
    layout.customer.fields[0] = layout.customer.fields[0].model_copy(update=style)
    layout.items.summaries[0] = layout.items.summaries[0].model_copy(update=style)

    body = service.render_record_html(target, records[target], layout).split(
        "</style>"
    )[1]

    assert body.count("underlined") == (3 if underline else 0)
    assert body.count("margin-bottom: 24px") == (3 if margin else 0)
    assert "margin-bottom: 0px" not in body


@pytest.mark.parametrize("target", TABLE_TARGETS)
def test_row_underline_and_party_separator_share_one_colour(records, target) -> None:
    layout = default_layout(target)

    css = service.render_record_html(target, records[target], layout).split("</style>")[
        0
    ]

    assert css.count("--separator-colour: #d7dee7") == 1
    assert "border-bottom: 1px solid var(--separator-colour) !important" in css
    assert "border-left: 1px solid var(--separator-colour)" in css
    assert "#64748b !important" not in css  # old dark underline is gone


def test_empty_row_is_not_printed_even_when_underlined(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.customer.fields = [
        LayoutFieldSchema(key="tax_identification", underline=True)  # empty value
    ]

    body = service.render_record_html(target, records[target], layout).split(
        "</style>"
    )[1]

    assert "underlined" not in body


# --- party headings ---------------------------------------------------------------------


@pytest.mark.parametrize("target", TABLE_TARGETS)
def test_party_headings_are_printed_as_regular_rows(records, target) -> None:
    layout = default_layout(target)
    layout.supplier.fields[0] = layout.supplier.fields[0].model_copy(
        update={"text": "Prodávající"}
    )

    body = service.render_record_html(target, records[target], layout).split(
        "</style>"
    )[1]

    assert "Prodávající" in body
    assert "<h2" not in body


# --- header on pages 2+ ----------------------------------------------------------------


def _with_page_header(target, *keys, **layout_changes) -> DocumentLayoutSchema:
    layout = default_layout(target)
    layout.header.page_header = [
        LayoutFieldSchema(key=k, show_label=False) for k in keys
    ]
    for path, value in layout_changes.items():
        block, attr = path.split("__")
        setattr(getattr(layout, block), attr, value)
    return layout


@pytest.mark.parametrize("target", list(DocumentTarget))
@pytest.mark.parametrize("with_header", [False, True])
def test_page_header_is_emitted_only_when_set(records, target, with_header) -> None:
    layout = _with_page_header(target, *(["code"] if with_header else []))

    html = service.render_record_html(target, records[target], layout)

    assert ('class="page-header"' in html) is with_header
    assert ("running(page-header)" in html) is with_header
    assert ("element(page-header)" in html) is with_header
    assert "page-header" not in service.render_record_html(
        target, records[target], default_layout(target)
    )


def test_page_header_does_not_collide_with_a_top_left_page_number(records) -> None:
    target = DocumentTarget.OFFER
    layout = _with_page_header(target, "code")
    layout.pagination = PaginationSchema(enabled=True, position="top-left")

    html = service.render_record_html(target, records[target], layout)

    assert "@top-center { content: element(page-header)" in html
    assert "@top-left { content: counter(page)" in html


def test_page_header_is_hidden_on_the_first_page_and_pdf_renders(records) -> None:
    from weasyprint import HTML

    target = DocumentTarget.OFFER
    layout = _with_page_header(target, "code")
    layout.footer.enabled = True
    layout.footer.text = "x\n" * 150  # forces a second page

    html = service.render_record_html(target, records[target], layout)

    assert len(HTML(string=html).render().pages) >= 2
    assert "@page :first { @top-left { content: none; } }" in html
    assert "@page { @top-left { content: element(page-header)" in html
    assert service.render_record_pdf(target, records[target], layout).startswith(
        b"%PDF"
    )


def test_page_header_rejects_unknown_attribute_and_too_many_rows() -> None:
    layout = _with_page_header(DocumentTarget.OFFER, "nope")
    with pytest.raises(InvalidDocumentLayoutError):
        service.validate(DocumentTarget.OFFER, layout)
    with pytest.raises(ValueError):
        HeaderBlockSchema(page_header=fields(*["code"] * 6))


# --- origin country is printed only for customers that require it ------------------


def _origin_layout(target: DocumentTarget, *columns: LayoutFieldSchema):
    layout = default_layout(target)
    layout.items.columns = list(columns)
    return layout


def _origin_records(requires: bool | None) -> dict[DocumentTarget, str]:
    """Outbound-side records of one customer (None = documents without customer)."""
    customer = CustomerFactory(requires_origin_country=bool(requires))
    invoice = InvoiceFactory.it(
        customer=customer if requires is not None else None, currency="CZK"
    )
    order = OutboundOrderFactory.it(customer=customer, currency="CZK", invoice=invoice)
    OutboundOrderItemFactory(order=order, total_price=100, unit_price=100)
    InvoiceItemFactory.it(invoice=invoice)
    calculation = OutboundCalculationFactory.it(customer=customer, currency="CZK")
    OutboundCalculationItemFactory(calculation=calculation)
    note = CreditNoteCustomerFactory.it(order=order)
    CreditNoteCustomerItemFactory.it(credit_note=note)
    return {
        DocumentTarget.OUTBOUND_INVOICE: invoice.code,
        DocumentTarget.OUTBOUND_ORDER: order.code,
        DocumentTarget.DELIVERY_NOTE: order.code,
        DocumentTarget.OFFER: calculation.code,
        DocumentTarget.CREDIT_NOTE_ISSUED: note.code,
        DocumentTarget.ISSUE_NOTE: WarehouseOrderOutFactory.it(order=order).code,
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target",
    [
        DocumentTarget.OUTBOUND_INVOICE,
        DocumentTarget.OUTBOUND_ORDER,
        DocumentTarget.DELIVERY_NOTE,
        DocumentTarget.OFFER,
        DocumentTarget.CREDIT_NOTE_ISSUED,
        DocumentTarget.ISSUE_NOTE,
    ],
)
@pytest.mark.parametrize("requires, printed", [(True, True), (False, False)])
def test_origin_country_column_follows_the_customer_flag(
    target, requires, printed
) -> None:
    code = _origin_records(requires)[target]
    layout = _origin_layout(
        target,
        LayoutFieldSchema(key="product_name", label="PRODCOL"),
        LayoutFieldSchema(key="origin_country", label="ORIGINCOL"),
    )

    html = service.render_record_html(target, code, layout)

    assert "PRODCOL" in html
    assert ("ORIGINCOL" in html) is printed


def test_goods_receipt_always_prints_the_origin_country(db) -> None:
    target = DocumentTarget.GOODS_RECEIPT
    code = InboundWarehouseOrderFactory.it(order=InboundOrderFactory.it()).code
    layout = _origin_layout(
        target,
        LayoutFieldSchema(key="origin_country", label="ORIGINCOL"),
        LayoutFieldSchema(key="amount", label="AMOUNTCOL"),
    )

    assert "ORIGINCOL" in service.render_record_html(target, code, layout)


def test_hidden_origin_column_removes_header_and_cells_together(db) -> None:
    target = DocumentTarget.OUTBOUND_ORDER
    code = _origin_records(False)[target]
    layout = _origin_layout(
        target,
        LayoutFieldSchema(key="origin_country", label="ORIGINCOL"),
        LayoutFieldSchema(key="total_price", label="PRICECOL"),
    )

    html = service.render_record_html(target, code, layout)

    assert "ORIGINCOL" not in html
    assert len(re.findall(r"<th[ >]", html)) == 1
    assert "100.00 CZK" in html


def test_origin_column_stays_when_it_is_the_only_one(db) -> None:
    target = DocumentTarget.OUTBOUND_ORDER
    code = _origin_records(False)[target]
    layout = _origin_layout(
        target, LayoutFieldSchema(key="origin_country", label="ORIGINCOL")
    )

    assert "ORIGINCOL" in service.render_record_html(target, code, layout)


def test_composite_column_loses_only_the_origin_part(db) -> None:
    target = DocumentTarget.OUTBOUND_ORDER
    code = _origin_records(False)[target]
    composite = LayoutFieldSchema(
        label="COMPCOL", parts=parts("product_name", "origin_country")
    )
    only_origin = LayoutFieldSchema(
        label="ONLYORIGIN", parts=parts("origin_country", "origin_country")
    )
    layout = _origin_layout(
        target, composite, only_origin, LayoutFieldSchema(key="amount", label="AMT")
    )
    stored = layout.model_copy(deep=True)

    html = service.render_record_html(target, code, layout)

    assert "COMPCOL" in html and "AMT" in html
    assert "ONLYORIGIN" not in html
    assert len(re.findall(r"<th[ >]", html)) == 2
    assert layout == stored  # the layout itself is never changed


def test_invoice_without_a_customer_prints_the_origin_country(db) -> None:
    target = DocumentTarget.OUTBOUND_INVOICE
    code = _origin_records(None)[target]
    layout = _origin_layout(
        target,
        LayoutFieldSchema(key="product_name", label="PRODCOL"),
        LayoutFieldSchema(key="origin_country", label="ORIGINCOL"),
    )

    assert "ORIGINCOL" in service.render_record_html(target, code, layout)


CREDIT_NOTE_TARGETS = [
    (
        DocumentTarget.CREDIT_NOTE_ISSUED,
        CreditNoteCustomerFactory,
        CreditNoteCustomerItemFactory,
        OutboundOrderFactory,
    ),
    (
        DocumentTarget.CREDIT_NOTE_RECEIVED,
        CreditNoteSupplierFactory,
        CreditNoteSupplierItemFactory,
        InboundOrderFactory,
    ),
]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, note_factory, item_factory, order_factory", CREDIT_NOTE_TARGETS
)
@pytest.mark.parametrize("with_invoice", [True, False])
@pytest.mark.parametrize("external_code", ["CUST-1", None])
def test_credit_note_header_has_invoice_and_external_code(
    target, note_factory, item_factory, order_factory, with_invoice, external_code
) -> None:
    invoice = InvoiceFactory.it() if with_invoice else None
    order = order_factory.it(invoice=invoice, external_code=external_code)
    note = note_factory.it(order=order)
    item_factory.it(credit_note=note)

    data = SPECS[target].build(note.code)

    assert data.header["invoice_code"] == (invoice.code if invoice else None)
    assert data.header["external_code"] == external_code


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, note_factory, item_factory, order_factory", CREDIT_NOTE_TARGETS
)
def test_credit_note_prints_negative_amounts_and_totals_and_positive_unit_prices(
    target, note_factory, item_factory, order_factory
) -> None:
    note = note_factory.it(order=order_factory.it())
    item_factory.it(
        credit_note=note, amount=Decimal("2"), unit_price=Decimal("100"), tax_rate=21
    )
    item_factory.it(
        credit_note=note, amount=Decimal("3"), unit_price=Decimal("50"), tax_rate=12
    )

    data = SPECS[target].build(note.code)

    assert [i["amount"] for i in data.items] == [-2, -3]
    assert [i["total_price"] for i in data.items] == [Decimal("-200"), Decimal("-150")]
    assert [i["total_price_with_tax"] for i in data.items] == [
        Decimal("-242.00"),
        Decimal("-168.00"),
    ]
    # unit prices and rates stay positive
    assert [i["unit_price"] for i in data.items] == [Decimal("100"), Decimal("50")]
    assert [i["tax_rate"] for i in data.items] == [Decimal("21"), Decimal("12")]
    assert data.summaries["total_quantity"] == Decimal("-5")
    assert data.summaries["total_amount"] == Decimal("-350")
    assert data.summaries["total_amount_with_tax"] == Decimal("-410.00")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, note_factory, item_factory, order_factory", CREDIT_NOTE_TARGETS
)
@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        # (amount, unit_price, tax_rate) per row -> (rate, base, tax, total) per rate
        ([("2", "100", 21)], [(21, "-200", "-42.00", "-242.00")]),
        (
            [("2", "100", 21), ("3", "50", 12), ("1", "10", 21)],
            [(12, "-150", "-18.00", "-168.00"), (21, "-210", "-44.10", "-254.10")],
        ),
        # half-cent: 0.5 * 1.21 = 0.605 -> rounds away from zero, symmetric to positive
        ([("1", "0.50", 21)], [(21, "-0.50", "-0.11", "-0.61")]),
        ([("0", "100", 21)], [(21, "0", "0.00", "0.00")]),
    ],
)
def test_credit_note_tax_summary_is_negative_per_rate(
    target, note_factory, item_factory, order_factory, rows, expected
) -> None:
    note = note_factory.it(order=order_factory.it())
    for amount, unit_price, rate in rows:
        item_factory.it(
            credit_note=note,
            amount=Decimal(amount),
            unit_price=Decimal(unit_price),
            tax_rate=rate,
        )

    data = SPECS[target].build(note.code)

    assert SPECS[target].has_tax_summary
    *per_rate, total = data.tax_summary
    assert [(r["tax_rate"], r["base"], r["tax"], r["total"]) for r in per_rate] == [
        (Decimal(r), Decimal(b), Decimal(t), Decimal(g)) for r, b, t, g in expected
    ]
    assert total["tax_rate"] is None
    for key in ("base", "tax", "total"):
        assert total[key] == sum((r[key] for r in per_rate), Decimal("0"))
    assert total["total"] == data.summaries["total_amount_with_tax"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, note_factory, item_factory, order_factory", CREDIT_NOTE_TARGETS
)
def test_credit_note_zero_amounts_do_not_print_negative_zero(
    target, note_factory, item_factory, order_factory
) -> None:
    note = note_factory.it(order=order_factory.it())
    item_factory.it(
        credit_note=note, amount=Decimal("0"), unit_price=Decimal("100"), tax_rate=21
    )

    data = SPECS[target].build(note.code)

    row = data.items[0]
    for value in (
        row["amount"],
        row["total_price"],
        row["total_price_with_tax"],
        data.summaries["total_quantity"],
        data.summaries["total_amount"],
        data.summaries["total_amount_with_tax"],
        *(v for r in data.tax_summary for v in (r["base"], r["tax"], r["total"])),
    ):
        assert not str(value).startswith("-")


@pytest.mark.parametrize("direction", ["row", "column"])
@pytest.mark.parametrize(
    ("show_label", "label", "printed"),
    [
        (True, "PARTLBL", True),
        (True, "", False),  # empty label -> nothing
        (False, "PARTLBL", False),  # hidden -> as before
    ],
)
def test_composite_part_labels_are_printed(
    records, direction, show_label, label, printed
) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.supplier.enabled = False
    layout.customer.fields = [
        LayoutFieldSchema(
            direction=direction,
            show_label=False,
            parts=[
                LayoutPartSchema(key="name", label=label, show_label=show_label),
                LayoutPartSchema(key="address", show_label=False),
            ],
        )
    ]

    html = service.render_record_html(target, records[target], layout)

    assert ("PARTLBL" in html) is printed
    assert "ACME" in html and "Hlavní 1, 11000 Praha" in html
    if printed:
        assert html.index("PARTLBL") < html.index("ACME")


def test_composite_part_labels_are_per_part_and_static_text_can_have_one(
    records,
) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.supplier.enabled = False
    layout.customer.fields = [
        LayoutFieldSchema(
            parts=[
                LayoutPartSchema(key="name", label="FIRSTLBL"),
                LayoutPartSchema(key="address", label="SECONDLBL", show_label=False),
                LayoutPartSchema(text="static", label="TEXTLBL"),
            ],
        )
    ]

    html = service.render_record_html(target, records[target], layout)

    assert "FIRSTLBL" in html and "TEXTLBL" in html
    assert "SECONDLBL" not in html
    assert html.index("TEXTLBL") < html.index("static")


def test_single_item_caption_is_not_printed_twice(records) -> None:
    target = DocumentTarget.DELIVERY_NOTE
    layout = default_layout(target)
    layout.supplier.enabled = False
    layout.customer.fields = [LayoutFieldSchema(key="name", label="ONLYONCE")]

    html = service.render_record_html(target, records[target], layout)

    assert html.count("ONLYONCE") == 1


def test_composite_part_with_barcode_keeps_its_label(records) -> None:
    target = DocumentTarget.OFFER
    layout = default_layout(target)
    layout.header.middle = [
        LayoutFieldSchema(
            parts=[LayoutPartSchema(key="code", label="CODELBL", barcode=True)]
        )
    ]

    html = service.render_record_html(target, records[target], layout)

    assert "CODELBL" in html and 'class="barcode"' in html


# --- dimensional report ----------------------------------------------------------

REPORT_TARGETS = [
    DocumentTarget.DIMENSIONAL_REPORT_CS,
    DocumentTarget.DIMENSIONAL_REPORT_EN,
]


def _report_layout(target=DocumentTarget.DIMENSIONAL_REPORT_CS, **blocks):
    """The default layout with whole blocks replaced (schemas or plain dicts)."""
    raw = default_layout(target).model_dump(mode="json")
    for name, block in blocks.items():
        raw[name] = (
            block.model_dump(mode="json") if hasattr(block, "model_dump") else block
        )
    return DocumentLayoutSchema.model_validate(raw)


def _mo_item(order, *, inspection=None, **kwargs):
    item = ManufacturingOrderItemFactory.it(order=order, **kwargs)
    if inspection is not None:
        columns, rows = inspection
        ManufacturingOrderItemInspectionFactory.it(
            item=item, columns=columns, rows=rows
        )
    return item


def _render(target, code, layout=None) -> str:
    return service.render_record_html(target, code, layout)


@pytest.mark.django_db
@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_without_customer_order_prints_no_customer(target) -> None:
    order = ManufacturingOrderFactory.it(outbound_order=None)

    html = _render(target, order.code)

    assert 'class="party"' not in html


@pytest.mark.django_db
def test_report_customer_is_the_customer_of_the_linked_order() -> None:
    customer = CustomerFactory(name="Linked Customer", identification="998877")
    order = ManufacturingOrderFactory.it(
        outbound_order=OutboundOrderFactory.it(customer=customer)
    )

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert html.count('class="party"') == 1
    assert "Linked Customer" in html and "998877" in html
    assert "IČO:" in html


@pytest.mark.django_db
def test_report_english_captions_and_country_names() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, required_origin_country="DE")
    layout = _report_layout(DocumentTarget.DIMENSIONAL_REPORT_EN)
    layout.report.left = [LayoutFieldSchema(key="origin_country_name", label="Origin")]

    html_en = _render(DocumentTarget.DIMENSIONAL_REPORT_EN, order.code, layout)
    html_cs = _render(
        DocumentTarget.DIMENSIONAL_REPORT_CS,
        order.code,
        _report_layout(report=layout.report),
    )

    assert "Germany" in html_en and "Německo" not in html_en
    assert "Německo" in html_cs and "Germany" not in html_cs
    assert "Dimensional report" in html_en and "Rozměrový protokol" in html_cs


@pytest.mark.parametrize(
    "target, caption",
    [(REPORT_TARGETS[0], "Číslo dílu"), (REPORT_TARGETS[1], "Part number")],
)
def test_report_default_captions_follow_the_language(target, caption) -> None:
    layout = default_layout(target)

    assert caption in [f.label for f in layout.report.right]


@pytest.mark.django_db
def test_report_prints_a_section_per_item_in_order() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, index=2, part_number="SECOND")
    _mo_item(order, index=1, part_number="FIRST")

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert html.count('class="report-item"') == 2
    assert html.index("FIRST") < html.index("SECOND")


@pytest.mark.django_db
def test_report_item_without_inspection_has_attributes_but_no_table() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, part_number="NO-TABLE")

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert "NO-TABLE" in html
    assert 'class="inspection"' not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "external_code, expected",
    [("EXT-42", "EXT-42"), (None, None), ("", None)],
)
def test_report_item_prints_external_code_of_the_customer_order(
    external_code, expected
) -> None:
    order = ManufacturingOrderFactory.it(
        outbound_order=OutboundOrderFactory.it(external_code=external_code)
    )
    _mo_item(order)
    layout = _report_layout(
        report={"left": [{"key": "order_external_code", "label": "EXTCAP:"}]}
    )

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)

    assert ("EXTCAP:" in html and "EXT-42" in html) == (expected is not None)


@pytest.mark.django_db
def test_report_external_code_is_empty_without_customer_order() -> None:
    order = ManufacturingOrderFactory.it(outbound_order=None)
    _mo_item(order)
    layout = _report_layout(report={"left": [{"key": "order_external_code"}]})

    assert _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)


@pytest.mark.django_db
def test_report_title_is_centered_once_and_table_and_signee_are_left_aligned() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, inspection=(["A"], [["text"]]))
    _mo_item(order)

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert html.count('<div class="report-title"><h1 class="title">') == 1
    assert ".report-title { text-align: center; }" in html
    assert ".inspection td { text-align: left" in html
    assert ".signature { align-self: flex-end; text-align: left" in html


@pytest.mark.django_db
def test_single_party_is_left_aligned_in_the_preview() -> None:
    order = ManufacturingOrderFactory.it(outbound_order=OutboundOrderFactory.it())

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert 'class="parties single"' in html


@pytest.mark.django_db
def test_report_inspection_table_is_printed_as_entered() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(
        order,
        inspection=(["Ø <b>d</b>", "L"], [["1.00", "2.00"], ["3.00", None]]),
    )

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert "<th>Ø &lt;b&gt;d&lt;/b&gt;</th><th>L</th>" in html
    assert "<tr><td>1</td><td>1.00</td><td>2.00</td></tr>" in html
    assert "<tr><td>2</td><td>3.00</td><td></td></tr>" in html


@pytest.mark.django_db
def test_report_inspection_prints_text_cells_escaped() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, inspection=(["A", "B"], [["OK", "<i>NOK</i> ±0,1"]]))

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_EN, order.code)

    assert "<tr><td>1</td><td>OK</td><td>&lt;i&gt;NOK&lt;/i&gt; ±0,1</td></tr>" in html


@pytest.mark.django_db
def test_report_inspection_with_columns_but_no_rows_prints_the_header_only() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, inspection=(["A", "B"], []))

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert "<th>A</th><th>B</th>" in html
    assert "<tbody></tbody>" in html


@pytest.mark.django_db
def test_report_without_items_still_prints_title_and_signature() -> None:
    order = ManufacturingOrderFactory.it()
    layout = _report_layout(signature={"enabled": True, "signee": "Alone"})

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)

    assert "Rozměrový protokol" in html and "Alone" in html
    assert 'class="report-item"' not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "enabled, image, signee, printed_image, printed_signee",
    [
        (True, PIXEL, "Ing. Novák", True, True),
        (True, PIXEL, "", True, False),
        (True, None, "Ing. Novák", False, True),
        (True, None, "  ", False, False),
        (False, PIXEL, "Ing. Novák", False, False),
    ],
)
def test_report_signature_section(
    enabled, image, signee, printed_image, printed_signee
) -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order)
    layout = _report_layout(
        page=PageSchema(signature=image),
        signature={"enabled": enabled, "signee": signee},
    )

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)

    assert ('class="signature-img"' in html) is printed_image
    assert ("Ing. Novák" in html) is printed_signee
    assert ('<div class="signature">' in html) is (printed_image or printed_signee)


@pytest.mark.django_db
def test_report_signature_follows_the_last_item() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, part_number="LAST-ITEM")
    layout = _report_layout(signature={"enabled": True, "signee": "Signee X"})

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)

    assert html.index("LAST-ITEM") < html.index("Signee X")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "block, place, expected",
    [
        (
            {"enabled": True, "place": "Brno", "align": "right"},
            "Brno",
            "Brno, 07. 03. 2026",
        ),
        ({"enabled": True, "place": "", "align": "middle"}, "", ">07. 03. 2026<"),
        ({"enabled": True, "place": "  ", "align": "left"}, "", ">07. 03. 2026<"),
    ],
)
def test_report_when_where_line(block, place, expected) -> None:
    order = ManufacturingOrderFactory.it()
    layout = _report_layout(when_where=block)

    with freeze_time(datetime(2026, 3, 7, 12, tzinfo=timezone.utc)):
        html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)

    assert expected in html
    assert f'class="when-where {block["align"]}"' in html


@pytest.mark.django_db
def test_report_when_where_can_be_disabled() -> None:
    order = ManufacturingOrderFactory.it()
    layout = _report_layout(when_where={"enabled": False, "place": "Brno"})

    assert "when-where" not in _render(
        DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout
    ).replace(".when-where", "")


@pytest.mark.django_db
def test_report_attributes_are_placed_left_middle_right() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, part_number="PN-L", material="MAT-M", surface="SURF-R")
    layout = _report_layout()
    layout.report.left = fields("part_number")
    layout.report.middle = fields("material")
    layout.report.right = fields("surface")

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code, layout)

    item = html[html.index('class="report-item"') :]
    assert item.index("PN-L") < item.index("MAT-M") < item.index("SURF-R")
    assert 'class="header-sections has-middle"' in item


@pytest.mark.django_db
def test_report_wide_table_is_fixed_layout_with_wrapping() -> None:
    order = ManufacturingOrderFactory.it()
    _mo_item(order, inspection=([f"C{i}" for i in range(30)], [["1.00"] * 30]))

    html = _render(DocumentTarget.DIMENSIONAL_REPORT_CS, order.code)

    assert "table-layout: fixed" in html and html.count("<th>") >= 31


@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_rejects_unknown_report_attribute(target) -> None:
    layout = _report_layout(target)
    layout.report.right = fields("nope")

    with pytest.raises(InvalidDocumentLayoutError, match="report"):
        service.validate(target, layout)


def test_report_attributes_are_not_offered_to_other_documents() -> None:
    layout = default_layout(DocumentTarget.OFFER)
    layout.report.left = fields("part_number")

    # the block is ignored elsewhere, so it does not break the saved layout
    service.validate(DocumentTarget.OFFER, layout)
    assert SPECS[DocumentTarget.OFFER].fields_of("report").keys() == {"printed_at"}


def test_old_saved_layout_without_report_blocks_still_loads() -> None:
    raw = default_layout(DocumentTarget.OFFER).model_dump(mode="json")
    for key in ("when_where", "report", "signature"):
        raw.pop(key)
    raw["page"].pop("signature")

    layout = DocumentLayoutSchema.model_validate(raw)

    assert layout.when_where.enabled is False
    assert layout.signature.enabled is False
    assert layout.page.signature is None


@pytest.mark.django_db
@pytest.mark.parametrize("target", REPORT_TARGETS)
def test_report_pdf_is_rendered(target) -> None:
    order = ManufacturingOrderFactory.it(with_outbound_order=True)
    _mo_item(order, inspection=(["A"], [["1.00"]] * 80))
    layout = _report_layout(target, page=PageSchema(signature=PIXEL))

    assert service.render_record_pdf(target, order.code, layout).startswith(b"%PDF")


# --- declaration of conformity ----------------------------------------------------

CONFORMITY = DocumentTarget.CONFORMITY_DECLARATION_CS


def _conformity_layout(target=CONFORMITY, top=None, bottom=None, **blocks):
    layout = _report_layout(target, **blocks)
    if top is not None:
        layout.text_top.text = top
    if bottom is not None:
        layout.text_bottom.text = bottom
    return layout


def _issue_note(order, completed=None, **kwargs):
    """Issue note of the customer order; `completed` = closure datetime."""
    return WarehouseOrderOutFactory.it(
        order=order,
        state=OutboundWarehouseOrderState.COMPLETED
        if completed
        else OutboundWarehouseOrderState.PENDING,
        completed_date=completed,
        **kwargs,
    )


def _day(month, day):
    return datetime(2026, month, day, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "target, title, fragment",
    [
        (CONFORMITY, "Prohlášení o shodě", "Výrobky byly vydány"),
        (
            DocumentTarget.CONFORMITY_DECLARATION_EN,
            "Declaration of conformity",
            "The products were issued",
        ),
    ],
)
def test_conformity_default_texts_follow_the_language(target, title, fragment) -> None:
    layout = default_layout(target)

    assert layout.header.title == title
    assert layout.text_top.enabled and fragment in layout.text_top.text
    assert layout.text_bottom.enabled and layout.text_bottom.text
    assert layout.report.left == [] and layout.items.enabled is False


@pytest.mark.django_db
def test_conformity_prints_sections_in_order() -> None:
    order = OutboundOrderFactory.it(customer=CustomerFactory(name="Declared Customer"))
    layout = _conformity_layout(top="TOPTEXT", bottom="BOTTOMTEXT")
    layout.page.signature = PIXEL
    layout.signature.signee = "Jan Signee"
    layout.when_where.place = "WHEREPLACE"
    layout.footer.enabled = True
    layout.footer.text = "FOOTERTEXT"

    html = _render(CONFORMITY, order.code, layout)

    positions = [
        html.index(marker)
        for marker in (
            order.code,
            "Declared Customer",
            "WHEREPLACE",
            "TOPTEXT",
            'class="signature-img"',
            "BOTTOMTEXT",
            "FOOTERTEXT",
        )
    ]
    assert positions == sorted(positions)
    assert 'class="report-item"' not in html and 'class="inspection"' not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target", [CONFORMITY, DocumentTarget.CONFORMITY_DECLARATION_EN]
)
def test_conformity_of_a_manufacturing_order_code_is_not_found(target) -> None:
    order = ManufacturingOrderFactory.it()

    with pytest.raises(NotFoundException):
        _render(target, order.code)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, expected",
    [
        (
            CONFORMITY,
            "DL č. WOUT-A ze dne 04. 03. 2026, DL č. WOUT-B ze dne 06. 05. 2026",
        ),
        (
            DocumentTarget.CONFORMITY_DECLARATION_EN,
            "DN no. WOUT-A dated 04. 03. 2026, DN no. WOUT-B dated 06. 05. 2026",
        ),
    ],
)
def test_conformity_lists_completed_issue_notes_by_closure_date(
    target, expected
) -> None:
    order = OutboundOrderFactory.it()
    # created in the reverse order: the closure date decides
    _issue_note(order, code="WOUT-B", completed=_day(5, 6))
    _issue_note(order, code="WOUT-A", completed=_day(3, 4))
    layout = _conformity_layout(target, top="Notes: {{ issue_notes }}.")

    html = _render(target, order.code, layout)

    assert f"Notes: {expected}." in html


@pytest.mark.django_db
def test_conformity_same_closure_date_is_ordered_by_code() -> None:
    order = OutboundOrderFactory.it()
    _issue_note(order, code="WOUT-2", completed=_day(3, 4))
    _issue_note(order, code="WOUT-1", completed=_day(3, 4))

    html = _render(CONFORMITY, order.code, _conformity_layout(top="[{{issue_notes}}]"))

    assert html.index("WOUT-1") < html.index("WOUT-2")


@pytest.mark.django_db
@pytest.mark.parametrize("state", list(OutboundWarehouseOrderState))
def test_conformity_lists_only_completed_issue_notes(state) -> None:
    order = OutboundOrderFactory.it()
    WarehouseOrderOutFactory.it(
        order=order, code="WOUT-X", state=state, completed_date=_day(2, 1)
    )

    html = _render(CONFORMITY, order.code, _conformity_layout(top="[{{issue_notes}}]"))

    expected = "[DL č. WOUT-X ze dne 01. 02. 2026]"
    assert (expected in html) == (state == OutboundWarehouseOrderState.COMPLETED)
    assert expected in html or "[]" in html


@pytest.mark.django_db
def test_conformity_skips_issue_notes_of_other_orders_and_missing_dates() -> None:
    order = OutboundOrderFactory.it()
    _issue_note(OutboundOrderFactory.it(), code="WOUT-OTHER", completed=_day(1, 1))
    WarehouseOrderOutFactory.it(
        order=order,
        code="WOUT-NODATE",
        state=OutboundWarehouseOrderState.COMPLETED,
        completed_date=None,
    )

    html = _render(CONFORMITY, order.code, _conformity_layout(top="[{{issue_notes}}]"))

    assert "WOUT-OTHER" not in html
    assert "[DL č. WOUT-NODATE]" in html  # closed without a date: code only


@pytest.mark.django_db
@pytest.mark.parametrize(
    "text, expected, unexpected",
    [
        ("{{unknown}} stays {{issue_notes}}", "{{unknown}} stays DL č. WOUT-X", None),
        ("**{{issue_notes}}** bold", "<strong>DL č. WOUT-X", None),
        ("<script>x</script>", "&lt;script&gt;x&lt;/script&gt;", "<script>x"),
        ("{{ issue_notes }}|{{issue_notes}}", "01. 02. 2026|DL č. WOUT-X", None),
        # the removed placeholders are no longer known
        (
            "{{issue_note_code}}{{issued_date}}",
            "{{issue_note_code}}{{issued_date}}",
            None,
        ),
    ],
)
def test_conformity_text_is_escaped_and_formatted(text, expected, unexpected) -> None:
    order = OutboundOrderFactory.it()
    _issue_note(order, code="WOUT-X", completed=_day(2, 1))

    html = _render(CONFORMITY, order.code, _conformity_layout(top=text))

    assert expected in html
    if unexpected:
        assert unexpected not in html


@pytest.mark.django_db
def test_conformity_injected_values_are_escaped() -> None:
    order = OutboundOrderFactory.it()
    _issue_note(order, code="<b>X</b>", completed=_day(2, 1))

    html = _render(CONFORMITY, order.code, _conformity_layout(top="{{issue_notes}}"))

    assert "&lt;b&gt;X&lt;/b&gt;" in html and "<b>X</b>" not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "block, text, enabled",
    [("text_top", "HIDDEN", False), ("text_bottom", "   ", True)],
)
def test_conformity_disabled_or_blank_block_is_not_printed(
    block, text, enabled
) -> None:
    order = OutboundOrderFactory.it()
    layout = _conformity_layout(top="", bottom="")
    layout.text_top.enabled = layout.text_bottom.enabled = False
    getattr(layout, block).text = text
    getattr(layout, block).enabled = enabled

    html = _render(CONFORMITY, order.code, layout)

    assert "HIDDEN" not in html and 'class="text-block"' not in html


def test_conformity_catalog_lists_placeholders_in_the_document_language() -> None:
    cs = service.get_template(CONFORMITY).catalog.text_placeholders
    en = service.get_template(
        DocumentTarget.CONFORMITY_DECLARATION_EN
    ).catalog.text_placeholders
    plain = service.get_template(DocumentTarget.DIMENSIONAL_REPORT_CS).catalog

    assert [p.key for p in cs] == ["issue_notes"]
    assert [p.label for p in en] == ["Issue notes"]
    assert plain.text_placeholders == []


@pytest.mark.django_db
def test_conformity_layout_is_saved_and_validated() -> None:
    layout = _conformity_layout(top="Saved {{issue_notes}}")
    service.save_template(CONFORMITY, layout)

    assert (
        service.get_template(CONFORMITY).layout.text_top.text == "Saved {{issue_notes}}"
    )

    layout.header.left = [LayoutFieldSchema(key="nope")]
    with pytest.raises(InvalidDocumentLayoutError):
        service.save_template(CONFORMITY, layout)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "top, bottom, top_class, bottom_class",
    [
        ("left", "left", "align-left", "align-left"),
        ("middle", "right", "align-middle", "align-right"),
        ("right", "middle", "align-right", "align-middle"),
    ],
)
def test_conformity_text_blocks_follow_their_alignment(
    top, bottom, top_class, bottom_class
) -> None:
    order = OutboundOrderFactory.it()
    layout = _conformity_layout(top="TOPTEXT", bottom="BOTTOMTEXT")
    layout.text_top.align = top
    layout.text_bottom.align = bottom

    html = _render(CONFORMITY, order.code, layout)

    assert f'class="text-block {top_class}">TOPTEXT' in html
    assert f'class="text-block {bottom_class}">BOTTOMTEXT' in html


@pytest.mark.parametrize("size", [6, 11, 14, 72])
@pytest.mark.parametrize("target", list(DocumentTarget))
def test_base_font_size_applies_to_every_target(records, target, size) -> None:
    layout = default_layout(target)
    layout.page.font_size = size

    html = service.render_record_html(target, records[target], layout)

    assert f"font-size: {size}px;\n            line-height: 1.45" in html


# --- delivery note: ship-to block in the footer -------------------------------------


def _ship_to_order(**shipping):
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, total_price=100, unit_price=100)
    for key, value in shipping.items():
        setattr(order.shipping, key, value)
    order.shipping.save()
    return order


def _ship_html(code, target=DocumentTarget.DELIVERY_NOTE, layout=None) -> str:
    if layout is None:
        layout = default_layout(target)
        layout.ship_to.enabled = True
    return service.render_record_html(target, code, layout)


@pytest.mark.django_db
def test_ship_to_address_and_contact_fallback_to_the_address_set() -> None:
    order = _ship_to_order(
        name="Jan Novak",
        street="Dlouha 5",
        postal_code="11000",
        city="Praha",
        state="CZ",
        phone="+420123456789",
        email="jan@example.com",
        has_separate_contact=False,
    )

    html = _ship_html(order.code)

    assert 'class="footer footer-ship"' in html
    for text in (
        "Jan Novak",
        "Dlouha 5",
        "11000 Praha",
        "+420123456789",
        "jan@example.com",
    ):
        assert text in html


@pytest.mark.django_db
def test_ship_to_separate_contact_is_used_for_the_contact_column() -> None:
    order = _ship_to_order(
        name="Warehouse B",
        street="Skladova 1",
        city="Brno",
        phone="111",
        email="addr@example.com",
        has_separate_contact=True,
        contact_name="Eva Contact",
        contact_phone="222",
        contact_email="eva@example.com",
    )

    html = _ship_html(order.code)

    assert "Eva Contact" in html and "eva@example.com" in html and ">222<" in html
    assert "addr@example.com" not in html and ">111<" not in html
    assert "Warehouse B" in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "shipping",
    [
        {"name": "", "street": "", "city": "", "postal_code": "", "state": "CZ"},
        {"name": "  ", "street": " ", "city": "", "postal_code": "", "state": ""},
    ],
)
def test_ship_to_block_is_skipped_when_there_is_nothing_to_print(shipping) -> None:
    order = _ship_to_order(**shipping)

    assert 'class="footer footer-ship"' not in _ship_html(order.code)


@pytest.mark.django_db
def test_ship_to_values_are_escaped() -> None:
    order = _ship_to_order(name="<script>x</script>", street="A & B")

    html = _ship_html(order.code)

    assert "&lt;script&gt;x&lt;/script&gt;" in html and "<script>x" not in html
    assert "A &amp; B" in html


@pytest.mark.django_db
def test_ship_to_for_a_vydejka_code_and_with_custom_footer() -> None:
    order = _ship_to_order(name="Jan Novak", street="Dlouha 5", city="Praha")
    note = WarehouseOrderOutFactory.it(order=order)
    layout = default_layout(DocumentTarget.DELIVERY_NOTE)
    layout.ship_to.enabled = True
    layout.footer.enabled = True
    layout.footer.text = "Custom footer text"

    html = _ship_html(note.code, layout=layout)

    assert "Dlouha 5" in html and "Custom footer text" in html
    assert html.index('class="footer footer-ship"') < html.index("Custom footer text")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, enabled",
    [
        (DocumentTarget.OUTBOUND_ORDER, True),
        (DocumentTarget.DELIVERY_NOTE, False),
        (DocumentTarget.ISSUE_NOTE, False),
        (DocumentTarget.ISSUE_NOTE, True),
    ],
)
def test_ship_to_block_is_off_by_default_and_not_on_the_order(target, enabled) -> None:
    order = _ship_to_order(name="Jan Novak", street="Dlouha 5", city="Praha")
    code = order.code
    if target == DocumentTarget.ISSUE_NOTE:
        code = WarehouseOrderOutFactory.it(order=order).code
    layout = default_layout(target)
    layout.ship_to.enabled = enabled

    html = _ship_html(code, target, layout)

    assert ('class="footer footer-ship"' in html) is (
        enabled and target == DocumentTarget.ISSUE_NOTE
    )


@pytest.mark.django_db
@pytest.mark.parametrize("length", [10, 400])
def test_delivery_note_pdf_with_ship_to_renders(length) -> None:
    order = _ship_to_order(name="N" * length, street="S" * length, city="Praha")

    layout = default_layout(DocumentTarget.DELIVERY_NOTE)
    layout.ship_to.enabled = True

    pdf = service.render_record_pdf(DocumentTarget.DELIVERY_NOTE, order.code, layout)

    assert pdf.startswith(b"%PDF")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "rows, expected",
    [
        ([], Decimal("0")),
        ([("2", "1.5")], Decimal("3.00")),
        ([("2", "1.5"), ("4", "0.25")], Decimal("4.00")),
        # items without weight weigh nothing
        ([("5", "0"), ("2", "3")], Decimal("6")),
        ([("5", "0"), ("7", "0")], Decimal("0")),
    ],
)
def test_order_total_weight_sums_amount_times_unit_weight(rows, expected) -> None:
    order = OutboundOrderFactory.it(customer=CustomerFactory(), currency="CZK")
    for amount, weight in rows:
        OutboundOrderItemFactory(
            order=order,
            amount=Decimal(amount),
            total_price=10,
            unit_price=10,
            stock_product=StockProductFactory.it(unit_weight=Decimal(weight)),
        )

    data = SPECS[DocumentTarget.OUTBOUND_ORDER].build(order.code)

    assert data.summaries["total_weight"] == expected


@pytest.mark.django_db
def test_order_total_weight_excludes_returned_goods() -> None:
    order = OutboundOrderFactory.it(customer=CustomerFactory(), currency="CZK")
    product = StockProductFactory.it(unit_weight=Decimal("2"))
    sold = OutboundOrderItemFactory(
        order=order, amount=10, total_price=100, unit_price=10, stock_product=product
    )
    OutboundOrderItemFactory(
        order=order,
        amount=3,
        total_price=30,
        unit_price=10,
        is_returned=True,
        returned_from=sold,
        stock_product=product,
    )

    data = SPECS[DocumentTarget.OUTBOUND_ORDER].build(order.code)

    assert data.summaries["total_weight"] == Decimal("14")


@pytest.mark.parametrize(
    "target",
    [DocumentTarget.OUTBOUND_ORDER, DocumentTarget.DELIVERY_NOTE, DocumentTarget.OFFER],
)
def test_total_weight_is_an_optional_summary_not_in_default_layout(target) -> None:
    assert "total_weight" in {s.key for s in SPECS[target].summaries}
    assert "total_weight" not in {f.key for f in default_layout(target).items.summaries}


# --- item weight column -------------------------------------------------------------

OUTGOING_TARGETS = [
    DocumentTarget.OUTBOUND_INVOICE,
    DocumentTarget.CREDIT_NOTE_ISSUED,
    DocumentTarget.DELIVERY_NOTE,
    DocumentTarget.OUTBOUND_ORDER,
    DocumentTarget.OFFER,
    DocumentTarget.ISSUE_NOTE,
]


@pytest.mark.parametrize("target", OUTGOING_TARGETS)
def test_weight_is_offered_as_an_item_column(target) -> None:
    assert SPECS[target].fields_of("items")["weight"].label == "Hmotnost"


@pytest.mark.parametrize("target", OUTGOING_TARGETS)
def test_weight_is_not_in_the_default_layout(target) -> None:
    assert "weight" not in {c.key for c in default_layout(target).items.columns}


def test_goods_receipt_has_no_weight_column() -> None:
    assert "weight" not in SPECS[DocumentTarget.GOODS_RECEIPT].fields_of("items")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "amount, unit_weight, non_physical, expected",
    [
        ("2", "1.5", False, Decimal("3")),
        ("4", "0.25", False, Decimal("1")),
        ("5", "0", False, Decimal("0")),
        ("2", "3", True, Decimal("0")),
    ],
)
def test_issue_note_rows_carry_the_weight(
    amount, unit_weight, non_physical, expected
) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    product = StockProductFactory.it(
        unit_weight=Decimal(unit_weight),
        type=ProductTypeFactory(name=f"t{non_physical}", non_physical=non_physical),
    )
    order_item = OutboundOrderItemFactory(
        order=order, stock_product=product, amount=Decimal(amount)
    )
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=note, source_order_item=order_item, amount=Decimal(amount)
    )

    data = SPECS[DocumentTarget.ISSUE_NOTE].build(note.code)

    assert data.items[0]["weight"] == expected
    assert data.summaries["total_weight"] == expected


def test_issue_note_total_weight_is_an_optional_summary(db) -> None:
    spec = SPECS[DocumentTarget.ISSUE_NOTE]
    assert "total_weight" in {s.key for s in spec.summaries}
    assert "total_weight" not in {
        f.key for f in default_layout(DocumentTarget.ISSUE_NOTE).items.summaries
    }


# --- shipping fields, shipped date, výdejka parity (#258) ---------------------------


SHIPPING_KEYS = [
    "shipping_type",
    "package_number",
    "dimensions",
    "shipping_price",
    "shipping_price_with_vat",
]
OUTGOING = [DocumentTarget.DELIVERY_NOTE, DocumentTarget.ISSUE_NOTE]


@pytest.mark.django_db
@pytest.mark.parametrize("target", OUTGOING)
def test_shipping_fields_are_offered_in_header_and_customer(target) -> None:
    spec = SPECS[target]

    for key in [*SHIPPING_KEYS, "shipped_date"]:
        assert key in spec.fields_of("header")
    for key in SHIPPING_KEYS:
        assert key in spec.fields_of("customer")


@pytest.mark.parametrize(
    "target", [DocumentTarget.OUTBOUND_ORDER, DocumentTarget.OFFER]
)
def test_other_documents_offer_no_shipping_fields(target) -> None:
    assert not set(SHIPPING_KEYS) & set(SPECS[target].fields_of("customer"))
    assert "shipped_date" not in SPECS[target].fields_of("header")


@pytest.mark.django_db
@pytest.mark.parametrize("target", OUTGOING)
@pytest.mark.parametrize(
    "sizes, dimensions",
    [
        ((Decimal("10"), Decimal("20.50"), Decimal("30")), "10 x 20.5 x 30"),
        ((Decimal("10"), None, Decimal("30")), None),
        ((None, None, None), None),
    ],
)
def test_shipping_values_in_header_and_customer(target, sizes, dimensions) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, index=0)
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundOrderShippingFactory.it(
        order=order,
        shipping_type=ShippingTypeFactory(name="Balik PPL"),
        package_number="PKG-1",
        width=sizes[0],
        height=sizes[1],
        depth=sizes[2],
        price=Decimal("100"),
        price_with_vat=Decimal("121"),
    )

    data = SPECS[target].build(note.code)

    assert data.customer is not None
    for block in (data.header, data.customer):
        assert block["shipping_type"] == "Balik PPL"
        assert block["package_number"] == "PKG-1"
        assert block["dimensions"] == dimensions
        assert block["shipping_price"] == Decimal("100")
        assert block["shipping_price_with_vat"] == Decimal("121")


@pytest.mark.django_db
@pytest.mark.parametrize("target", OUTGOING)
def test_shipping_values_are_empty_for_an_unshipped_order(target) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, index=0)
    note = WarehouseOrderOutFactory.it(order=order)

    data = SPECS[target].build(note.code)

    assert data.shipping_footer is None or isinstance(data.shipping_footer, dict)
    for key in ("shipping_type", "package_number", "dimensions", "shipping_price"):
        assert data.header[key] is None


@pytest.mark.django_db
@pytest.mark.parametrize("target", OUTGOING)
def test_shipped_date_is_the_completion_of_the_vydejka(target) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, index=0)
    done = datetime(2026, 5, 4, 10, 0, tzinfo=timezone.utc)
    completed = WarehouseOrderOutFactory.it(order=order, completed_date=done)
    open_note = WarehouseOrderOutFactory.it(order=order)

    assert SPECS[target].build(completed.code).header["shipped_date"] == done
    assert SPECS[target].build(open_note.code).header["shipped_date"] is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dates, expected",
    [
        ([], None),
        ([None], None),
        (
            [datetime(2026, 5, 4, tzinfo=timezone.utc)],
            datetime(2026, 5, 4, tzinfo=timezone.utc),
        ),
        (
            [
                datetime(2026, 5, 4, tzinfo=timezone.utc),
                None,
                datetime(2026, 5, 9, tzinfo=timezone.utc),
            ],
            datetime(2026, 5, 9, tzinfo=timezone.utc),
        ),
    ],
)
def test_shipped_date_of_the_whole_order_is_the_latest_completed_vydejka(
    dates, expected
) -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    OutboundOrderItemFactory(order=order, index=0)
    for completed in dates:
        WarehouseOrderOutFactory.it(order=order, completed_date=completed)

    data = SPECS[DocumentTarget.DELIVERY_NOTE].build(order.code)

    assert data.header["shipped_date"] == expected


@pytest.mark.django_db
def test_issue_note_rows_are_priced_from_the_parent_order() -> None:
    order = OutboundOrderFactory.it(currency="CZK")
    product = StockProductFactory()
    parent = OutboundOrderItemFactory(
        order=order,
        stock_product=product,
        index=0,
        amount=10,
        unit_price=50,
        total_price=500,
        document_unit_price=50,
        document_total_price=500,
    )
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory(
        warehouse_order=note,
        stock_product=product,
        source_order_item=parent,
        index=0,
        amount=4,
    )

    data = SPECS[DocumentTarget.ISSUE_NOTE].build(note.code)

    row = data.items[0]
    assert row["unit_price"] == 50
    assert row["total_price"] == Decimal("200")
    assert row["total_price_with_tax"] == Decimal("242.00")
    assert data.summaries["total_amount"] == Decimal("200")


@pytest.mark.django_db
@pytest.mark.parametrize("target", OUTGOING)
def test_ship_to_is_off_in_the_default_layouts(target) -> None:
    assert default_layout(target).ship_to.enabled is False


@pytest.mark.django_db
def test_issue_note_prints_the_ship_to_block_when_enabled() -> None:
    order = _ship_to_order(name="Jan Novak", street="Dlouha 5", city="Praha")
    note = WarehouseOrderOutFactory.it(order=order)
    layout = default_layout(DocumentTarget.ISSUE_NOTE)

    off = service.render_record_html(DocumentTarget.ISSUE_NOTE, note.code, layout)
    layout.ship_to.enabled = True
    on = service.render_record_html(DocumentTarget.ISSUE_NOTE, note.code, layout)

    assert "Dlouha 5" not in off
    assert "Dlouha 5" in on
