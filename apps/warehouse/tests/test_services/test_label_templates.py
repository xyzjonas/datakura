import re
from typing import Any

import pytest
from django.core.exceptions import ObjectDoesNotExist
from pydantic import ValidationError

from apps.warehouse.core.exceptions import (
    InvalidLabelLayoutError,
    NotFoundException,
)
from apps.warehouse.core.schemas.document_templates import (
    LayoutFieldSchema,
    LayoutPartSchema,
)
from apps.warehouse.core.schemas.label_templates import (
    LabelLayoutSchema,
    LabelPageSchema,
    LabelSectionSchema,
)
from apps.warehouse.core.services.label_renderer import mm_to_dots
from apps.warehouse.core.services.label_templates import (
    default_layout,
    label_template_service as service,
)
from apps.warehouse.models.label_template import (
    LabelGate,
    LabelTarget,
    LabelTemplate,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.label_template import (
    create_label,
    create_printer,
)
from apps.warehouse.tests.factories.printer import DocumentPrinterFactory
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import (
    CustomerProductCodeFactory,
    NormFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseOrderOutFactory,
)


@pytest.fixture
def receipt(db):
    """A goods receipt with one item -> (code, product)."""
    product = StockProductFactory(
        code="SCR-100", name="Šroub", norm=NormFactory(code="933")
    )
    order = InboundWarehouseOrderFactory.create_complete(product=product, amount=5)
    return order.code, product


@pytest.fixture
def issue_note(db):
    """An issue note with one item -> (code, product)."""
    customer = CustomerFactory(requires_own_codes=True)
    product = StockProductFactory(code="NUT-7", name="Matice")
    CustomerProductCodeFactory.it(customer=customer, product=product, code="THEIRS-42")
    order = OutboundOrderFactory.it(customer=customer, currency="CZK")
    order_item = OutboundOrderItemFactory(order=order, stock_product=product)
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=note, source_order_item=order_item
    )
    return note.code, product


def _top_text(zpl: str) -> list[str]:
    return [p.split("^FS")[0] for p in zpl.split("^FH_^FD")[1:]]


# --- layout schema ---------------------------------------------------------------


def test_default_layouts_are_valid_and_use_known_attributes() -> None:
    for target in LabelTarget:
        service.validate(target, default_layout(target))


def _section(*columns: list[LayoutFieldSchema], align: str = "center") -> dict:
    return {"columns": list(columns), "align": align}


def _layout(*sections: dict) -> LabelLayoutSchema:
    return LabelLayoutSchema.model_validate({"sections": list(sections)})


def test_barcode_is_allowed_in_any_single_column_section() -> None:
    barcode = LayoutFieldSchema(key="product_code", barcode=True)

    layout = _layout(_section([barcode]), _section([barcode]), _section([barcode]))

    assert len(layout.sections) == 3


@pytest.mark.parametrize(
    "section",
    [
        # two columns
        _section(
            [LayoutFieldSchema(key="product_code", barcode=True)],
            [LayoutFieldSchema(text="x")],
        ),
        _section(
            [LayoutFieldSchema(text="x")],
            [LayoutFieldSchema(key="product_code", barcode=True)],
        ),
        # inside a composite
        _section(
            [
                LayoutFieldSchema(
                    parts=[LayoutPartSchema(key="product_code", barcode=True)]
                )
            ]
        ),
        # the logo
        _section([LayoutFieldSchema(key="logo", barcode=True)]),
    ],
    ids=["left of two", "right of two", "composite", "logo"],
)
def test_barcode_needs_a_single_column_plain_value(section) -> None:
    with pytest.raises(ValidationError):
        _layout(section)


def test_a_line_is_a_single_row() -> None:
    with pytest.raises(ValidationError, match="row"):
        _layout(
            _section(
                [
                    LayoutFieldSchema(
                        direction="column",
                        parts=[LayoutPartSchema(key="product_code")],
                    )
                ]
            )
        )


@pytest.mark.parametrize(
    "sections",
    [
        [_section([], [], [])],  # three columns
        [{"columns": []}],  # no column
        [_section([], align="justify")],
        [_section([LayoutFieldSchema(text="x")] * 7)],  # too many lines
        [_section([])] * 11,  # too many sections
    ],
    ids=["3 columns", "0 columns", "bad align", "7 lines", "11 sections"],
)
def test_section_bounds(sections) -> None:
    with pytest.raises(ValidationError):
        _layout(*sections)


@pytest.mark.parametrize("count", [0, 1, 10])
def test_any_number_of_sections_up_to_the_limit(count) -> None:
    assert len(_layout(*[_section([])] * count).sections) == count


@pytest.mark.parametrize("valign", ["top", "middle", "bottom", "between"])
def test_vertical_alignment_choices(valign) -> None:
    assert LabelPageSchema(valign=valign).valign == valign


def test_vertical_alignment_defaults_to_between_and_rejects_others() -> None:
    assert LabelPageSchema().valign == "between"
    with pytest.raises(ValidationError):
        LabelPageSchema(valign="center")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "page",
    [
        dict(width_mm=9),
        dict(width_mm=201),
        dict(height_mm=0),
        dict(dpi=250),
        dict(margin_mm=-1),
        dict(barcode_height_mm=2),
        dict(valign="justify"),
    ],
)
def test_page_bounds(page) -> None:
    with pytest.raises(ValidationError):
        LabelPageSchema(**page)


def test_margins_must_leave_room() -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.page = LabelPageSchema(width_mm=20, height_mm=20, margin_mm=10)

    with pytest.raises(InvalidLabelLayoutError, match="margins"):
        service.validate(LabelTarget.GOODS_RECEIPT, layout)


def test_unknown_attribute_is_rejected_also_inside_a_composite() -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(key="nope")]]
    with pytest.raises(InvalidLabelLayoutError, match="nope"):
        service.validate(LabelTarget.GOODS_RECEIPT, layout)

    layout.sections[0].columns = [
        [
            LayoutFieldSchema(
                parts=[
                    LayoutPartSchema(key="product_code"),
                    LayoutPartSchema(key="zzz"),
                ]
            )
        ]
    ]
    with pytest.raises(InvalidLabelLayoutError, match="zzz"):
        service.validate(LabelTarget.GOODS_RECEIPT, layout)


def test_static_text_needs_no_catalog_entry() -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Interní")]]

    service.validate(LabelTarget.GOODS_RECEIPT, layout)


# --- storage -----------------------------------------------------------------------


@pytest.mark.parametrize("target", list(LabelTarget))
def test_nothing_saved_means_the_default(db, target) -> None:
    assert service.get_layout(target) == (default_layout(target), True)
    assert service.list_templates() == []
    assert [g.label_id for g in service.list_gates()] == [None, None, None]


def test_create_update_and_delete(db) -> None:
    created = service.create_template(
        "Velký štítek", LabelTarget.ISSUE_NOTE, gate=LabelGate.ISSUE_NOTE
    )

    assert created.layout == default_layout(LabelTarget.ISSUE_NOTE)
    assert (created.name, created.gate, created.printer_code) == (
        "Velký štítek",
        LabelGate.ISSUE_NOTE,
        None,
    )
    layout = default_layout(LabelTarget.ISSUE_NOTE)
    layout.page.width_mm = 76
    layout.sections[2].columns = [[]]
    printer = create_printer()

    updated = service.update_template(
        created.id, "Expediční", LabelGate.ISSUE_NOTE, printer.code, layout
    )

    assert (updated.name, updated.printer_code) == ("Expediční", printer.code)
    assert service.get_layout(LabelTarget.ISSUE_NOTE) == (layout, False)
    gates = {g.gate: g.label_name for g in service.list_gates()}
    assert gates == {
        LabelGate.GOODS_RECEIPT: None,
        LabelGate.PRODUCTION_RECEIPT: None,
        LabelGate.ISSUE_NOTE: "Expediční",
    }

    service.delete_template(created.id)

    assert not LabelTemplate.objects.exists()
    assert service.get_layout(LabelTarget.ISSUE_NOTE)[1] is True


def test_any_number_of_labels_but_one_per_gate(db) -> None:
    first = service.create_template(
        "A", LabelTarget.GOODS_RECEIPT, gate=LabelGate.GOODS_RECEIPT
    )
    service.create_template("B", LabelTarget.GOODS_RECEIPT)
    service.create_template("C", LabelTarget.GOODS_RECEIPT)

    # taking the gate takes it from the previous label
    second = service.create_template(
        "D", LabelTarget.GOODS_RECEIPT, gate=LabelGate.GOODS_RECEIPT
    )

    assert [t.name for t in service.list_templates()] == ["A", "B", "C", "D"]
    assert service.get_template(first.id).gate is None
    assert service.get_template(second.id).gate == LabelGate.GOODS_RECEIPT


def test_moving_a_label_to_another_label_s_gate(db) -> None:
    first = create_label(target=LabelTarget.GOODS_RECEIPT)
    other = create_label(target=LabelTarget.GOODS_RECEIPT, gate=None)

    service.update_template(
        other.pk,
        other.name,
        LabelGate.GOODS_RECEIPT,
        None,
        default_layout("goods_receipt"),
    )

    first.refresh_from_db()
    other.refresh_from_db()
    assert (first.gate, other.gate) == (None, "goods_receipt")


def test_unassigning_the_gate_keeps_the_label(db) -> None:
    label = create_label()

    service.update_template(
        label.pk, label.name, None, None, default_layout(LabelTarget.GOODS_RECEIPT)
    )

    label.refresh_from_db()
    assert label.gate is None
    assert service.get_layout(LabelTarget.GOODS_RECEIPT)[1] is True


@pytest.mark.parametrize("name", ["Taken", "taken", "  TAKEN "])
def test_name_must_be_unique_ignoring_case(db, name) -> None:
    create_label(name="Taken", gate=None)

    with pytest.raises(InvalidLabelLayoutError, match="already exists"):
        service.create_template(name, LabelTarget.GOODS_RECEIPT)

    assert LabelTemplate.objects.count() == 1


@pytest.mark.parametrize("name", ["", "   "])
def test_name_is_required(db, name) -> None:
    with pytest.raises(InvalidLabelLayoutError):
        service.create_template(name, LabelTarget.GOODS_RECEIPT)


def test_renaming_to_its_own_name_is_fine(db) -> None:
    label = create_label(name="Mine")

    service.update_template(
        label.pk, "Mine", None, None, default_layout(LabelTarget.GOODS_RECEIPT)
    )


@pytest.mark.parametrize(
    "target, gate",
    [
        (LabelTarget.GOODS_RECEIPT, LabelGate.ISSUE_NOTE),
        (LabelTarget.ISSUE_NOTE, LabelGate.GOODS_RECEIPT),
        (LabelTarget.ISSUE_NOTE, LabelGate.PRODUCTION_RECEIPT),
    ],
)
def test_label_must_fit_the_document_of_its_gate(db, target, gate) -> None:
    with pytest.raises(InvalidLabelLayoutError, match="prints"):
        service.create_template("X", target, gate=gate)

    label = create_label(target=target, gate=None)
    with pytest.raises(InvalidLabelLayoutError, match="prints"):
        service.update_template(label.pk, "X", gate, None, default_layout(target))


@pytest.mark.parametrize("printer_factory", [DocumentPrinterFactory])
def test_only_a_label_printer_can_be_set(db, printer_factory) -> None:
    printer = printer_factory()

    with pytest.raises(InvalidLabelLayoutError, match="Zebra"):
        service.create_template(
            "X", LabelTarget.GOODS_RECEIPT, printer_code=printer.code
        )


def test_unknown_printer_is_not_found(db) -> None:
    with pytest.raises(NotFoundException):
        service.create_template("X", LabelTarget.GOODS_RECEIPT, printer_code="NOPE")


def test_unknown_label_is_not_found(db) -> None:
    with pytest.raises(NotFoundException):
        service.get_template(999)
    with pytest.raises(NotFoundException):
        service.delete_template(999)


def test_deleting_the_printer_keeps_the_label(db) -> None:
    printer = create_printer()
    label = create_label(printer=printer)

    printer.delete()

    label.refresh_from_db()
    assert label.printer is None


def test_save_rejects_an_invalid_layout_and_keeps_the_old_one(db) -> None:
    target = LabelTarget.GOODS_RECEIPT
    label = create_label(target=target)
    layout = default_layout(target)
    layout.sections[0].columns = [[LayoutFieldSchema(key="nope")]]

    with pytest.raises(InvalidLabelLayoutError):
        service.update_template(
            label.pk, label.name, LabelGate(target.value), None, layout
        )

    assert service.get_layout(target) == (default_layout(target), False)


def test_labels_of_the_gates_are_independent(db) -> None:
    create_label(target=LabelTarget.GOODS_RECEIPT)

    assert service.get_layout(LabelTarget.ISSUE_NOTE)[1] is True


@pytest.mark.parametrize("target", list(LabelTarget))
def test_catalog_offers_item_and_document_attributes(db, target) -> None:
    label = create_label(target=target)
    keys = {f.key for f in service.get_template(label.pk).catalog.fields}

    assert keys >= {"product_code", "product_name", "norm", "amount", "unit"}
    assert keys >= {"origin_country", "batch", "code", "printed_at"}
    assert "logo" in keys
    assert ("delivery_code" in keys) is (target is LabelTarget.ISSUE_NOTE)


# --- records / items ---------------------------------------------------------------


def test_lists_records_and_items(receipt) -> None:
    code, product = receipt

    assert code in {r.code for r in service.list_records(LabelTarget.GOODS_RECEIPT)}
    assert code not in {r.code for r in service.list_records(LabelTarget.ISSUE_NOTE)}
    (item,) = service.list_items(LabelTarget.GOODS_RECEIPT, code)
    assert item.index == 1
    assert item.label == f"{product.code} - {product.name}"


def test_items_of_unknown_record(db) -> None:
    with pytest.raises(ObjectDoesNotExist):  # the API answers 404
        service.list_items(LabelTarget.GOODS_RECEIPT, "NOPE")


# --- rendering ---------------------------------------------------------------------


def test_receipt_label_with_the_default_layout(receipt) -> None:
    code, product = receipt

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1)

    page = default_layout(LabelTarget.GOODS_RECEIPT).page
    assert (preview.width_dots, preview.height_dots) == (
        mm_to_dots(page.width_mm, page.dpi),
        mm_to_dots(page.height_mm, page.dpi),
    )
    assert preview.warnings == []
    assert f"^PW{preview.width_dots}" in preview.zpl
    assert f"^FD>:{product.code}^FS" in preview.zpl
    assert "Šroub" in preview.svg and "Šroub" in preview.zpl
    assert preview.svg.startswith("<svg")


def test_issue_label_barcodes_the_customers_code(issue_note) -> None:
    code, _ = issue_note

    zpl = service.render_preview(LabelTarget.ISSUE_NOTE, code, 1).zpl

    assert "^FD>:THEIRS-42^FS" in zpl


def test_preview_of_a_draft_layout_does_not_touch_the_saved_one(receipt) -> None:
    code, product = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[1].columns = [
        [LayoutFieldSchema(key="product_name", barcode=False)]
    ]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout).zpl

    assert "^BC" not in zpl
    assert "^BC" in service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1).zpl


def test_preview_validates_a_draft_layout(receipt) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(key="nope")]]

    with pytest.raises(InvalidLabelLayoutError):
        service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout)


def test_saved_layout_is_what_gets_rendered(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Interní sklad")]]
    create_label(layout=layout.model_dump(mode="json"))

    zpl = service.render_zpl(LabelTarget.GOODS_RECEIPT, code, 1)

    assert "Interní sklad" in zpl


@pytest.mark.parametrize("item_index", [0, 2, -1, 999])
def test_unknown_item_is_not_found(receipt, item_index) -> None:
    with pytest.raises(NotFoundException):
        service.render_label(LabelTarget.GOODS_RECEIPT, receipt[0], item_index)


def test_unknown_record_is_not_found(db) -> None:
    with pytest.raises(ObjectDoesNotExist):
        service.render_label(LabelTarget.GOODS_RECEIPT, "NOPE", 1)


def test_composite_line_joins_filled_values_and_skips_empty_ones(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [
        [
            LayoutFieldSchema(
                show_label=False,
                separator=" / ",
                parts=[
                    LayoutPartSchema(key="product_code", show_label=False),
                    LayoutPartSchema(key="batch", show_label=False),  # empty
                    LayoutPartSchema(text="CZ", show_label=False),
                ],
            )
        ]
    ]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout).zpl

    assert "SCR-100 / CZ" in zpl


def test_captions_are_printed_only_when_shown(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)

    layout.sections[0].columns = [
        [LayoutFieldSchema(key="product_code", label="Kód:", show_label=True)]
    ]
    assert (
        "Kód: SCR-100"
        in service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout).zpl
    )

    layout.sections[0].columns = [
        [LayoutFieldSchema(key="product_code", label="Kód:", show_label=False)]
    ]
    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout).zpl
    assert "Kód:" not in zpl


def test_barcode_never_carries_the_caption(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[1].columns = [
        [
            LayoutFieldSchema(
                key="product_code", label="Kód:", show_label=True, barcode=True
            )
        ]
    ]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout).zpl

    assert "^FD>:SCR-100^FS" in zpl


def test_quantity_and_norm_are_formatted_like_in_documents(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(key="amount")]]
    layout.sections[2].columns = [[LayoutFieldSchema(key="norm")]]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout).zpl

    assert "^FD5^FS" in zpl  # no trailing zeros
    assert "DIN 933" in zpl


def test_long_values_are_cut_and_reported(db) -> None:
    product = StockProductFactory(code="LONG-1", name="Velmi dlouhý název zboží " * 8)
    code = InboundWarehouseOrderFactory.create_complete(product=product).code

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1)

    assert "..." in preview.zpl
    assert any("zkrácen" in w for w in preview.warnings)


@pytest.mark.parametrize("name", ["Evil^XZ^XA~JA", "a\nb", "a_b\\c", "<script>"])
def test_hostile_values_cannot_break_the_zpl_or_the_svg(db, name) -> None:
    product = StockProductFactory(code="HOSTILE-1", name=name)
    code = InboundWarehouseOrderFactory.create_complete(product=product).code

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1)

    assert preview.zpl.count("^XA") == 1 and preview.zpl.count("^XZ") == 1
    assert "~JA" not in preview.zpl
    assert "<script>" not in preview.svg


def test_unencodable_barcode_value_is_reported_and_printed_as_text(db) -> None:
    product = StockProductFactory(code="ČÁRA-1")
    code = InboundWarehouseOrderFactory.create_complete(product=product).code

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1)

    assert "^BC" not in preview.zpl
    assert "ČÁRA-1" in preview.zpl
    assert any("nelze zakódovat" in w for w in preview.warnings)


def test_layout_without_lines_is_an_empty_label(receipt) -> None:
    layout = LabelLayoutSchema()

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout)

    assert "Štítek je prázdný." in preview.warnings
    assert "^FD" not in preview.zpl


def test_line_with_only_empty_values_is_left_out(receipt) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[2].columns = [[LayoutFieldSchema(key="batch")]]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout).zpl

    assert (
        len(_top_text(zpl)) == 2 + 1
    )  # name (+ its bold strike is separate) + barcode text


@pytest.mark.parametrize("dpi", [203, 300, 600])
def test_dpi_scales_the_label(receipt, dpi) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.page.dpi = dpi

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout)

    assert preview.width_dots == mm_to_dots(100, dpi)
    assert preview.height_dots == mm_to_dots(50, dpi)


# --- more lines per section ------------------------------------------------------


def _text_y(zpl: str, text: str) -> int:
    """The y of the first text field carrying `text`."""
    import re

    return int(re.search(rf"\^FO\d+,(\d+)\^A0N[^\n]*\^FD{re.escape(text)}\^FS", zpl)[1])  # type: ignore[index]


def test_every_section_may_have_several_lines(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [
        [LayoutFieldSchema(text="T1"), LayoutFieldSchema(text="T2")]
    ]
    layout.sections[1].columns = [
        [
            LayoutFieldSchema(key="product_code", barcode=True),
            LayoutFieldSchema(text="M2"),
        ]
    ]
    layout.sections[2].columns = [
        [LayoutFieldSchema(text="B1"), LayoutFieldSchema(text="B2")]
    ]

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout)

    ys = [_text_y(preview.zpl, t) for t in ("T1", "T2", "M2", "B1", "B2")]
    assert ys == sorted(ys) and len(set(ys)) == 5  # top to bottom, in the set order
    assert preview.warnings == []


def test_lines_keep_their_own_font_size(receipt) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [
        [
            LayoutFieldSchema(text="Big", font_size=20),
            LayoutFieldSchema(text="Small", font_size=6),
        ]
    ]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout).zpl

    assert "^A0N,56^FB" in zpl and "^A0N,17^FB" in zpl  # 20 pt / 6 pt at 203 dpi


def test_only_the_middle_section_may_hold_more_barcodes(receipt) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[1].columns = [
        [
            LayoutFieldSchema(key="product_code", barcode=True),
            LayoutFieldSchema(key="product_code", barcode=True),
        ]
    ]

    zpl = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout).zpl

    assert zpl.count("^BCN") == 2


def test_overflowing_lines_only_warn_and_are_still_printed(receipt) -> None:
    """The user decides: too many lines for a small label is a warning, not an error."""
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.page.height_mm = 20
    layout.sections[0].columns = [
        [LayoutFieldSchema(text=f"Line {i}", font_size=14) for i in range(5)]
    ]

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout)

    assert "Obsah se nevejde na výšku štítku." in preview.warnings
    assert all(f"Line {i}" in preview.zpl for i in range(5))
    service.validate(LabelTarget.GOODS_RECEIPT, layout)  # saving it is allowed too


def test_too_long_line_among_others_is_cut_with_a_warning(receipt) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [
        [LayoutFieldSchema(text="ok"), LayoutFieldSchema(text="x" * 150)]
    ]

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, receipt[0], 1, layout)

    assert len([w for w in preview.warnings if "zkrácen" in w]) == 1


def test_section_has_a_limit_of_lines() -> None:
    with pytest.raises(ValidationError, match="at most"):
        LabelLayoutSchema.model_validate({"top": [{"text": "x"}] * 7})


@pytest.mark.parametrize(
    "legacy, expected",
    [(None, 0), ({"text": "old"}, 1), ([{"text": "a"}, {"text": "b"}], 2)],
)
def test_layout_saved_with_single_line_sections_still_loads(legacy, expected) -> None:
    layout = LabelLayoutSchema.model_validate({"top": legacy})

    assert len(layout.lines) == expected


# --- external code + certification attributes ------------------------------------


def _label_item(target: LabelTarget, code: str) -> dict:
    from apps.warehouse.core.services.document_data import SPECS
    from apps.warehouse.models.document_template import DocumentTarget

    spec = SPECS[DocumentTarget(target.value)]
    (item,) = spec.build_for_labels(code).items
    return item


def _certified_batch(certification_code: str | None):
    from apps.warehouse.tests.factories.certification import CertificationFactory
    from apps.warehouse.tests.factories.packaging import BatchFactory

    cert = CertificationFactory(code=certification_code) if certification_code else None
    batch = BatchFactory.it(certification=cert)
    batch.attach_barcode(f"BATCH-{batch.pk}", is_primary=True)
    return batch


@pytest.mark.parametrize("target", [LabelTarget.GOODS_RECEIPT, LabelTarget.ISSUE_NOTE])
def test_catalog_has_external_code_and_certification(db, target) -> None:
    keys = {
        f.key
        for f in service.get_template(create_label(target=target).pk).catalog.fields
    }

    assert {"external_code", "certification"} <= keys


@pytest.mark.parametrize("external_code", ["CUST-1", None, ""])
def test_receipt_label_carries_the_external_code_of_the_order(
    receipt, external_code
) -> None:
    from apps.warehouse.models.warehouse import InboundWarehouseOrder

    code, _ = receipt
    order = InboundWarehouseOrder.objects.get(code=code).order
    assert order
    order.external_code = external_code
    order.save()

    item = _label_item(LabelTarget.GOODS_RECEIPT, code)

    assert item["external_code"] == external_code


@pytest.mark.parametrize("external_code", ["CUST-1", None, ""])
def test_issue_label_carries_the_external_code_of_the_order(
    issue_note, external_code
) -> None:
    from apps.warehouse.models.warehouse import OutboundWarehouseOrder

    code, _ = issue_note
    order = OutboundWarehouseOrder.objects.get(code=code).order
    assert order
    order.external_code = external_code
    order.save()

    item = _label_item(LabelTarget.ISSUE_NOTE, code)

    assert item["external_code"] == external_code


@pytest.mark.parametrize(
    "certification_code, has_batch, expected",
    [
        ("CERT-A", True, "CERT-A"),  # batch with a certification
        (None, True, None),  # batch without a certification
        (None, False, None),  # no batch at all
    ],
)
def test_receipt_label_carries_the_certification_of_the_batch(
    receipt, certification_code, has_batch, expected
) -> None:
    from apps.warehouse.models.warehouse import InboundWarehouseOrderItem

    code, _ = receipt
    if has_batch:
        batch = _certified_batch(certification_code)
        InboundWarehouseOrderItem.objects.filter(warehouse_order__code=code).update(
            batch_barcode=f"BATCH-{batch.pk}"
        )

    item = _label_item(LabelTarget.GOODS_RECEIPT, code)

    assert item["certification"] == expected


@pytest.mark.parametrize(
    "certification_code, has_batch, expected",
    [("CERT-B", True, "CERT-B"), (None, True, None), (None, False, None)],
)
def test_issue_label_carries_the_certification_of_the_batch(
    issue_note, certification_code, has_batch, expected
) -> None:
    from apps.warehouse.models.warehouse import OutboundWarehouseOrderItem

    code, _ = issue_note
    if has_batch:
        OutboundWarehouseOrderItem.objects.filter(warehouse_order__code=code).update(
            desired_batch=_certified_batch(certification_code)
        )

    item = _label_item(LabelTarget.ISSUE_NOTE, code)

    assert item["certification"] == expected


def test_new_attributes_are_printed_and_blank_when_missing(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [
        [
            LayoutFieldSchema(
                key="external_code", label="Externí číslo", show_label=True
            ),
            LayoutFieldSchema(
                key="certification", label="Certifikace", show_label=True
            ),
        ]
    ]

    preview = service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout)

    assert "Externí číslo EXT-" in preview.zpl
    assert "Certifikace" not in preview.zpl  # blank value -> the line is left out


# --- two columns -----------------------------------------------------------------


def _two_columns(
    left: list[LayoutFieldSchema] | None = None,
    right: list[LayoutFieldSchema] | None = None,
    align: Any = "center",
) -> LabelLayoutSchema:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0] = LabelSectionSchema(
        columns=[
            [LayoutFieldSchema(text="L1"), LayoutFieldSchema(text="L2")]
            if left is None
            else left,
            [LayoutFieldSchema(text="R1")] if right is None else right,
        ],
        align=align,
    )
    return layout


def _field(zpl: str, text: str) -> tuple[int, int, int, str]:
    """(x, y, block width, alignment) of the text field."""
    match = re.search(
        rf"\^FO(\d+),(\d+)\^A0N,\d+\^FB(\d+),1,0,(\w),0\^FH_\^FD{re.escape(text)}\^FS",
        zpl,
    )
    assert match, text
    return int(match[1]), int(match[2]), int(match[3]), match[4]


def _field_x(zpl: str, text: str) -> int:
    return _field(zpl, text)[0]


def _render(code: str, layout: LabelLayoutSchema):
    return service.render_preview(LabelTarget.GOODS_RECEIPT, code, 1, layout)


def test_two_column_section_prints_the_columns_side_by_side(receipt) -> None:
    code, _ = receipt

    preview = _render(code, _two_columns())

    assert _field_x(preview.zpl, "L1") == _field_x(preview.zpl, "L2")
    assert _field_x(preview.zpl, "R1") > _field_x(preview.zpl, "L1")
    assert _text_y(preview.zpl, "L1") == _text_y(preview.zpl, "R1")  # a row
    assert _text_y(preview.zpl, "L2") > _text_y(preview.zpl, "L1")  # top-down
    assert preview.warnings == []


def test_two_column_bottom_section_works_too(receipt) -> None:
    code, _ = receipt
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[2].columns = [
        [LayoutFieldSchema(text="BL")],
        [LayoutFieldSchema(text="BR")],
    ]

    zpl = _render(code, layout).zpl

    assert _field_x(zpl, "BR") > _field_x(zpl, "BL")
    assert _text_y(zpl, "BR") == _text_y(zpl, "BL")


def test_empty_right_column_leaves_the_left_in_its_half(receipt) -> None:
    code, _ = receipt

    zpl = _render(code, _two_columns(right=[])).zpl

    assert "L1" in zpl and "R1" not in zpl


def test_both_columns_empty_prints_no_row(receipt) -> None:
    code, _ = receipt

    preview = _render(code, _two_columns(left=[], right=[]))

    assert "L1" not in preview.zpl and preview.warnings == []


def test_long_text_is_cut_to_the_column_with_a_warning(receipt) -> None:
    code, _ = receipt
    layout = _two_columns(right=[LayoutFieldSchema(text="W" * 40)])

    preview = _render(code, layout)

    assert any("zkrácen" in w for w in preview.warnings)
    assert "W" * 40 not in preview.zpl


def test_lines_include_all_the_columns() -> None:
    layout = _layout(
        _section([LayoutFieldSchema(text="l")], [LayoutFieldSchema(text="r")]),
        _section([LayoutFieldSchema(text="b")]),
    )

    assert [name for name, _ in layout.lines] == [
        "section 1",
        "section 1",
        "section 2",
    ]


def test_unknown_attribute_in_a_right_column_is_rejected(receipt) -> None:
    code, _ = receipt
    layout = _two_columns(right=[LayoutFieldSchema(key="nope")])

    with pytest.raises(InvalidLabelLayoutError):
        _render(code, layout)


# --- horizontal alignment ----------------------------------------------------


@pytest.mark.parametrize(
    "align, expected",
    [("left", "L"), ("center", "C"), ("right", "R"), ("between", "L")],
)
def test_single_column_section_aligns_its_lines(receipt, align, expected) -> None:
    code, _ = receipt
    layout = _layout(_section([LayoutFieldSchema(text="Hello")], align=align))

    zpl = _render(code, layout).zpl

    assert _field(zpl, "Hello")[3] == expected


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_two_columns_follow_the_section_alignment(receipt, align) -> None:
    code, _ = receipt

    zpl = _render(code, _two_columns(align=align)).zpl

    assert _field(zpl, "L1")[3] == _field(zpl, "R1")[3] == align[0].upper()


def test_between_aligns_the_left_column_left_and_the_right_one_right(receipt) -> None:
    code, _ = receipt

    preview = _render(code, _two_columns(align="between"))

    left, right = _field(preview.zpl, "L1"), _field(preview.zpl, "R1")
    assert (left[3], right[3]) == ("L", "R")
    assert left[0] == 24  # the margin (3 mm at 203 dpi)
    assert right[0] + right[2] == 799 - 24  # ends at the right margin
    assert left[0] + left[2] < right[0]  # no overlap
    assert preview.warnings == []


def test_between_with_overlapping_texts_cuts_the_wider_one(receipt) -> None:
    code, _ = receipt
    layout = _two_columns(
        left=[LayoutFieldSchema(text="Short")],
        right=[LayoutFieldSchema(text="W" * 60)],
        align="between",
    )

    preview = _render(code, layout)

    left, right = _field(preview.zpl, "Short"), None
    assert left[2] < 200  # the short one keeps its own width
    assert any("zkrácen" in w for w in preview.warnings)
    assert "W" * 60 not in preview.zpl
    assert right is None


def test_between_with_both_texts_too_wide_cuts_both(receipt) -> None:
    code, _ = receipt
    layout = _two_columns(
        left=[LayoutFieldSchema(text="A" * 60)],
        right=[LayoutFieldSchema(text="B" * 60)],
        align="between",
    )

    preview = _render(code, layout)

    assert len([w for w in preview.warnings if "zkrácen" in w]) == 2


def test_empty_section_is_skipped_without_reserving_space(receipt) -> None:
    code, _ = receipt
    with_empty = default_layout(LabelTarget.GOODS_RECEIPT)
    with_empty.sections.insert(1, LabelSectionSchema(columns=[[], []]))

    base = _render(code, default_layout(LabelTarget.GOODS_RECEIPT)).zpl
    assert _render(code, with_empty).zpl == base


# --- vertical alignment ------------------------------------------------------


def _ys(zpl: str, *texts: str) -> list[int]:
    return [_field(zpl, t)[1] for t in texts]


def _stack(valign: str) -> LabelLayoutSchema:
    layout = _layout(
        _section([LayoutFieldSchema(text="A")]),
        _section([LayoutFieldSchema(text="B")]),
    )
    layout.page.valign = valign  # type: ignore[assignment]
    return layout


def test_vertical_alignment_positions_the_stack(receipt) -> None:
    code, _ = receipt
    ys = {
        valign: _ys(_render(code, _stack(valign)).zpl, "A", "B")
        for valign in ("top", "middle", "bottom", "between")
    }

    margin, height, text = 24, 400, 28
    assert ys["top"][0] == margin == ys["between"][0]
    assert ys["bottom"][1] + text == height - margin == ys["between"][1] + text
    assert ys["top"][0] < ys["middle"][0] < ys["bottom"][0]
    # top / middle / bottom keep the blocks together, between spreads them
    gaps = {k: v[1] - v[0] for k, v in ys.items()}
    assert gaps["top"] == gaps["middle"] == gaps["bottom"] < gaps["between"]


def test_a_single_block_is_centered_for_between_and_middle(receipt) -> None:
    code, _ = receipt
    ys = []
    for valign in ("between", "middle"):
        layout = _layout(_section([LayoutFieldSchema(text="A")]))
        layout.page.valign = valign
        ys.append(_field(_render(code, layout).zpl, "A")[1])

    assert ys[0] == ys[1] > 24


@pytest.mark.parametrize("valign", ["top", "middle", "bottom", "between"])
def test_overflowing_stack_only_warns_whatever_the_alignment(receipt, valign) -> None:
    code, _ = receipt
    layout = _layout(*[_section([LayoutFieldSchema(text="x", font_size=30)])] * 9)
    layout.page.valign = valign

    assert any("nevejde" in w for w in _render(code, layout).warnings)


# --- legacy layouts ----------------------------------------------------------


def test_default_layout_renders_exactly_like_the_legacy_one(receipt) -> None:
    code, _ = receipt
    default = default_layout(LabelTarget.GOODS_RECEIPT)
    legacy = LabelLayoutSchema.model_validate(
        {
            "page": {"align": "center"},
            "top": [{"key": "product_name", "bold": True, "show_label": False}],
            "middle": [
                {
                    "key": "product_code",
                    "barcode": True,
                    "barcode_text": True,
                    "show_label": False,
                }
            ],
            "bottom": [
                {
                    "show_label": False,
                    "separator": " ",
                    "parts": [
                        {"key": "amount", "show_label": False},
                        {"key": "unit", "show_label": False},
                    ],
                }
            ],
        }
    )

    assert legacy == default
    assert _render(code, legacy).zpl == _render(code, default).zpl


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_legacy_page_alignment_moves_to_every_section(align) -> None:
    layout = LabelLayoutSchema.model_validate(
        {
            "page": {"align": align},
            "top": [{"text": "t"}],
            "bottom": [{"text": "b"}],
        }
    )

    assert [s.align for s in layout.sections] == [align, align]


def test_legacy_columns_become_two_column_sections() -> None:
    layout = LabelLayoutSchema.model_validate(
        {
            "top": [{"text": "L"}],
            "top_columns": True,
            "top_right": [{"text": "R"}],
            "bottom": [{"text": "b"}],
            "bottom_columns": False,
            "bottom_right": [{"text": "dropped"}],
        }
    )

    assert [len(s.columns) for s in layout.sections] == [2, 1]
    assert layout.sections[0].columns[1][0].text == "R"


def test_legacy_layout_survives_a_save_round_trip(db) -> None:
    legacy: dict = {"page": {}, "top": [{"text": "x"}], "middle": None}
    label = service.create_template(
        "Old",
        LabelTarget.GOODS_RECEIPT,
        layout=LabelLayoutSchema.model_validate(legacy),
    )

    stored = LabelTemplate.objects.get(pk=label.id).layout

    assert "top" not in stored
    assert stored["sections"][0]["columns"][0][0]["text"] == "x"
    assert LabelLayoutSchema.model_validate(stored) == label.layout


def test_rows_saved_in_the_legacy_shape_still_render(receipt) -> None:
    code, _ = receipt
    create_label(
        gate="goods_receipt",
        layout={"page": {}, "top": [{"text": "Legacy row", "show_label": False}]},
    )

    layout, _ = service.get_layout(LabelTarget.GOODS_RECEIPT)

    assert layout.sections[0].columns[0][0].text == "Legacy row"
