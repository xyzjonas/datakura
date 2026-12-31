"""Customisable layouts of the printed documents: storage, validation and rendering.

There is a single base template (`templates/documents/layout.html`) with fixed slots -
header, supplier, customer, items table and footer. A saved layout only chooses
what is printed inside them (which attributes, in which order, with which captions).
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.template.defaultfilters import floatformat
from django.template.loader import render_to_string
from django.utils import dateformat, timezone
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

from apps.warehouse.core.exceptions import (
    InvalidDocumentLayoutError,
    InvalidTemplateArchiveError,
    NotFoundException,
)
from apps.warehouse.core.schemas.document_templates import (
    CatalogFieldSchema,
    DocumentCatalogSchema,
    DocumentLayoutSchema,
    DocumentPageSettingsSchema,
    DocumentRecordSchema,
    DocumentTargetSchema,
    DocumentTemplateSchema,
    FooterBlockSchema,
    HeaderBlockSchema,
    ItemsBlockSchema,
    LayoutFieldSchema,
    LayoutPartSchema,
    OrderHeaderBlockSchema,
    PaginationSchema,
    PartyBlockSchema,
    ReportBlockSchema,
    SignatureBlockSchema,
    TextBlockSchema,
    WhenWhereBlockSchema,
)
from apps.warehouse.core.services import barcode_svg, document_fonts
from apps.warehouse.core.services.document_data import (
    SPECS,
    DocumentData,
    DocumentSpec,
    FieldDef,
    TEXT_PLACEHOLDERS,
    Kind,
    order_summary,
)
from apps.warehouse.core.services.pdf import free_space_below, print_html_to_pdf
from apps.warehouse.models.document_template import DocumentTarget, DocumentTemplate

LAYOUT_TEMPLATE = "documents/layout.html"
DATE_FORMAT = "d. m. Y"
RIGHT_ALIGNED = {Kind.QUANTITY, Kind.MONEY, Kind.PERCENT}
LOGO_KEY = "logo"
FOOTER_CSS_CLASS = "footer"
FOOTER_GAP_TOLERANCE = 2  # px kept free so rounding never opens a new page

# basic inline formatting of the footer (the text is escaped first, so no HTML gets in)
_MARKUP = (
    (re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", re.DOTALL), "strong"),
    (re.compile(r"__(?=\S)(.+?)(?<=\S)__", re.DOTALL), "u"),
    (re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])", re.DOTALL), "em"),
)


def render_inline_markup(text: str) -> SafeString:
    """**bold**, *italic* and __underline__ -> HTML; anything else is plain escaped text."""
    html: str = escape(text)
    for pattern, tag in _MARKUP:
        html = pattern.sub(rf"<{tag}>\1</{tag}>", html)
    return mark_safe(html)  # noqa: S308 - escaped above, only our own tags are added


def _party_heading(text: str) -> dict[str, Any]:
    """The heading of a party block is its first row: a muted bold static text."""
    return {
        "text": text,
        "show_label": False,
        "muted": True,
        "bold": True,
        "font_size": 12,
    }


def _party_fields(title: str) -> list[LayoutFieldSchema]:
    return [
        LayoutFieldSchema.model_validate(_party_heading(title)),
        LayoutFieldSchema(key="name", show_label=False, bold=True, font_size=13),
        LayoutFieldSchema(key="address", show_label=False),
        LayoutFieldSchema(key="identification", label="IČO:"),
        LayoutFieldSchema(key="tax_identification", label="DIČ:"),
    ]


def _caption(spec: DocumentSpec, block: str, key: str) -> str:
    return spec.fields_of(block)[key].label


def _with_default_labels(
    spec: DocumentSpec, block: str, keys: list[str]
) -> list[LayoutFieldSchema]:
    return [LayoutFieldSchema(key=k, label=_caption(spec, block, k)) for k in keys]


_DEFAULTS: dict[DocumentTarget, dict[str, Any]] = {
    DocumentTarget.OUTBOUND_INVOICE: {
        "title": "Daňový doklad",
        "title_multi": "Souhrnný daňový doklad",
        "order_header": ["order_code"],
        "order_header_align": "between",
        "header": ["issued_date", "due_date", "taxable_supply_date", "payment_method"],
        "items": [
            "product_code",
            "product_name",
            "amount",
            "unit_price",
            "total_price",
        ],
        "summaries": ["total_amount"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
    DocumentTarget.CREDIT_NOTE_ISSUED: {
        "title": "Dobropis",
        "header": [
            "confirmed_date",
            "order_code",
            "invoice_code",
            "external_code",
            "reason",
        ],
        "items": [
            "product_code",
            "product_name",
            "amount",
            "unit_price",
            "tax_rate",
            "total_price",
        ],
        "summaries": ["total_amount", "total_amount_with_tax"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
    DocumentTarget.CREDIT_NOTE_RECEIVED: {
        "title": "Přijatý dobropis",
        "header": [
            "confirmed_date",
            "order_code",
            "invoice_code",
            "external_code",
            "reason",
        ],
        "items": [
            "product_code",
            "product_name",
            "amount",
            "unit_price",
            "tax_rate",
            "total_price",
        ],
        "summaries": ["total_amount", "total_amount_with_tax"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
    DocumentTarget.OUTBOUND_ORDER: {
        "title": "Objednávka",
        "header": ["created", "requested_delivery_date", "external_code"],
        "items": ["product_code", "product_name", "amount", "unit"],
        "summaries": ["items_count"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
    DocumentTarget.DELIVERY_NOTE: {
        "title": "Dodací list",
        "header": ["created", "requested_delivery_date", "external_code"],
        "items": ["product_code", "product_name", "amount", "unit"],
        "summaries": ["items_count"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
    DocumentTarget.OFFER: {
        "title": "Nabídka",
        "header": ["created", "requested_delivery_date", "contact"],
        "items": [
            "product_code",
            "product_name",
            "amount",
            "unit_price",
            "total_price",
        ],
        "summaries": ["total_amount"],
        "supplier": "Dodavatel",
        "customer": "Zákazník",
    },
    DocumentTarget.ISSUE_NOTE: {
        "title": "Výdejka",
        "header": ["order_code", "created"],
        "items": ["index", "product_code", "product_name", "amount", "unit"],
        "summaries": ["items_count"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
    DocumentTarget.GOODS_RECEIPT: {
        "title": "Příjemka",
        "header": ["order_code", "created"],
        "items": [
            "index",
            "product_code",
            "product_name",
            "amount",
            "unit",
            "total_price",
        ],
        "summaries": ["total_amount"],
        "supplier": "Dodavatel",
        "customer": "Odběratel",
    },
}


# static texts of the report documents by language
_REPORT_DEFAULTS = {
    "cs": {
        "title": "Rozměrový protokol",
        "customer": "Odběratel",
        "supplier": "Dodavatel",
        "identification": "IČO:",
        "tax_identification": "DIČ:",
    },
    "en": {
        "title": "Dimensional report",
        "customer": "Customer",
        "supplier": "Supplier",
        "identification": "Reg. no.:",
        "tax_identification": "VAT no.:",
    },
}


def _report_party_fields(texts: dict[str, str], title: str) -> list[LayoutFieldSchema]:
    fields = _party_fields(title)
    fields[3].label = texts["identification"]
    fields[4].label = texts["tax_identification"]
    return fields


def _default_report_layout(
    spec: DocumentSpec, with_items: bool = True
) -> DocumentLayoutSchema:
    texts = _REPORT_DEFAULTS[spec.lang]
    return DocumentLayoutSchema(
        header=HeaderBlockSchema(
            title=texts["title"],
            left=[
                LayoutFieldSchema(
                    key="code", show_label=False, bold=True, font_size=15
                ),
                LayoutFieldSchema(key="code", show_label=False, barcode=True),
            ],
            right=[
                ref.model_copy(update={"bold": True})
                for ref in _with_default_labels(spec, "header", ["outbound_order_code"])
            ],
        ),
        # the customer of the related customer order only
        supplier=PartyBlockSchema(
            enabled=False, fields=_report_party_fields(texts, texts["supplier"])
        ),
        customer=PartyBlockSchema(
            fields=_report_party_fields(texts, texts["customer"])
        ),
        items=ItemsBlockSchema(enabled=False),
        when_where=WhenWhereBlockSchema(enabled=True),
        report=ReportBlockSchema(
            left=_with_default_labels(
                spec, "report", ["product_code", "product_name", "order_external_code"]
            ),
            right=_with_default_labels(
                spec, "report", ["part_number", "material", "surface"]
            ),
        )
        if with_items
        else ReportBlockSchema(),
        signature=SignatureBlockSchema(enabled=True),
    )


_CONFORMITY_DEFAULTS = {
    "cs": {
        "title": "Prohlášení o shodě",
        "text_top": (
            "Prohlašujeme, že výrobky vyrobené na základě výrobního požadavku "
            "odpovídají požadavkům zákaznické objednávky a příslušné technické "
            "dokumentaci.\n\nVýrobky byly vydány na základě: {{issue_notes}}."
        ),
        "text_bottom": "Toto prohlášení bylo vystaveno na výhradní odpovědnost výrobce.",
    },
    "en": {
        "title": "Declaration of conformity",
        "text_top": (
            "We declare that the products manufactured under the manufacturing "
            "order comply with the requirements of the customer order and the "
            "applicable technical documentation.\n\nThe products were issued under: "
            "{{issue_notes}}."
        ),
        "text_bottom": "This declaration is issued under the sole responsibility of the manufacturer.",
    },
}


def _default_conformity_layout(spec: DocumentSpec) -> DocumentLayoutSchema:
    d = _CONFORMITY_DEFAULTS[spec.lang]
    layout = _default_report_layout(spec, with_items=False)
    layout.header.title = d["title"]
    layout.text_top = TextBlockSchema(enabled=True, text=d["text_top"])
    layout.text_bottom = TextBlockSchema(enabled=True, text=d["text_bottom"])
    return layout


def default_layout(target: DocumentTarget) -> DocumentLayoutSchema:
    spec = _spec(target)
    if spec.is_report:
        return _default_report_layout(spec)
    if spec.has_text_blocks:
        return _default_conformity_layout(spec)
    d = _DEFAULTS[spec.target]
    return DocumentLayoutSchema(
        header=HeaderBlockSchema(
            title=d["title"],
            title_multi=d.get("title_multi", ""),
            left=[
                LayoutFieldSchema(
                    key="code", show_label=False, bold=True, font_size=15
                ),
                LayoutFieldSchema(key="code", show_label=False, barcode=True),
            ],
            right=[
                ref.model_copy(update={"bold": True})
                for ref in _with_default_labels(spec, "header", d["header"])
            ],
        ),
        supplier=PartyBlockSchema(fields=_party_fields(d["supplier"])),
        customer=PartyBlockSchema(fields=_party_fields(d["customer"])),
        items=ItemsBlockSchema(
            columns=_with_default_labels(spec, "items", d["items"]),
            summaries=_with_default_labels(spec, "summaries", d["summaries"]),
            order_header=OrderHeaderBlockSchema(
                enabled=bool(d.get("order_header")),
                align=d.get("order_header_align", "left"),
                fields=_with_default_labels(
                    spec, "order_header", d.get("order_header", [])
                ),
            ),
            tax_summary=spec.has_tax_summary,
        ),
        footer=FooterBlockSchema(),
        pagination=PaginationSchema(),
    )


def _migrate_field(field: dict[str, Any]) -> dict[str, Any]:
    """Composites used to list attribute keys and carry one barcode flag."""
    parts = field.get("parts")
    if parts and isinstance(parts[0], str):
        barcode = field.get("barcode", False)
        field = {
            **field,
            "barcode": False,
            "parts": [
                {"key": key, "show_label": False, "barcode": barcode} for key in parts
            ],
        }
    return field


_LOGO_ALIGN_SECTION = {"left": "left", "center": "middle", "right": "right"}


def _migrate_logo_block(raw: dict[str, Any]) -> dict[str, Any]:
    """The logo used to be a block above the header, now it is an attribute."""
    legacy = raw.pop("logo", None)
    if not isinstance(legacy, dict) or not legacy.get("image"):
        return raw
    raw["page"] = {**(raw.get("page") or {}), "logo": legacy["image"]}
    if legacy.get("enabled"):
        header = dict(raw.get("header") or {})
        section = _LOGO_ALIGN_SECTION.get(legacy.get("align", "left"), "left")
        header[section] = [
            {"key": LOGO_KEY, "show_label": False},
            *header.get(section, []),
        ]
        raw["header"] = header
    return raw


def _migrate_saved_layout(raw: dict[str, Any]) -> dict[str, Any]:
    """Layouts saved by earlier versions: header without sections, string-part composites."""
    raw = _migrate_logo_block(dict(raw))
    header = raw.get("header")
    if isinstance(header, dict):
        header = dict(header)
        if "fields" in header:
            legacy = header.pop("fields")
            show_barcode = header.pop("show_barcode", True)
            header.setdefault("right", legacy)
            header.setdefault(
                "left",
                [
                    {"key": "code", "show_label": False},
                    *(
                        [{"key": "code", "show_label": False, "barcode": True}]
                        if show_barcode
                        else []
                    ),
                ],
            )
        for section in ("left", "middle", "right"):
            header[section] = [_migrate_field(f) for f in header.get(section, [])]
        raw["header"] = header
    for block in ("supplier", "customer"):
        if isinstance(raw.get(block), dict):
            party = dict(raw[block])
            title = party.pop("title", "")  # became the first row
            fields = [_migrate_field(f) for f in party.get("fields", [])]
            if isinstance(title, str) and title.strip():
                fields = [_party_heading(title), *fields]
            raw[block] = {**party, "fields": fields}
    items = raw.get("items")
    if isinstance(items, dict):
        raw["items"] = {
            **items,
            **{
                name: [_migrate_field(f) for f in items.get(name, [])]
                for name in ("columns", "summaries")
            },
        }
    return raw


def _spec(target: DocumentTarget | str) -> DocumentSpec:
    try:
        return SPECS[DocumentTarget(target)]
    except (KeyError, ValueError) as e:
        raise NotFoundException(f"Unknown document target '{target}'") from e


def _catalog(fields: list[FieldDef]) -> list[CatalogFieldSchema]:
    return [
        CatalogFieldSchema(key=f.key, label=f.label, is_qr=f.kind is Kind.QR)
        for f in fields
    ]


# --- value formatting --------------------------------------------------------------


def format_value(value: Any, kind: Kind, currency: str | None = None) -> str:
    if value is None or value == "":
        return ""
    if kind in (Kind.DATE, Kind.DATETIME) and isinstance(value, (date, datetime)):
        # dates only - the time of the day is never printed
        if isinstance(value, datetime) and timezone.is_aware(value):
            value = timezone.localtime(value)
        return dateformat.format(value, DATE_FORMAT)
    if kind is Kind.QUANTITY:
        # no trailing zeros: 3.5000 -> 3.5
        number = Decimal(str(value)).normalize()
        return floatformat(number, min(4, max(0, -number.as_tuple().exponent)))  # type: ignore[operator]
    if kind is Kind.PERCENT:
        number = Decimal(str(value)).normalize()
        return f"{floatformat(number, max(0, -number.as_tuple().exponent))} %"  # type: ignore[operator]
    if kind is Kind.MONEY:
        text = floatformat(value, 2)
        return f"{text} {currency}" if currency else text
    return str(value)


def _leaf_text(
    leaf: LayoutPartSchema,
    defs: dict[str, FieldDef],
    values: dict[str, Any],
    currency: str | None,
) -> str:
    if leaf.text:
        return leaf.text
    return format_value(values.get(leaf.key), defs[leaf.key].kind, currency)


def _style(ref: LayoutPartSchema | LayoutFieldSchema) -> dict[str, Any]:
    return {"size": ref.font_size, "bold": ref.bold, "muted": ref.muted}


def _value(
    ref: LayoutFieldSchema,
    defs: dict[str, FieldDef],
    values: dict[str, Any],
    currency: str | None,
) -> dict[str, Any] | None:
    """The printable value of an attribute (or composite); None when all is empty."""
    parts = []
    for leaf in ref.leaves:
        text = _leaf_text(leaf, defs, values, currency)
        if text:
            is_logo = not leaf.text and (
                leaf.key == LOGO_KEY or defs[leaf.key].kind is Kind.QR
            )
            is_qr = is_logo and defs[leaf.key].kind is Kind.QR
            # a text that cannot be a barcode is printed as text (never a logo)
            barcode = (
                barcode_svg.to_data_uri(text) if leaf.barcode and not is_logo else None
            )
            parts.append(
                {
                    # a single item's caption is printed by the row, not by the part
                    "label": leaf.label if ref.is_composite and leaf.show_label else "",
                    "text": "" if is_logo else text,
                    "image": text if is_logo else None,
                    "qr": is_qr,
                    "qr_size": leaf.qr_size if is_qr else None,
                    "barcode": barcode,
                    "barcode_text": barcode is not None and leaf.barcode_text,
                    **_style(leaf),
                }
            )
    if not parts:
        return None
    return {
        "parts": parts,
        "direction": ref.direction,
        "separator": ref.separator,
        "right": _is_right_aligned(ref, defs),
        **(_style(ref) if ref.is_composite else {}),
    }


def _is_right_aligned(ref: LayoutFieldSchema, defs: dict[str, FieldDef]) -> bool:
    return all(
        not leaf.text and defs[leaf.key].kind in RIGHT_ALIGNED for leaf in ref.leaves
    )


_ORIGIN_KEYS = {"origin_country", "origin_country_name"}


def _without_origin(
    columns: list[LayoutFieldSchema],
) -> list[LayoutFieldSchema]:
    """Columns without the origin country (composites lose just that part).

    The table needs 1+ column: when nothing else is left, the columns stay as they are.
    """
    kept = []
    for column in columns:
        if column.parts:
            parts = [p for p in column.parts if p.key not in _ORIGIN_KEYS]
            if parts:
                kept.append(column.model_copy(update={"parts": parts}))
        elif column.key not in _ORIGIN_KEYS:
            kept.append(column)
    return kept or columns


_TAX_SUMMARY_CAPTIONS = {
    "cs": ("Sazba", "Základ", "DPH", "Celkem"),
    "en": ("Tax rate", "Base", "VAT", "Total"),
}


def _tax_summary(data: DocumentData, currency: str | None) -> dict[str, Any] | None:
    """Captions and formatted rows of the VAT recap; the last row is the total."""
    if not data.tax_summary:
        return None
    captions = _TAX_SUMMARY_CAPTIONS.get(data.lang, _TAX_SUMMARY_CAPTIONS["cs"])
    rows = [
        [
            format_value(r["tax_rate"], Kind.PERCENT) or captions[3],
            *(
                format_value(r[k], Kind.MONEY, currency)
                for k in ("base", "tax", "total")
            ),
        ]
        for r in data.tax_summary
    ]
    return {"captions": captions, "rows": rows}


def _caption_of(ref: LayoutFieldSchema) -> str:
    return ref.label if ref.show_label else ""


def _rows(
    refs: list[LayoutFieldSchema],
    defs: dict[str, FieldDef],
    values: dict[str, Any],
    currency: str | None,
) -> list[dict[str, Any]]:
    """Captioned values of the attributes that are filled in."""
    rows = []
    for ref in refs:
        value = _value(ref, defs, values, currency)
        if value:
            rows.append(
                {
                    "label": _caption_of(ref),
                    "value": value,
                    "underline": ref.underline,
                    "margin_bottom": ref.margin_bottom,
                }
            )
    return rows


def _sections(
    refs: tuple[list[LayoutFieldSchema], ...],
    defs: dict[str, FieldDef],
    values: dict[str, Any],
    currency: str | None,
) -> dict[str, list[dict[str, Any]]]:
    """Left / middle / right sections of captioned values (header, report attributes)."""
    return {
        name: _rows(section, defs, values, currency)
        for name, section in zip(("left", "middle", "right"), refs, strict=True)
    }


def _when_where(block: WhenWhereBlockSchema) -> dict[str, str] | None:
    """ "<place>, <date of the print>" with the alignment of the line."""
    if not block.enabled:
        return None
    today = format_value(timezone.now(), Kind.DATE)
    place = block.place.strip()
    return {"text": f"{place}, {today}" if place else today, "align": block.align}


def _report(
    spec: DocumentSpec,
    layout: DocumentLayoutSchema,
    data: DocumentData,
    printed: dict[str, Any],
) -> dict[str, Any]:
    """Title, one section per item (attributes + the inspection table as it was
    entered) and the signature, which comes after the last section."""
    defs = spec.fields_of("report")
    block = layout.report
    items = []
    for item in data.report_items:
        sections = _sections(
            (block.left, block.middle, block.right),
            defs,
            {**item, **printed},
            None,
        )
        inspection = item.get("inspection")
        items.append(
            {
                "has_middle": bool(sections["middle"]),
                "sections": [
                    {"name": name, "rows": rows} for name, rows in sections.items()
                ],
                "table": {
                    "columns": inspection["columns"],
                    # numbered from 1; an empty cell stays empty
                    "rows": [
                        [position, *("" if c is None else c for c in row)]
                        for position, row in enumerate(inspection["rows"], start=1)
                    ],
                }
                if inspection
                else None,
            }
        )
    return {
        "title": _title(layout.header, data),
        "items": items,
        "signature": _signature(layout),
    }


_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


_ISSUE_NOTE_WORDING = {
    "cs": ("DL č. ", "ze dne"),
    "en": ("DN no. ", "dated"),
}


def _issue_notes_text(data: DocumentData) -> str:
    """`DL č. V1 ze dne 1. 2. 2026, DL č. V2 ...` of the (code, closure date) pairs."""
    prefix, dated = _ISSUE_NOTE_WORDING.get(data.lang, _ISSUE_NOTE_WORDING["cs"])
    parts = []
    for code, closed in data.text_values.get("issue_notes") or []:
        text = f"{prefix}{code}"
        if closed:
            text += f" {dated} {format_value(closed, Kind.DATE)}"
        parts.append(text)
    return ", ".join(parts)


_SHIPPING_TITLES = {
    "cs": {"address": "Adresa doručení", "contact": "Kontakt"},
    "en": {"address": "Delivery address", "contact": "Contact"},
}


def _shipping_footer(data: DocumentData) -> list[dict[str, Any]] | None:
    """Ship-to columns of the delivery note footer (only the non-empty ones)."""
    if not data.shipping_footer:
        return None
    titles = _SHIPPING_TITLES.get(data.lang, _SHIPPING_TITLES["cs"])
    columns = [
        {"title": titles[key], "lines": data.shipping_footer[key]}
        for key in ("address", "contact")
        if data.shipping_footer.get(key)
    ]
    return columns or None


def _text_block(block: TextBlockSchema, data: DocumentData) -> SafeString | None:
    """Formatted text with `{{placeholders}}` replaced by the escaped record values
    (empty when the record has none, unknown placeholders stay as typed)."""
    text = block.text.strip()
    if not block.enabled or not text:
        return None
    values = {
        "issue_notes": escape(_issue_notes_text(data)),
    }
    html = _PLACEHOLDER_RE.sub(
        lambda m: values.get(m.group(1), m.group(0)), str(render_inline_markup(text))
    )
    return mark_safe(html)  # noqa: S308 - the text and the values are escaped


def _signature(layout: DocumentLayoutSchema) -> dict[str, Any] | None:
    signature = layout.signature
    image = layout.page.signature
    if signature.enabled and (image or signature.signee.strip()):
        return {"image": image, "signee": signature.signee.strip()}
    return None


def _conformity(layout: DocumentLayoutSchema, data: DocumentData) -> dict[str, Any]:
    """Title, the text blocks around the signature."""
    return {
        "title": _title(layout.header, data),
        "top": _text_block(layout.text_top, data),
        "top_align": layout.text_top.align,
        "signature": _signature(layout),
        "bottom": _text_block(layout.text_bottom, data),
        "bottom_align": layout.text_bottom.align,
    }


def _order_codes(data: DocumentData) -> list[str]:
    """Distinct non-empty order codes of the items, in order of first appearance."""
    return list(
        dict.fromkeys(i["order_code"] for i in data.items if i.get("order_code"))
    )


def _title(header: HeaderBlockSchema, data: DocumentData) -> str:
    """The title for several orders when the items span 2+ of them (and it is set)."""
    title = header.title
    if header.title_multi and len(_order_codes(data)) > 1:
        title = header.title_multi
    if header.show_code_in_title and data.code:
        return f"{title} {data.code}".strip()
    return title


def _item_groups(
    spec: DocumentSpec,
    layout: DocumentLayoutSchema,
    data: DocumentData,
    item_row: Callable[[dict[str, Any]], list[dict[str, Any]]],
    printed: dict[str, Any],
) -> list[dict[str, Any]]:
    """Item rows in groups, each with an optional header row: `header` is a list of
    captioned values, None for a group without one.

    Without the order header there is one group. With it: first the items without an
    order (no header), then one group per order, orders by first appearance."""
    block = layout.items.order_header
    if not (block.enabled and spec.order_header_fields):
        return [{"header": None, "rows": [item_row(i) for i in data.items]}]
    defs = spec.fields_of("order_header")
    by_order: dict[str, list[dict[str, Any]]] = {
        code: [] for code in _order_codes(data)
    }
    unordered = [i for i in data.items if not i.get("order_code")]
    for item in data.items:
        if item.get("order_code"):
            by_order[item["order_code"]].append(item)
    groups: list[dict[str, Any]] = [
        {"header": None, "rows": [item_row(i) for i in unordered]}
    ]
    external_code = data.header.get("external_code") or ""  # the invoice's own
    for code, order_items in by_order.items():
        values = {
            **order_summary(code, order_items),
            "external_code": external_code,
            **printed,
        }
        groups.append(
            {
                "header": _rows(block.fields, defs, values, data.currency),
                "rows": [item_row(i) for i in order_items],
            }
        )
    return [g for g in groups if g["rows"]]


MAX_ARCHIVE_BYTES = 20 * 1024 * 1024  # layouts embed the logo as a data URL


def _target_of_file(name: str) -> DocumentTarget:
    stem, dot, extension = name.rpartition(".")
    try:
        target = DocumentTarget(stem)
    except ValueError:
        target = None
    if not dot or extension != "json" or target is None or target not in SPECS:
        raise InvalidTemplateArchiveError(f"Unexpected file in the archive: '{name}'")
    return target


# --- service -----------------------------------------------------------------------


class DocumentTemplateService:
    # -- storage

    @classmethod
    def get_layout(cls, target: DocumentTarget) -> tuple[DocumentLayoutSchema, bool]:
        """(layout, is the built-in default)"""
        _spec(target)
        saved = DocumentTemplate.objects.filter(target=target).first()
        if saved is None:
            return default_layout(target), True
        return DocumentLayoutSchema.model_validate(
            _migrate_saved_layout(saved.layout)
        ), False

    @classmethod
    def list_targets(cls) -> list[DocumentTargetSchema]:
        customised = set(DocumentTemplate.objects.values_list("target", flat=True))
        return [
            DocumentTargetSchema(
                target=target,
                label=DocumentTarget(target).label,
                is_default=target.value not in customised,
            )
            for target in SPECS
        ]

    @classmethod
    def get_template(cls, target: DocumentTarget) -> DocumentTemplateSchema:
        layout, is_default = cls.get_layout(target)
        spec = _spec(target)
        return DocumentTemplateSchema(
            target=target,
            label=DocumentTarget(target).label,
            layout=layout,
            is_default=is_default,
            catalog=DocumentCatalogSchema(
                header_fields=_catalog(list(spec.fields_of("header").values())),
                supplier_fields=_catalog(list(spec.fields_of("supplier").values())),
                customer_fields=_catalog(list(spec.fields_of("customer").values())),
                item_columns=_catalog(list(spec.fields_of("items").values())),
                summaries=_catalog(list(spec.fields_of("summaries").values())),
                order_header_fields=_catalog(spec.order_header_fields),
                has_tax_summary=spec.has_tax_summary,
                has_ship_to=spec.has_shipping,
                report_fields=_catalog(spec.report_fields),
                text_placeholders=[
                    CatalogFieldSchema(key=key, label=en if spec.lang == "en" else cs)
                    for key, cs, en in TEXT_PLACEHOLDERS
                ]
                if spec.has_text_blocks
                else [],
                fonts=[
                    CatalogFieldSchema(key=f.key, label=f.label)
                    for f in document_fonts.FONTS.values()
                ],
            ),
        )

    @classmethod
    def save_template(
        cls, target: DocumentTarget, layout: DocumentLayoutSchema
    ) -> DocumentTemplateSchema:
        cls.validate(target, layout)
        DocumentTemplate.objects.update_or_create(
            target=target, defaults={"layout": layout.model_dump(mode="json")}
        )
        return cls.get_template(target)

    @classmethod
    def reset_template(cls, target: DocumentTarget) -> DocumentTemplateSchema:
        _spec(target)
        DocumentTemplate.objects.filter(target=target).delete()
        return cls.get_template(target)

    @classmethod
    def apply_page_settings_to_all(
        cls, settings: DocumentPageSettingsSchema
    ) -> list[DocumentTargetSchema]:
        """Copies page-wide settings (font, margins, logo, numbering) to every document."""
        for target in SPECS:
            layout, _ = cls.get_layout(target)
            # the signature belongs to one document, it is never copied
            layout.page = settings.page.model_copy(
                update={"signature": layout.page.signature}
            )
            layout.pagination = settings.pagination
            DocumentTemplate.objects.update_or_create(
                target=target, defaults={"layout": layout.model_dump(mode="json")}
            )
        return cls.list_targets()

    # -- export / import (moving the layouts between instances)

    @classmethod
    def export_archive(cls) -> bytes:
        """Zip with a `<target>.json` per customised document (defaults aren't exported)."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for target in SPECS:
                layout, is_default = cls.get_layout(target)
                if is_default:
                    continue
                payload = {
                    "target": target.value,
                    "layout": layout.model_dump(mode="json"),
                }
                archive.writestr(
                    f"{target.value}.json",
                    json.dumps(payload, ensure_ascii=False, indent=2),
                )
        return buffer.getvalue()

    @classmethod
    def preview_archive(cls, content: bytes) -> list[DocumentTargetSchema]:
        """Documents an archive would replace (`is_default=False` = a custom layout is overwritten)."""
        incoming = cls._read_archive(content)
        return [t for t in cls.list_targets() if DocumentTarget(t.target) in incoming]

    @classmethod
    def import_archive(cls, content: bytes) -> list[DocumentTargetSchema]:
        """All or nothing: every layout is validated before any is stored."""
        layouts = cls._read_archive(content)
        with transaction.atomic():
            for target, layout in layouts.items():
                DocumentTemplate.objects.update_or_create(
                    target=target, defaults={"layout": layout.model_dump(mode="json")}
                )
        return cls.list_targets()

    @classmethod
    def _read_archive(
        cls, content: bytes
    ) -> dict[DocumentTarget, DocumentLayoutSchema]:
        if len(content) > MAX_ARCHIVE_BYTES or not zipfile.is_zipfile(
            io.BytesIO(content)
        ):
            raise InvalidTemplateArchiveError("The file is not a valid zip archive")
        layouts: dict[DocumentTarget, DocumentLayoutSchema] = {}
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                infos = [i for i in archive.infolist() if not i.is_dir()]
                if sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
                    raise InvalidTemplateArchiveError("The archive is too large")
                for info in infos:
                    name = info.filename
                    target = _target_of_file(name)
                    try:
                        raw = json.loads(archive.read(info))
                        layout = DocumentLayoutSchema.model_validate(
                            _migrate_saved_layout(raw["layout"])
                        )
                    except (ValueError, KeyError, TypeError, AttributeError) as exc:
                        raise InvalidTemplateArchiveError(
                            f"'{name}' is not a valid document layout"
                        ) from exc
                    if raw.get("target") != target.value:
                        raise InvalidTemplateArchiveError(
                            f"'{name}' does not belong to the '{target.value}' document"
                        )
                    cls.validate(target, layout)
                    layouts[target] = layout
        except zipfile.BadZipFile as exc:
            raise InvalidTemplateArchiveError("The zip archive is corrupted") from exc
        if not layouts:
            raise InvalidTemplateArchiveError("The archive contains no templates")
        return layouts

    @classmethod
    def list_records(
        cls, target: DocumentTarget, q: str | None = None
    ) -> list[DocumentRecordSchema]:
        return _spec(target).list_records(q)

    # -- validation

    @staticmethod
    def validate(target: DocumentTarget, layout: DocumentLayoutSchema) -> None:
        """Every picked attribute (also inside a composite) must exist for the document."""
        spec = _spec(target)
        blocks = {
            "header (left)": ("header", layout.header.left),
            "header (middle)": ("header", layout.header.middle),
            "header (right)": ("header", layout.header.right),
            "page header": ("header", layout.header.page_header),
            "supplier": ("supplier", layout.supplier.fields),
            "customer": ("customer", layout.customer.fields),
            "items": ("items", layout.items.columns),
            "summaries": ("summaries", layout.items.summaries),
        }
        if spec.order_header_fields:  # elsewhere the block is ignored
            blocks["order header"] = ("order_header", layout.items.order_header.fields)
        if spec.is_report:
            blocks["report (left)"] = ("report", layout.report.left)
            blocks["report (middle)"] = ("report", layout.report.middle)
            blocks["report (right)"] = ("report", layout.report.right)
        for name, (block, refs) in blocks.items():
            known = spec.fields_of(block)
            unknown = [
                leaf.key
                for ref in refs
                for leaf in ref.leaves
                if leaf.key and leaf.key not in known
            ]
            if unknown:
                raise InvalidDocumentLayoutError(
                    f"Unknown attribute(s) in '{name}': {', '.join(unknown)}"
                )
        if (
            not spec.is_manufacturing_document
            and layout.items.enabled
            and not layout.items.columns
        ):
            raise InvalidDocumentLayoutError("The items table needs at least 1 column")

    # -- rendering

    @staticmethod
    def _context(
        spec: DocumentSpec, layout: DocumentLayoutSchema, data: DocumentData
    ) -> dict[str, Any]:
        currency = data.currency
        header_defs = spec.fields_of("header")
        item_defs = spec.fields_of("items")
        summary_defs = spec.fields_of("summaries")
        # evaluated per print / the same for every block
        printed = {"printed_at": timezone.now(), LOGO_KEY: layout.page.logo}
        header_values = {**data.header, "code": data.code, **printed}

        parties = []
        for block, values, defs in (
            (layout.supplier, data.supplier, spec.fields_of("supplier")),
            (layout.customer, data.customer, spec.fields_of("customer")),
        ):
            # a report prints the customer only, and only when there is one
            if block.enabled and not (
                spec.is_manufacturing_document and values is None
            ):
                parties.append(
                    {
                        "rows": _rows(
                            block.fields, defs, {**(values or {}), **printed}, None
                        ),
                    }
                )

        items = None
        if layout.items.enabled and not spec.is_manufacturing_document:
            layout_columns = layout.items.columns
            if data.hide_origin_country:
                layout_columns = _without_origin(layout_columns)
            columns = [
                {
                    "label": _caption_of(c),
                    "right": _is_right_aligned(c, item_defs),
                }
                for c in layout_columns
            ]

            def item_row(item: dict[str, Any]) -> list[dict[str, Any]]:
                return [
                    _value(c, item_defs, {**item, **printed}, currency)
                    or {"parts": [], "right": column["right"]}
                    for c, column in zip(layout_columns, columns, strict=True)
                ]

            items = {
                "columns": columns,
                "order_align": layout.items.order_header.align,
                "groups": _item_groups(spec, layout, data, item_row, printed),
                "summaries": _rows(
                    layout.items.summaries,
                    summary_defs,
                    {**data.summaries, **printed},
                    currency,
                ),
                "tax_summary": _tax_summary(data, currency)
                if layout.items.tax_summary and spec.has_tax_summary
                else None,
            }

        header = layout.header
        header_sections = _sections(
            (header.left, header.middle, header.right),
            header_defs,
            header_values,
            currency,
        )
        font = document_fonts.resolve(layout.page.font)
        page_header = _rows(header.page_header, header_defs, header_values, currency)
        return {
            "code": data.code,
            "margin": layout.page,
            "font_family": font.stack,
            "font_faces": document_fonts.font_face_css(font.key),
            "header": {
                # a report prints the title below the customer, see `report`
                "title": "" if spec.is_manufacturing_document else _title(header, data),
                "logo": layout.page.logo if header.logo_top_right else None,
                "logo_left": header.logo_left,
                "title_border": header.title_border,
                "has_middle": bool(header_sections["middle"]),
                "sections": [
                    {"name": name, "rows": rows}
                    for name, rows in header_sections.items()
                ],
            },
            "page_header": page_header,
            # a margin box of its own, the page number may sit in the default one
            "page_header_box": "top-center"
            if layout.pagination.enabled and layout.pagination.position == "top-left"
            else "top-left",
            "parties": parties,
            "items": items,
            "when_where": _when_where(layout.when_where)
            if spec.is_manufacturing_document
            else None,
            "report": _report(spec, layout, data, printed) if spec.is_report else None,
            "conformity": _conformity(layout, data) if spec.has_text_blocks else None,
            "shipping_footer": _shipping_footer(data)
            if spec.has_shipping and layout.ship_to.enabled
            else None,
            "footer": render_inline_markup(layout.footer.text.strip())
            if layout.footer.enabled and layout.footer.text.strip()
            else None,
            # "top-left" .. "bottom-right": a CSS @page margin box, only the PDF paginates
            "page_number_box": layout.pagination.position
            if layout.pagination.enabled
            else None,
        }

    @classmethod
    def render_record_html(
        cls,
        target: DocumentTarget,
        record_code: str,
        layout: DocumentLayoutSchema | None = None,
        footer_gap: int = 0,
    ) -> str:
        """The document over a record; `layout` None => the saved (or default) one.

        `footer_gap` (px) pushes the footer down, see `render_record_pdf`.
        """
        spec = _spec(target)
        if layout is None:
            layout, _ = cls.get_layout(target)
        else:
            cls.validate(target, layout)
        return render_to_string(
            LAYOUT_TEMPLATE,
            {
                **cls._context(spec, layout, spec.build(record_code)),
                "footer_gap": footer_gap,
            },
        )

    @staticmethod
    def get_record(target: DocumentTarget | str, record_code: str):
        """The model instance behind a document (raises NotFound for unknown code)"""
        return _spec(target).get_record(record_code)

    @classmethod
    def render_record_pdf(
        cls,
        target: DocumentTarget,
        record_code: str,
        layout: DocumentLayoutSchema | None = None,
    ) -> bytes:
        html = cls.render_record_html(target, record_code, layout)
        # the footer sticks to the bottom of the page it lands on: measure the free
        # space below it, then print again with that much space above it
        gap = free_space_below(
            html, FOOTER_CSS_CLASS, label=f"{target.value} {record_code}"
        )
        if gap > FOOTER_GAP_TOLERANCE:
            html = cls.render_record_html(
                target, record_code, layout, footer_gap=gap - FOOTER_GAP_TOLERANCE
            )
        return print_html_to_pdf(
            content_html=html, label=f"{target.value} {record_code}"
        )


document_template_service = DocumentTemplateService()
