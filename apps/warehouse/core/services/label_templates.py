"""Customisable label layouts: storage, validation and rendering over a real item.

A label is an ordered list of sections (a row of one or two columns), each column with any
number of lines, picked from the same attributes as the printed documents. The drawing itself is `label_renderer`; this
service only decides what is on each line. The saved layout is also what the printing
flow renders to ZPL (`render_zpl`), so the editor preview and the printed label match.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from apps.warehouse.core.exceptions import (
    ApiBaseException,
    InvalidLabelLayoutError,
    NotFoundException,
)
from apps.warehouse.core.schemas.document_templates import (
    CatalogFieldSchema,
    DocumentRecordSchema,
    LayoutFieldSchema,
    LayoutPartSchema,
)
from apps.warehouse.core.schemas.label_templates import (
    LabelCatalogSchema,
    LabelItemSchema,
    LabelLayoutSchema,
    LabelPageSchema,
    LabelGateSchema,
    LabelPreviewSchema,
    LabelSectionSchema,
    LabelTargetSchema,
    LabelTemplateListItemSchema,
    LabelTemplateSchema,
)
from apps.warehouse.core.schemas.printer import (
    PrintJobResultSchema,
    PrintOptionsSchema,
)
from apps.warehouse.core.services import label_renderer
from apps.warehouse.core.services.document_data import (
    DOCUMENT_CODE,
    LOGO,
    PRINTED_AT,
    SPECS,
    DocumentSpec,
    FieldDef,
)
from apps.warehouse.core.services.document_templates import LOGO_KEY, format_value
from apps.warehouse.core.services.label_renderer import (
    Align,
    Label,
    SectionAlign,
    TextLine,
)
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.services.printing.backends import ZplJob
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.label_template import LabelGate, LabelTarget, LabelTemplate
from apps.warehouse.models.printer import Printer, PrinterType
from apps.warehouse.models.warehouse import InboundWarehouseOrder

DEFAULT_PT = 10  # the first section (the heading) is a bit bigger
HEADING_PT = 12


def _spec(target: LabelTarget | str) -> DocumentSpec:
    """The document the label is printed for - its items feed the label."""
    try:
        return SPECS[DocumentTarget(LabelTarget(target).value)]
    except ValueError as e:
        raise NotFoundException(f"Unknown label target '{target}'") from e


def _page(page: LabelPageSchema) -> label_renderer.Page:
    return label_renderer.Page(
        width_mm=page.width_mm,
        height_mm=page.height_mm,
        dpi=page.dpi,
        margin_mm=page.margin_mm,
        align="center",
        barcode_height_mm=page.barcode_height_mm,
        valign=page.valign,
    )


def _defs(spec: DocumentSpec) -> dict[str, FieldDef]:
    """Attributes of a label by key: the item's, then the document's."""
    defs: dict[str, FieldDef] = {}
    for field in (
        *spec.item_columns,
        *spec.label_columns,
        DOCUMENT_CODE,
        *spec.header_fields,
        PRINTED_AT,
        LOGO,
    ):
        defs.setdefault(field.key, field)
    return defs


def _attr(key: str, **options: Any) -> LayoutFieldSchema:
    return LayoutFieldSchema(key=key, show_label=False, **options)


def _composite(separator: str, *keys: str) -> LayoutFieldSchema:
    return LayoutFieldSchema(
        show_label=False,
        separator=separator,
        parts=[LayoutPartSchema(key=k, show_label=False) for k in keys],
    )


def default_layout(target: LabelTarget | str) -> LabelLayoutSchema:
    top = _attr("product_name", bold=True)
    if LabelTarget(target) is LabelTarget.GOODS_RECEIPT:
        code, bottom = "product_code", _composite(" ", "amount", "unit")
    else:
        code = "delivery_code"
        bottom = _composite(" | ", "amount", "unit", "origin_country")
    return LabelLayoutSchema(
        page=LabelPageSchema(),
        sections=[
            LabelSectionSchema(columns=[[top]]),
            LabelSectionSchema(
                columns=[[_attr(code, barcode=True, barcode_text=True)]]
            ),
            LabelSectionSchema(columns=[[bottom]]),
        ],
    )


def _line_text(
    line: LayoutFieldSchema,
    values: dict[str, Any],
    defs: dict[str, FieldDef],
    currency: str | None,
) -> str:
    """The text of a line: the picked values (empty ones left out) chained by the separator."""
    chunks = []
    for leaf in line.leaves:
        if leaf.text:
            value = leaf.text
        else:
            value = format_value(values.get(leaf.key), defs[leaf.key].kind, currency)
        if value:
            caption = leaf.label if leaf.show_label and leaf.label else ""
            chunks.append(f"{caption} {value}".strip())
    text = line.separator.join(chunks)
    if text and line.is_composite and line.show_label and line.label:
        text = f"{line.label} {text}"
    return text


def _is_logo(line: LayoutFieldSchema) -> bool:
    return not line.is_composite and not line.text and line.key == LOGO_KEY


class LabelTemplateService:
    # -- storage

    @classmethod
    def _label(cls, label_id: int) -> LabelTemplate:
        try:
            return LabelTemplate.objects.select_related("printer").get(pk=label_id)
        except LabelTemplate.DoesNotExist:
            raise NotFoundException(f"Label {label_id} not found") from None

    @classmethod
    def _at_gate(cls, gate: LabelGate | str) -> LabelTemplate | None:
        return (
            LabelTemplate.objects.select_related("printer")
            .filter(gate=LabelGate(gate).value)
            .first()
        )

    @classmethod
    def get_layout(
        cls, target: LabelTarget, gate: LabelGate | None = None
    ) -> tuple[LabelLayoutSchema, bool]:
        """(layout of the label used at the gate - by default the gate of the target -,
        is the built-in default)"""
        _spec(target)
        saved = cls._at_gate(gate or LabelGate(target.value))
        if saved is None:
            return default_layout(target), True
        return LabelLayoutSchema.model_validate(saved.layout), False

    @classmethod
    def list_targets(cls) -> list[LabelTargetSchema]:
        return [LabelTargetSchema(target=t, label=t.label) for t in LabelTarget]

    @classmethod
    def list_gates(cls) -> list[LabelGateSchema]:
        used = {
            label.gate: label
            for label in LabelTemplate.objects.filter(gate__isnull=False)
        }
        return [
            LabelGateSchema(
                gate=gate,
                label=gate.label,
                target=gate.target,
                label_id=used[gate.value].pk if gate.value in used else None,
                label_name=used[gate.value].name if gate.value in used else None,
            )
            for gate in LabelGate
        ]

    @classmethod
    def _list_item(cls, label: LabelTemplate) -> LabelTemplateListItemSchema:
        return LabelTemplateListItemSchema(
            id=label.pk,
            name=label.name,
            target=LabelTarget(label.target),
            target_label=LabelTarget(label.target).label,
            gate=LabelGate(label.gate) if label.gate else None,
            gate_label=LabelGate(label.gate).label if label.gate else None,
            printer_code=label.printer.code if label.printer else None,
        )

    @classmethod
    def list_templates(cls) -> list[LabelTemplateListItemSchema]:
        return [
            cls._list_item(label)
            for label in LabelTemplate.objects.select_related("printer").order_by(
                "name"
            )
        ]

    @classmethod
    def get_template(cls, label_id: int) -> LabelTemplateSchema:
        label = cls._label(label_id)
        target = LabelTarget(label.target)
        return LabelTemplateSchema(
            **cls._list_item(label).model_dump(),
            layout=LabelLayoutSchema.model_validate(label.layout),
            catalog=LabelCatalogSchema(
                fields=[
                    CatalogFieldSchema(key=f.key, label=f.label)
                    for f in _defs(_spec(target)).values()
                ]
            ),
        )

    @staticmethod
    def _printer(code: str | None) -> Printer | None:
        if not code:
            return None
        printer = Printer.objects.filter(code=code).first()
        if printer is None:
            raise NotFoundException(f"Printer '{code}' not found")
        if printer.printer_type != PrinterType.ZEBRA:
            raise InvalidLabelLayoutError(
                f"Printer '{code}' is not a label (Zebra) printer"
            )
        return printer

    @staticmethod
    def _check_name(name: str, own_id: int | None = None) -> str:
        name = name.strip()
        if not name:
            raise InvalidLabelLayoutError("The label needs a name")
        taken = LabelTemplate.objects.filter(name__iexact=name)
        if own_id is not None:
            taken = taken.exclude(pk=own_id)
        if taken.exists():
            raise InvalidLabelLayoutError(f"A label named '{name}' already exists")
        return name

    @staticmethod
    def _check_gate(target: LabelTarget, gate: LabelGate | None) -> None:
        if gate is not None and gate.target != target:
            raise InvalidLabelLayoutError(
                f"The gate '{gate.label}' prints {gate.target.label}, "
                f"not {target.label}"
            )

    @classmethod
    def create_template(
        cls,
        name: str,
        target: LabelTarget,
        gate: LabelGate | None = None,
        printer_code: str | None = None,
        layout: LabelLayoutSchema | None = None,
    ) -> LabelTemplateSchema:
        _spec(target)
        name = cls._check_name(name)
        cls._check_gate(target, gate)
        layout = layout or default_layout(target)
        cls.validate(target, layout)
        printer = cls._printer(printer_code)
        with transaction.atomic():
            if gate:
                LabelTemplate.objects.filter(gate=gate.value).update(gate=None)
            label = LabelTemplate.objects.create(
                name=name,
                target=target.value,
                gate=gate.value if gate else None,
                printer=printer,
                layout=layout.model_dump(mode="json"),
            )
        return cls.get_template(label.pk)

    @classmethod
    def update_template(
        cls,
        label_id: int,
        name: str,
        gate: LabelGate | None,
        printer_code: str | None,
        layout: LabelLayoutSchema,
    ) -> LabelTemplateSchema:
        label = cls._label(label_id)
        target = LabelTarget(label.target)
        name = cls._check_name(name, label.pk)
        cls._check_gate(target, gate)
        cls.validate(target, layout)
        printer = cls._printer(printer_code)
        with transaction.atomic():
            # one label per gate: choosing a gate takes it from its previous label
            if gate:
                LabelTemplate.objects.filter(gate=gate.value).exclude(
                    pk=label.pk
                ).update(gate=None)
            label.name = name
            label.gate = gate.value if gate else None
            label.printer = printer
            label.layout = layout.model_dump(mode="json")
            label.save()
        return cls.get_template(label.pk)

    @classmethod
    def delete_template(cls, label_id: int) -> None:
        """The gate of a deleted label prints the built-in default layout again."""
        cls._label(label_id).delete()

    @staticmethod
    def validate(target: LabelTarget, layout: LabelLayoutSchema) -> None:
        """Every picked attribute (also inside a composite) must exist for the label."""
        known = _defs(_spec(target))
        for name, line in layout.lines:
            unknown = [
                leaf.key for leaf in line.leaves if leaf.key and leaf.key not in known
            ]
            if unknown:
                raise InvalidLabelLayoutError(
                    f"Unknown attribute(s) in '{name}': {', '.join(unknown)}"
                )
        page = layout.page
        margin = 2 * page.margin_mm
        if margin >= page.width_mm or margin >= page.height_mm:
            raise InvalidLabelLayoutError("The margins leave no room on the label")

    # -- records

    @classmethod
    def list_records(
        cls, target: LabelTarget, q: str | None = None
    ) -> list[DocumentRecordSchema]:
        return _spec(target).list_records(q)

    @classmethod
    def list_items(cls, target: LabelTarget, record_code: str) -> list[LabelItemSchema]:
        return [
            LabelItemSchema(
                index=item["index"],
                label=" - ".join(
                    str(v) for v in (item["product_code"], item["product_name"]) if v
                ),
            )
            for item in _spec(target).build_for_labels(record_code).items
        ]

    # -- rendering

    @classmethod
    def render_label(
        cls,
        target: LabelTarget,
        record_code: str,
        item_index: int,
        layout: LabelLayoutSchema | None = None,
        gate: LabelGate | None = None,
    ) -> Label:
        """The label of one item of a record; `layout` None => the saved (or default) one
        - of the `gate`, by default the one of the target."""
        spec = _spec(target)
        if layout is None:
            layout, _ = cls.get_layout(target, gate)
        else:
            cls.validate(target, layout)
        data = spec.build_for_labels(record_code)
        item = next((i for i in data.items if i["index"] == item_index), None)
        if item is None:
            raise NotFoundException(f"Item {item_index} not found in '{record_code}'")
        values = {
            **data.header,
            "code": data.code,
            **item,
            "printed_at": timezone.now(),
        }
        defs = _defs(spec)
        logo = None

        def text_line(
            first: bool, line: LayoutFieldSchema, single: bool, align: SectionAlign
        ) -> TextLine | None:
            nonlocal logo
            pt = line.font_size or (HEADING_PT if first else DEFAULT_PT)
            line_align: Align = "left" if align == "between" else align
            if _is_logo(line):
                logo = logo or settings_service.get_logo_image()
                return TextLine(
                    text="", pt=pt, kind="logo", image=logo, align=line_align
                )
            text = _line_text(line, values, defs, data.currency)
            if not text:
                return None
            is_barcode = single and line.barcode
            if is_barcode:
                # the barcode carries the bare value, never a caption
                text = _line_text(
                    line.model_copy(update={"show_label": False}), values, defs, None
                )
            return TextLine(
                text=text,
                pt=pt,
                bold=line.bold,
                kind="barcode" if is_barcode else "text",
                barcode_text=line.barcode_text,
                align=line_align,
            )

        lines: list[TextLine | label_renderer.Columns] = []
        for index, section in enumerate(layout.sections):
            single = len(section.columns) == 1
            built = [
                [
                    line
                    for line in (
                        text_line(index == 0, source, single, section.align)
                        for source in column
                    )
                    if line
                ]
                for column in section.columns
            ]
            if single:
                lines.extend(built[0])
            elif any(built):
                lines.append(
                    label_renderer.Columns(built[0], built[1], align=section.align)
                )
        label = label_renderer.layout(_page(layout.page), lines)
        if not lines:
            label.warnings.append("Štítek je prázdný.")
        return label

    @classmethod
    def render_preview(
        cls,
        target: LabelTarget,
        record_code: str,
        item_index: int,
        layout: LabelLayoutSchema | None = None,
    ) -> LabelPreviewSchema:
        label = cls.render_label(target, record_code, item_index, layout)
        return LabelPreviewSchema(
            svg=label_renderer.to_svg(label),
            zpl=label_renderer.to_zpl(label),
            width_dots=label.width,
            height_dots=label.height,
            warnings=label.warnings,
        )

    @classmethod
    def render_zpl(cls, target: LabelTarget, record_code: str, item_index: int) -> str:
        """ZPL of the saved layout over an item - what the printing flow sends."""
        return label_renderer.to_zpl(cls.render_label(target, record_code, item_index))

    @classmethod
    def barcode_zpl(cls, barcode: str, text: str = "") -> str:
        """ZPL of a plain barcode label (text above, barcode with its value below).

        Sized and laid out by the saved label of goods receipts (the physical label stock
        is the same for all of them), so the printer is never told a different size
        than the one set in the label editor."""
        layout, _ = cls.get_layout(LabelTarget.GOODS_RECEIPT)
        text_lines = [
            line
            for section in layout.sections
            for column in section.columns
            for line in column
            if not line.barcode
        ]
        barcodes = [
            (section, line)
            for section in layout.sections
            for column in section.columns
            for line in column
            if line.barcode
        ]
        top = text_lines[0] if text_lines else None
        section, middle = barcodes[0] if barcodes else (None, None)
        align = section.align if section and section.align != "between" else "left"
        lines = []
        if text:
            lines.append(
                TextLine(
                    text=text,
                    pt=(top and top.font_size) or HEADING_PT,
                    bold=top.bold if top else True,
                    align=align if section else None,
                )
            )
        lines.append(
            TextLine(
                text=barcode,
                pt=(middle and middle.font_size) or DEFAULT_PT,
                kind="barcode",
                barcode_text=True,
                align=align if section else None,
            )
        )
        return label_renderer.to_zpl(label_renderer.layout(_page(layout.page), lines))

    @staticmethod
    def _resolve_gate(gate: LabelGate, record_code: str) -> LabelGate:
        """Receipts of a production request print at their own gate."""
        if (
            gate is LabelGate.GOODS_RECEIPT
            and InboundWarehouseOrder.objects.filter(
                code=record_code, manufacturing_order__isnull=False
            ).exists()
        ):
            return LabelGate.PRODUCTION_RECEIPT
        return gate

    @classmethod
    def print_at_gate(
        cls,
        user: User,
        gate: str | None,
        record_code: str | None,
        item_id: int | None,
        printer_code: str | None = None,
        options: PrintOptionsSchema | None = None,
        *,
        run_async: bool = True,
    ) -> PrintJobResultSchema:
        """Prints the label of a gate over an order item of a record.

        The label (the built-in default when the gate has none) and its printer are the
        ones configured for the gate; an explicit `printer_code` wins, a label without
        a printer goes to the default label printer of the user."""
        if not gate or not record_code or item_id is None:
            raise ApiBaseException(
                "Printing at a gate needs the gate, the record and the item",
                http_status=400,
            )
        try:
            gate_enum = LabelGate(gate)
        except ValueError:
            raise NotFoundException(f"Unknown label gate '{gate}'") from None
        gate_enum = cls._resolve_gate(gate_enum, record_code)
        label = cls._at_gate(gate_enum)
        data = _spec(gate_enum.target).build_for_labels(record_code)
        item = next((i for i in data.items if i.get("item_id") == item_id), None)
        if item is None:
            raise NotFoundException(f"Item {item_id} not found in '{record_code}'")
        zpl = label_renderer.to_zpl(
            cls.render_label(
                gate_enum.target, record_code, item["index"], gate=gate_enum
            )
        )
        printer = printing_service.resolve_printer(
            user,
            PrinterType.ZEBRA,
            printer_code or (label.printer.code if label and label.printer else None),
        )
        return printing_service.submit(
            printer,
            ZplJob(zpl, name=f"{gate_enum.value}-label"),
            options,
            run_async=run_async,
        )

    @classmethod
    def test_print(
        cls,
        user: User,
        target: LabelTarget,
        record_code: str,
        item_index: int,
        layout: LabelLayoutSchema | None = None,
        printer_code: str | None = None,
    ) -> PrintJobResultSchema:
        """Prints the label as seen in the editor (the draft `layout`) once, right away."""
        printer = printing_service.resolve_printer(
            user, PrinterType.ZEBRA, printer_code
        )
        zpl = label_renderer.to_zpl(
            cls.render_label(target, record_code, item_index, layout)
        )
        return printing_service.submit(
            printer,
            ZplJob(zpl, name=f"{target}-label"),
            PrintOptionsSchema(copies=1),
            run_async=False,
        )


label_template_service = LabelTemplateService()
