"""Geometry of a label and its two renderings: the ZPL for the printer and the SVG preview.

Everything is laid out once, in printer dots (`mm * dpi / 25.4`), into a `Label` of plain
drawing primitives. `to_zpl` and `to_svg` only translate those primitives, so the preview
shows exactly what the printer is told to draw: the same positions, sizes, bar widths,
cut texts. Only the glyph shapes differ - the printer draws its own scalable font 0 (its
width is estimated, see `text_width`), the preview uses a similar system font.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from django.utils.html import escape
from PIL import Image

from apps.warehouse.core.services import barcode_svg

Align = Literal["left", "center", "right"]
SectionAlign = Literal["left", "center", "right", "between"]
VAlign = Literal["top", "middle", "bottom", "between"]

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
    kind: Literal["text", "barcode", "logo"] = "text"
    barcode_text: bool = False  # barcode only: the plain value under it
    align: Align | None = None  # None = the page's
    image: Image.Image | None = field(default=None, compare=False)  # logo only


@dataclass(frozen=True)
class Columns:
    """A row of two columns, each its own stack of lines (no barcode in a column).

    `align` places the text in its column; "between" = the left column left-aligned and
    the right one right-aligned, each only as wide as its content."""

    left: list[TextLine]
    right: list[TextLine]
    align: SectionAlign | None = None  # None = the page's


@dataclass(frozen=True)
class Page:
    width_mm: int
    height_mm: int
    dpi: int
    margin_mm: int
    align: Align
    barcode_height_mm: int
    valign: VAlign = "between"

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
class DrawImage:
    """A 1-bit bitmap: `data` is `height` rows of `bytes_per_row` bytes, 1 = black."""

    x: int
    y: int
    width: int
    height: int
    data: bytes

    @property
    def bytes_per_row(self) -> int:
        return (self.width + 7) // 8

    def black_runs(self) -> list[tuple[int, int, int]]:
        """(x, y, length) of every horizontal run of black dots."""
        runs = []
        stride = self.bytes_per_row
        for row in range(self.height):
            chunk = self.data[row * stride : (row + 1) * stride]
            start = None
            for col in range(self.width):
                black = chunk[col // 8] >> (7 - col % 8) & 1
                if black and start is None:
                    start = col
                elif not black and start is not None:
                    runs.append((start, row, col - start))
                    start = None
            if start is not None:
                runs.append((start, row, self.width - start))
        return runs


Item = DrawText | DrawBarcode | DrawImage


@dataclass
class Label:
    width: int
    height: int
    items: list[Item] = field(default_factory=list)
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


@dataclass(frozen=True)
class Area:
    """The horizontal strip lines are laid out in: the printable width or one column."""

    x: int
    width: int


def _full_area(page: Page) -> Area:
    return Area(page.margin, page.width - 2 * page.margin)


def _aligned_x(
    page: Page, block: int, area: Area | None = None, align: Align | None = None
) -> int:
    area = area or _full_area(page)
    free = area.width - block
    return area.x + {"left": 0, "center": free // 2, "right": free}[align or page.align]


def _text_item(
    spec: Page, line: TextLine, warnings: list[str], area: Area | None = None
) -> DrawText:
    height = pt_to_dots(line.pt, spec.dpi)
    area = area or _full_area(spec)
    text, cut = fit_text(sanitize(line.text), height, area.width)
    if cut:
        warnings.append(f"Text je příliš dlouhý a byl zkrácen: {sanitize(line.text)}")
    align = line.align or spec.align
    return DrawText(area.x, 0, area.width, height, text, align, line.bold)


def _barcode_items(
    spec: Page, line: TextLine, warnings: list[str]
) -> list[Item] | None:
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
    items: list[Item] = [
        DrawBarcode(
            _aligned_x(spec, modules * module, None, line.align),
            0,
            module,
            height,
            data,
        )
    ]
    if line.barcode_text:
        text = _text_item(spec, line, warnings)
        text.y = height + mm_to_dots(
            BARCODE_GAP_MM, spec.dpi
        )  # relative to the barcode
        items.append(text)
    return items


LOGO_THRESHOLD = 128  # darker than this prints black (transparency counts as white)


def logo_bitmap(image: Image.Image, width: int, height: int) -> bytes:
    """The image flattened onto white, scaled and thresholded to packed 1-bit rows."""
    rgba = image.convert("RGBA")
    flat = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    flat.alpha_composite(rgba)
    gray = flat.convert("L").resize((width, height), Image.Resampling.LANCZOS)
    black = gray.point(lambda p: 255 if p < LOGO_THRESHOLD else 0).convert("1")
    return black.tobytes()  # rows padded to whole bytes, 1 = black


def _logo_items(
    spec: Page, line: TextLine, warnings: list[str], area: Area | None = None
) -> list[Item] | None:
    """The logo as a bitmap `font size` tall (shrunk to the printable area); None without one."""
    image = line.image
    if image is None or not image.width or not image.height:
        warnings.append("Logo není nahráno, na štítku se netiskne.")
        return None
    area_w = (area or _full_area(spec)).width
    area_h = spec.height - 2 * spec.margin
    height = pt_to_dots(line.pt, spec.dpi)
    width = max(1, round(height * image.width / image.height))
    if height > area_h or width > area_w:
        scale = min(area_h / height, area_w / width)
        height, width = max(1, int(height * scale)), max(1, int(width * scale))
        warnings.append("Logo bylo zmenšeno, aby se vešlo na štítek.")
    data = logo_bitmap(image, width, height)
    return [
        DrawImage(_aligned_x(spec, width, area, line.align), 0, width, height, data)
    ]


def _extent(items: list[Item]) -> int:
    return max(i.y + i.height for i in items)


def _line_items(
    page: Page, line: TextLine, warnings: list[str], area: Area | None = None
) -> list[Item] | None:
    """The drawing of one line; None when there is nothing to draw (no logo)."""
    if line.kind == "logo":
        return _logo_items(page, line, warnings, area)
    items: list[Item] | None = None
    if line.kind == "barcode" and area is None:
        items = _barcode_items(page, line, warnings)
    return items or [_text_item(page, line, warnings, area)]


COLUMN_GAP_MM = 2  # least space between the two columns of a "between" row


def _natural_width(page: Page, line: TextLine) -> int:
    """Width of the line as printed (the widest it can be), without any cutting."""
    height = pt_to_dots(line.pt, page.dpi)
    if line.kind == "logo":
        image = line.image
        if image is None or not image.width or not image.height:
            return 0
        return max(1, round(height * image.width / image.height))
    return text_width(sanitize(line.text), height)


def _between_areas(
    page: Page, columns: Columns, full: Area
) -> tuple[tuple[Area, Align], tuple[Area, Align]]:
    """Left column at the left margin, the right one at the right margin, each as wide as
    its content; when both do not fit, the wider one is cut (the narrower keeps its width)."""
    widths = [
        max((_natural_width(page, line) for line in lines), default=0)
        for lines in (columns.left, columns.right)
    ]
    gap = mm_to_dots(COLUMN_GAP_MM, page.dpi)
    available = max(full.width - gap, 0)
    left, right = widths
    if left + right > available:
        if left <= available // 2:
            right = available - left
        elif right <= available // 2:
            left = available - right
        else:
            left, right = available // 2, available - available // 2
    return (
        (Area(full.x, left), "left"),
        (Area(full.x + full.width - right, right), "right"),
    )


def _column_items(page: Page, columns: Columns, warnings: list[str]) -> list[Item]:
    """Both columns of a row, their lines stacked: each half of the printable width, or
    (aligned "between") each as wide as its content, at the opposite margins."""
    full = _full_area(page)
    half = full.width // 2
    align = columns.align or page.align
    if align == "between":
        placed = _between_areas(page, columns, full)
    else:
        placed = (
            (Area(full.x, half), align),
            (Area(full.x + half, full.width - half), align),
        )
    items: list[Item] = []
    for lines, (area, column_align) in zip(
        (columns.left, columns.right), placed, strict=True
    ):
        y = 0
        for line in lines:
            block = _line_items(page, replace(line, align=column_align), warnings, area)
            if not block:
                continue
            for item in block:
                item.y += y
            items.extend(block)
            y = _extent(block)
    return items


def layout(page: Page, lines: Sequence[TextLine | Columns]) -> Label:
    """Stacks the lines (a `Columns` row is one block as tall as its taller column) by the
    page's `valign`: "top" from the top margin, "bottom" to the bottom one, "middle" as a
    centered block, "between" the first at the top margin, the last at the bottom one,
    the free space shared evenly between them (a single block sits in the middle)."""
    label = Label(page.width, page.height)
    blocks: list[list[Item]] = []
    for line in lines:
        block = (
            _column_items(page, line, label.warnings)
            if isinstance(line, Columns)
            else _line_items(page, line, label.warnings)
        )
        if block:
            blocks.append(block)

    area = page.height - 2 * page.margin
    extents = [_extent(b) for b in blocks]
    free = area - sum(extents)
    if free < 0:
        label.warnings.append("Obsah se nevejde na výšku štítku.")
    free = max(free, 0)
    valign = "middle" if page.valign == "between" and len(blocks) == 1 else page.valign
    gap = free / (len(blocks) - 1) if valign == "between" else 0
    start = {"top": 0, "between": 0, "middle": free / 2, "bottom": free}[valign]
    y = float(page.margin + start)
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
        if isinstance(item, DrawImage):
            total = len(item.data)
            commands.append(
                f"^FO{item.x},{item.y}^GFA,{total},{total},{item.bytes_per_row},"
                f"{item.data.hex().upper()}^FS"
            )
        elif isinstance(item, DrawBarcode):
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
        if isinstance(item, DrawImage):
            path = "".join(
                f"M{item.x + x} {item.y + y}h{length}v1h-{length}z"
                for x, y, length in item.black_runs()
            )
            parts.append(f'<path d="{path}"/>')
        elif isinstance(item, DrawBarcode):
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
