"""Customisable label layouts: storage, validation and rendering over a real item.

A label has three sections (text / main section with optional barcodes / text), each with any number of lines, picked from the
same attributes as the printed documents. The drawing itself is `label_renderer`; this
service only decides what is on each line. The saved layout is also what the printing
flow renders to ZPL (`render_zpl`), so the editor preview and the printed label match.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import User
from django.utils import timezone

from apps.warehouse.core.exceptions import (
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
    LabelPreviewSchema,
    LabelTargetSchema,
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
from apps.warehouse.core.services.label_renderer import Label, TextLine
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.services.printing.backends import ZplJob
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.label_template import LabelTarget, LabelTemplate
from apps.warehouse.models.printer import PrinterType

DEFAULT_PT = {"top": 12, "middle": 10, "bottom": 10}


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
        align=page.align,
        barcode_height_mm=page.barcode_height_mm,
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
        top=[top],
        middle=[_attr(code, barcode=True, barcode_text=True)],
        bottom=[bottom],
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
    def get_layout(cls, target: LabelTarget) -> tuple[LabelLayoutSchema, bool]:
        """(layout, is the built-in default)"""
        _spec(target)
        saved = LabelTemplate.objects.filter(target=target).first()
        if saved is None:
            return default_layout(target), True
        return LabelLayoutSchema.model_validate(saved.layout), False

    @classmethod
    def list_targets(cls) -> list[LabelTargetSchema]:
        customised = set(LabelTemplate.objects.values_list("target", flat=True))
        return [
            LabelTargetSchema(
                target=target,
                label=target.label,
                is_default=target.value not in customised,
            )
            for target in LabelTarget
        ]

    @classmethod
    def get_template(cls, target: LabelTarget) -> LabelTemplateSchema:
        layout, is_default = cls.get_layout(target)
        return LabelTemplateSchema(
            target=target,
            label=LabelTarget(target).label,
            layout=layout,
            is_default=is_default,
            catalog=LabelCatalogSchema(
                fields=[
                    CatalogFieldSchema(key=f.key, label=f.label)
                    for f in _defs(_spec(target)).values()
                ]
            ),
        )

    @classmethod
    def save_template(
        cls, target: LabelTarget, layout: LabelLayoutSchema
    ) -> LabelTemplateSchema:
        cls.validate(target, layout)
        LabelTemplate.objects.update_or_create(
            target=target, defaults={"layout": layout.model_dump(mode="json")}
        )
        return cls.get_template(target)

    @classmethod
    def reset_template(cls, target: LabelTarget) -> LabelTemplateSchema:
        _spec(target)
        LabelTemplate.objects.filter(target=target).delete()
        return cls.get_template(target)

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
    ) -> Label:
        """The label of one item of a record; `layout` None => the saved (or default) one."""
        spec = _spec(target)
        if layout is None:
            layout, _ = cls.get_layout(target)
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
        lines = []
        logo = None
        for name, line in layout.lines:
            if _is_logo(line):
                logo = logo or settings_service.get_logo_image()
                lines.append(
                    TextLine(
                        text="",
                        pt=line.font_size or DEFAULT_PT[name],
                        kind="logo",
                        image=logo,
                    )
                )
                continue
            text = _line_text(line, values, defs, data.currency)
            if not text:
                continue
            is_barcode = name == "middle" and line.barcode
            if is_barcode:
                # the barcode carries the bare value, never a caption
                text = _line_text(
                    line.model_copy(update={"show_label": False}), values, defs, None
                )
            lines.append(
                TextLine(
                    text=text,
                    pt=line.font_size or DEFAULT_PT[name],
                    bold=line.bold,
                    kind="barcode" if is_barcode else "text",
                    barcode_text=line.barcode_text,
                )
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
        top = layout.top[0] if layout.top else None
        middle = layout.middle[0] if layout.middle else None
        lines = []
        if text:
            lines.append(
                TextLine(
                    text=text,
                    pt=(top and top.font_size) or DEFAULT_PT["top"],
                    bold=top.bold if top else True,
                )
            )
        lines.append(
            TextLine(
                text=barcode,
                pt=(middle and middle.font_size) or DEFAULT_PT["middle"],
                kind="barcode",
                barcode_text=True,
            )
        )
        return label_renderer.to_zpl(label_renderer.layout(_page(layout.page), lines))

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
