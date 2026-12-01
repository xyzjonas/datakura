"""Geometry of a label and its two renderings: the ZPL for the printer and the SVG preview.

Everything is laid out once, in printer dots (`mm * dpi / 25.4`), into a `Label` of plain
drawing primitives. `to_zpl` and `to_svg` only translate those primitives, so the preview
shows exactly what the printer is told to draw: the same positions, sizes, bar widths,
cut texts. Only the glyph shapes differ - the printer draws its own scalable font 0 (its
width is estimated, see `text_width`), the preview uses a similar system font.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Literal

from django.utils.html import escape

from apps.warehouse.core.services import barcode_svg

Align = Literal["left", "center", "right"]

MAX_MODULE = 3  # widest bar of the barcode (dots) - more only makes it too long
BARCODE_GAP_MM = 1  # barcode -> its plain value
ELLIPSIS = "..."
# the barcode is printed exactly as encoded: ZPL control characters would be taken as commands
_BARCODE_FORBIDDEN = set("^~>")
# bytes the text field must carry escaped (^FH): the ZPL control characters + the escape
_ESCAPED = {"^", "~", "_", "\\"}

# calibration of the printer's font 0 (a firmware font) against the preview font:
# font size / ^A0 height, baseline offset / height
FONT_EM = 0.9
BASELINE = 0.72

# Helvetica advance widths of ASCII 32..126 per 1000 em - the estimate of font 0
_WIDTHS = (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 "
    "556 556 556 556 556 556 556 556 556 556 278 278 584 584 584 556 "
    "1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 "
    "667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 "
    "333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 "
    "556 556 333 500 278 556 500 722 500 500 500 334 260 334 584"
).split()
_FALLBACK_WIDTH = 600
_SAFETY = 1.05  # the estimate may be a bit off - cut early rather than overflow


@dataclass(frozen=True)
class TextLine:
    """A one-line text of a label; `kind` "barcode" prints `text` as a Code 128 barcode."""

    text: str
    pt: float
    bold: bool = False
    kind: Literal["text", "barcode"] = "text"
    barcode_text: bool = False  # barcode only: the plain value under it


@dataclass(frozen=True)
class Page:
    width_mm: int
    height_mm: int
    dpi: int
    margin_mm: int
    align: Align
    barcode_height_mm: int

    @property
    def width(self) -> int:
        return mm_to_dots(self.width_mm, self.dpi)

    @property
    def height(self) -> int:
        return mm_to_dots(self.height_mm, self.dpi)

    @property
    def margin(self) -> int:
        return mm_to_dots(self.margin_mm, self.dpi)


@dataclass
class DrawText:
    x: int
    y: int
    width: int  # the block the text is aligned in
    height: int  # character height
    text: str
    align: Align
    bold: bool


@dataclass
class DrawBarcode:
    x: int
    y: int
    module: int  # dots of the narrowest bar
    height: int
    data: str


@dataclass
class Label:
    width: int
    height: int
    items: list[DrawText | DrawBarcode] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def mm_to_dots(mm: float, dpi: int) -> int:
    return round(mm * dpi / 25.4)


def pt_to_dots(pt: float, dpi: int) -> int:
    return max(1, round(pt * dpi / 72))


# --- text -----------------------------------------------------------------------------


def sanitize(text: str) -> str:
    """One line of printable characters: control characters and line breaks become spaces."""
    cleaned = "".join(
        " " if unicodedata.category(c) in ("Cc", "Cf") else c for c in text
    )
    return " ".join(cleaned.split())


def _advance(char: str) -> int:
    if 32 <= ord(char) <= 126:
        return int(_WIDTHS[ord(char) - 32])
    base = unicodedata.normalize("NFD", char)[0]  # "ř" is wide as "r"
    if 32 <= ord(base) <= 126:
        return int(_WIDTHS[ord(base) - 32])
    return _FALLBACK_WIDTH


def text_width(text: str, height: int) -> int:
    """Estimated width of the text in dots when printed `height` dots tall."""
    return round(sum(_advance(c) for c in text) * height * FONT_EM / 1000 * _SAFETY)


def fit_text(text: str, height: int, max_width: int) -> tuple[str, bool]:
    """The text cut with an ellipsis so it fits `max_width` - (text, was it cut)."""
    if text_width(text, height) <= max_width:
        return text, False
    cut = text
    while cut and text_width(cut.rstrip() + ELLIPSIS, height) > max_width:
        cut = cut[:-1]
    cut = cut.rstrip()
    return (cut + ELLIPSIS if cut else ""), True


def barcode_encodable(text: str) -> bool:
    return barcode_svg.is_encodable(text) and not _BARCODE_FORBIDDEN & set(text)


# --- layout ---------------------------------------------------------------------------


def _aligned_x(page: Page, block: int) -> int:
    free = page.width - 2 * page.margin - block
    return page.margin + {"left": 0, "center": free // 2, "right": free}[page.align]


def _text_item(spec: Page, line: TextLine, warnings: list[str]) -> DrawText:
    height = pt_to_dots(line.pt, spec.dpi)
    area = spec.width - 2 * spec.margin
    text, cut = fit_text(sanitize(line.text), height, area)
    if cut:
        warnings.append(f"Text je příliš dlouhý a byl zkrácen: {sanitize(line.text)}")
    return DrawText(spec.margin, 0, area, height, text, spec.align, line.bold)


def _barcode_items(
    spec: Page, line: TextLine, warnings: list[str]
) -> list[DrawText | DrawBarcode] | None:
    """Barcode (+ its value); None when it cannot be printed as one."""
    data = sanitize(line.text)
    if not barcode_encodable(data):
        warnings.append(
            f"Hodnotu nelze zakódovat do čárového kódu, tiskne se jako text: {data}"
        )
        return None
    _, modules = barcode_svg.bars(data)
    area = spec.width - 2 * spec.margin
    module = min(MAX_MODULE, area // modules)
    if module < 1:
        warnings.append(f"Čárový kód se nevejde na štítek, tiskne se jako text: {data}")
        return None
    height = mm_to_dots(spec.barcode_height_mm, spec.dpi)
    items: list[DrawText | DrawBarcode] = [
        DrawBarcode(_aligned_x(spec, modules * module), 0, module, height, data)
    ]
    if line.barcode_text:
        text = _text_item(spec, line, warnings)
        text.y = height + mm_to_dots(
            BARCODE_GAP_MM, spec.dpi
        )  # relative to the barcode
        items.append(text)
    return items


def _extent(items: list[DrawText | DrawBarcode]) -> int:
    return max(i.y + i.height for i in items)


def layout(page: Page, lines: list[TextLine]) -> Label:
    """Stacks the lines top to bottom: the first at the top margin, the last at the bottom
    one, the free space shared evenly between them (a single line sits in the middle)."""
    label = Label(page.width, page.height)
    blocks: list[list[DrawText | DrawBarcode]] = []
    for line in lines:
        items = (
            _barcode_items(page, line, label.warnings)
            if line.kind == "barcode"
            else None
        )
        if items is None:
            items = [_text_item(page, line, label.warnings)]
        blocks.append(items)

    area = page.height - 2 * page.margin
    extents = [_extent(b) for b in blocks]
    used = sum(extents)
    free = area - used
    if free < 0:
        label.warnings.append("Obsah se nevejde na výšku štítku.")
    gap = max(free, 0) / (len(blocks) - 1) if len(blocks) > 1 else 0
    y = float(page.margin + (max(free, 0) / 2 if len(blocks) == 1 else 0))
    for block, extent in zip(blocks, extents, strict=True):
        for item in block:
            item.y += round(y)
            label.items.append(item)
        y += extent + gap
    return label


# --- ZPL ------------------------------------------------------------------------------

_ZPL_ALIGN = {"left": "L", "center": "C", "right": "R"}


def zpl_escape(text: str) -> str:
    """For a `^FH_` field: the characters ZPL would take as commands as `_XX` hex bytes."""
    return "".join(f"_{ord(c):02X}" if c in _ESCAPED else c for c in text)


def _zpl_text(item: DrawText, x: int) -> str:
    return (
        f"^FO{x},{item.y}^A0N,{item.height}"
        f"^FB{item.width},1,0,{_ZPL_ALIGN[item.align]},0"
        f"^FH_^FD{zpl_escape(item.text)}^FS"
    )


def to_zpl(label: Label) -> str:
    commands = ["^XA", "^CI28", f"^PW{label.width}", f"^LL{label.height}", "^LH0,0"]
    for item in label.items:
        if isinstance(item, DrawBarcode):
            # ">:" = start in subset B, so the bars match the preview byte for byte
            commands.append(f"^BY{item.module},3,{item.height}")
            commands.append(
                f"^FO{item.x},{item.y}^BCN,{item.height},N,N,N,N^FD>:{item.data}^FS"
            )
        elif item.text:
            commands.append(_zpl_text(item, item.x))
            if item.bold:  # font 0 has one weight: strike twice, a dot apart
                commands.append(_zpl_text(item, item.x + 1))
    commands.append("^XZ")
    return "\n".join(commands)


# --- SVG ------------------------------------------------------------------------------

_SVG_ANCHOR = {"left": "start", "center": "middle", "right": "end"}
_SVG_FONT = "'Liberation Sans', Arial, Helvetica, sans-serif"


def _svg_text(item: DrawText, shift: int = 0) -> str:
    x = {
        "left": item.x,
        "center": item.x + item.width / 2,
        "right": item.x + item.width,
    }[item.align]
    return (
        f'<text x="{x + shift:g}" y="{item.y + item.height * BASELINE:g}" '
        f'font-size="{item.height * FONT_EM:g}" text-anchor="{_SVG_ANCHOR[item.align]}">'
        f"{escape(item.text)}</text>"
    )


def to_svg(label: Label) -> str:
    """The label as an SVG, 1 unit = 1 printer dot."""
    parts: list[str] = []
    for item in label.items:
        if isinstance(item, DrawBarcode):
            bars, _ = barcode_svg.bars(item.data)
            rects = "".join(
                f'<rect x="{item.x + offset * item.module}" y="{item.y}" '
                f'width="{width * item.module}" height="{item.height}"/>'
                for offset, width in bars
            )
            parts.append(f"<g>{rects}</g>")
        elif item.text:
            parts.append(_svg_text(item))
            if item.bold:
                parts.append(_svg_text(item, shift=1))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{label.width}" '
        f'height="{label.height}" viewBox="0 0 {label.width} {label.height}" '
        'shape-rendering="crispEdges">'
        f'<rect width="{label.width}" height="{label.height}" fill="#fff"/>'
        f'<g fill="#000" font-family="{_SVG_FONT}">{"".join(parts)}</g></svg>'
    )
