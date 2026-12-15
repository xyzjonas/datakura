import re

import pytest
from PIL import Image

from apps.warehouse.core.services import barcode_svg
from apps.warehouse.core.services.label_renderer import (
    DrawBarcode,
    DrawImage,
    Columns,
    DrawText,
    Page,
    TextLine,
    barcode_encodable,
    fit_text,
    layout,
    mm_to_dots,
    pt_to_dots,
    sanitize,
    text_width,
    to_svg,
    to_zpl,
    zpl_escape,
)


def page(**kwargs) -> Page:
    defaults = dict(
        width_mm=100,
        height_mm=50,
        dpi=203,
        margin_mm=3,
        align="center",
        barcode_height_mm=12,
    )
    return Page(**{**defaults, **kwargs})


# --- units ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "mm, dpi, dots",
    [(100, 203, 799), (50, 203, 400), (25.4, 300, 300), (0, 203, 0), (10, 600, 236)],
)
def test_mm_to_dots(mm, dpi, dots) -> None:
    assert mm_to_dots(mm, dpi) == dots


@pytest.mark.parametrize("pt, dpi, dots", [(72, 203, 203), (12, 203, 34), (0, 203, 1)])
def test_pt_to_dots(pt, dpi, dots) -> None:
    assert pt_to_dots(pt, dpi) == dots


# --- sanitizing ----------------------------------------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("  a   b ", "a b"),
        ("a\nb\r\nc\td", "a b c d"),
        ("a\x00b\x1bc\x7fd", "a b c d"),
        ("a​b", "a b"),  # zero width space
        ("", ""),
        ("Žluťoučký kůň", "Žluťoučký kůň"),
    ],
)
def test_sanitize(raw, expected) -> None:
    assert sanitize(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("plain", "plain"),
        ("a^b~c", "a_5Eb_7Ec"),
        ("under_score", "under_5Fscore"),
        ("back\\slash", "back_5Cslash"),
        ("^XZ^XA", "_5EXZ_5EXA"),
    ],
)
def test_zpl_escape_hides_control_characters(raw, expected) -> None:
    assert zpl_escape(raw) == expected


@pytest.mark.parametrize(
    "text, ok",
    [
        ("ABC-123", True),
        ("a b", True),
        ("", False),
        ("Čaj", False),
        ("a>b", False),
        ("a^b", False),
        ("a~b", False),
        ("a\tb", False),
    ],
)
def test_barcode_encodable(text, ok) -> None:
    assert barcode_encodable(text) is ok


# --- fitting -------------------------------------------------------------------


def test_text_width_grows_with_the_text_and_the_height() -> None:
    assert text_width("", 30) == 0
    assert text_width("ab", 30) > text_width("a", 30)
    assert text_width("a", 60) == pytest.approx(2 * text_width("a", 30), abs=1)


def test_accented_letter_is_as_wide_as_its_base() -> None:
    assert text_width("ř", 30) == text_width("r", 30)


@pytest.mark.parametrize("text", ["short", "", "x" * 3])
def test_fitting_text_is_untouched(text) -> None:
    assert fit_text(text, 30, 10_000) == (text, False)


@pytest.mark.parametrize("max_width", [0, 20, 100, 250, 400])
def test_long_text_is_cut_with_an_ellipsis_that_fits(max_width) -> None:
    long = "Dlouhý název výrobku " * 10

    cut, was_cut = fit_text(long, 30, max_width)

    assert was_cut
    assert cut == "" or cut.endswith("...")
    assert text_width(cut, 30) <= max_width or cut == ""


def only_text(label) -> DrawText:
    (item,) = label.items
    assert isinstance(item, DrawText)
    return item


def only_barcode(label) -> DrawBarcode:
    (item,) = label.items
    assert isinstance(item, DrawBarcode)
    return item


# --- layout --------------------------------------------------------------------


def test_three_lines_are_stacked_top_to_bottom_within_the_margins() -> None:
    p = page()
    label = layout(
        p,
        [
            TextLine("top", 12),
            TextLine("1234", 10, kind="barcode", barcode_text=True),
            TextLine("bottom", 10),
        ],
    )

    top, barcode, value, bottom = label.items
    assert (label.width, label.height) == (p.width, p.height)
    assert isinstance(barcode, DrawBarcode) and isinstance(value, DrawText)
    assert top.y == p.margin
    assert bottom.y + bottom.height == pytest.approx(p.height - p.margin, abs=1)
    assert top.y < barcode.y < value.y < bottom.y
    assert value.text == "1234"
    assert label.warnings == []


def test_single_line_is_centered_vertically() -> None:
    p = page()
    item = only_text(layout(p, [TextLine("alone", 12)]))

    free_above = item.y
    free_below = p.height - item.y - item.height
    assert abs(free_above - free_below) <= 1


@pytest.mark.parametrize(
    "align, expect",
    [("left", "start"), ("center", "middle"), ("right", "end")],
)
def test_alignment_reaches_zpl_and_svg(align, expect) -> None:
    label = layout(page(align=align), [TextLine("x", 12)])

    assert f",1,0,{align[0].upper()},0" in to_zpl(label)
    assert f'text-anchor="{expect}"' in to_svg(label)


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_barcode_is_aligned_inside_the_margins(align) -> None:
    p = page(align=align)
    bc = only_barcode(layout(p, [TextLine("12345", 10, kind="barcode")]))
    _, modules = barcode_svg.bars("12345")
    width = bc.module * modules

    assert bc.x >= p.margin
    assert bc.x + width <= p.width - p.margin
    if align == "left":
        assert bc.x == p.margin
    if align == "right":
        assert bc.x + width == p.width - p.margin


def test_barcode_uses_the_widest_bar_that_fits() -> None:
    short = only_barcode(layout(page(), [TextLine("1", 10, kind="barcode")]))
    long = only_barcode(layout(page(), [TextLine("1" * 30, 10, kind="barcode")]))

    assert short.module == 3
    assert long.module == 2


def test_barcode_that_cannot_fit_is_printed_as_text_with_a_warning() -> None:
    label = layout(page(width_mm=20), [TextLine("A" * 40, 10, kind="barcode")])

    assert not any(isinstance(i, DrawBarcode) for i in label.items)
    assert any("nevejde" in w for w in label.warnings)


@pytest.mark.parametrize("value", ["Čaj", "a^b", "a>b"])
def test_unencodable_barcode_falls_back_to_text(value) -> None:
    label = layout(page(), [TextLine(value, 10, kind="barcode")])

    assert [type(i) for i in label.items] == [DrawText]
    assert any("nelze zakódovat" in w for w in label.warnings)


def test_long_text_is_cut_and_reported() -> None:
    label = layout(page(), [TextLine("Dlouhý název " * 20, 12)])

    item = only_text(label)
    assert item.text.endswith("...")
    assert text_width(item.text, item.height) <= page().width - 2 * page().margin
    assert any("zkrácen" in w for w in label.warnings)


def test_overflowing_content_is_reported() -> None:
    label = layout(
        page(height_mm=15),
        [TextLine("a", 20), TextLine("b", 20, kind="barcode"), TextLine("c", 20)],
    )

    assert "Obsah se nevejde na výšku štítku." in label.warnings


def test_no_lines_is_an_empty_label() -> None:
    label = layout(page(), [])

    assert label.items == []


# --- ZPL -----------------------------------------------------------------------


def test_zpl_of_a_whole_label() -> None:
    label = layout(
        page(),
        [
            TextLine("Top", 12),
            TextLine("AB-1", 10, kind="barcode"),
            TextLine("Low", 10),
        ],
    )

    zpl = to_zpl(label)

    lines = zpl.splitlines()
    assert lines[:5] == ["^XA", "^CI28", "^PW799", "^LL400", "^LH0,0"]
    assert lines[-1] == "^XZ"
    assert "^FH_^FDTop^FS" in zpl
    assert "^FD>:AB-1^FS" in zpl  # subset B is forced, the bars match the preview
    assert zpl.count("^BY") == 1


def test_zpl_text_cannot_inject_commands() -> None:
    zpl = to_zpl(layout(page(), [TextLine("evil^XZ^XA^FDx~DGR:A", 12)]))

    body = zpl.split("^FH_^FD")[1].split("^FS")[0]
    assert "^" not in body and "~" not in body
    assert zpl.count("^XZ") == 1 and zpl.count("^XA") == 1


def test_bold_text_is_struck_twice() -> None:
    label = layout(page(), [TextLine("Bold", 12, bold=True)])

    assert to_zpl(label).count("^FDBold^FS") == 2
    assert to_svg(label).count(">Bold</text>") == 2


def test_empty_text_prints_nothing() -> None:
    label = layout(page(), [TextLine("   ", 12)])

    assert "^FD" not in to_zpl(label)
    assert "<text" not in to_svg(label)


# --- SVG: 1:1 with the ZPL -----------------------------------------------------


def test_svg_is_sized_in_printer_dots() -> None:
    svg = to_svg(layout(page(), []))

    assert 'width="799" height="400"' in svg
    assert 'viewBox="0 0 799 400"' in svg


def test_svg_escapes_the_text() -> None:
    svg = to_svg(layout(page(), [TextLine("<b>&</b>", 12)]))

    assert "<b>" not in svg
    assert "&lt;b&gt;&amp;&lt;/b&gt;" in svg


def test_svg_bars_are_the_bars_of_the_zpl_barcode() -> None:
    label = layout(page(), [TextLine("A1", 10, kind="barcode")])
    bc = only_barcode(label)
    svg = to_svg(label)
    bars, modules = barcode_svg.bars("A1")

    assert svg.count("<rect") == len(bars) + 1  # + the background
    for offset, width in bars:
        assert (
            f'<rect x="{bc.x + offset * bc.module}" y="{bc.y}" '
            f'width="{width * bc.module}" height="{bc.height}"/>'
        ) in svg
    assert f"^BY{bc.module},3,{bc.height}" in to_zpl(label)
    assert f"^FO{bc.x},{bc.y}^BCN,{bc.height}" in to_zpl(label)


def test_text_positions_match_between_zpl_and_svg() -> None:
    label = layout(page(align="left"), [TextLine("Hello", 12)])
    item = only_text(label)

    assert f"^FO{item.x},{item.y}^A0N,{item.height}" in to_zpl(label)
    assert f'<text x="{item.x}"' in to_svg(label)


# --- logo ----------------------------------------------------------------------


def _logo_image(mode="RGBA", size=(60, 30), color=(0, 0, 0, 255)):
    return Image.new(mode, size, color)


def _logo_label(image, pt=20, **page_kwargs):
    return layout(
        page(**page_kwargs),
        [TextLine("", pt, kind="logo", image=image)],
    )


def _bitmap(item: DrawImage) -> list[list[int]]:
    stride = item.bytes_per_row
    return [
        [
            item.data[row * stride + col // 8] >> (7 - col % 8) & 1
            for col in range(item.width)
        ]
        for row in range(item.height)
    ]


@pytest.mark.parametrize(
    "size, pt, expected",
    [
        ((60, 30), 20, (112, 56)),  # wide: height from the font size, 2:1
        ((30, 60), 20, (28, 56)),  # tall
        ((10, 10), 1, (3, 3)),  # tiny height
    ],
)
def test_logo_size_follows_the_font_size_and_aspect(size, pt, expected) -> None:
    label = _logo_label(_logo_image(size=size), pt=pt)

    (item,) = label.items
    assert isinstance(item, DrawImage)
    assert (item.width, item.height) == expected
    assert label.warnings == []


def test_logo_wider_than_the_label_is_shrunk_with_a_warning() -> None:
    label = _logo_label(_logo_image(size=(1000, 10)), pt=20, width_mm=20)

    (item,) = label.items
    assert isinstance(item, DrawImage)
    assert item.width <= label.width - 2 * page(width_mm=20).margin
    assert any("zmenšeno" in w for w in label.warnings)


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_logo_follows_the_page_alignment(align) -> None:
    label = _logo_label(_logo_image(), align=align)

    (item,) = label.items
    margin = page().margin
    free = label.width - 2 * margin - item.width
    assert item.x == margin + {"left": 0, "center": free // 2, "right": free}[align]


def test_missing_logo_is_skipped_with_a_warning() -> None:
    label = layout(
        page(), [TextLine("Hi", 12), TextLine("", 12, kind="logo", image=None)]
    )

    assert [type(i) for i in label.items] == [DrawText]
    assert any("Logo" in w for w in label.warnings)


@pytest.mark.parametrize(
    "image, black",
    [
        (Image.new("RGBA", (10, 10), (0, 0, 0, 0)), 0),  # transparent = white
        (Image.new("RGBA", (10, 10), (0, 0, 0, 255)), 1),
        (Image.new("RGB", (10, 10), (255, 0, 0)), 1),  # red is dark enough
        (Image.new("L", (10, 10), 200), 0),  # light gray
        (Image.new("P", (10, 10), 0), 1),
    ],
)
def test_logo_is_flattened_on_white_and_thresholded(image, black) -> None:
    label = _logo_label(image, pt=8)

    (item,) = label.items
    assert isinstance(item, DrawImage)
    assert {v for row in _bitmap(item) for v in row} == {black}


def test_logo_zpl_byte_count_is_consistent() -> None:
    label = _logo_label(_logo_image(size=(13, 7)), pt=5)
    (item,) = label.items
    assert isinstance(item, DrawImage)

    zpl = to_zpl(label)

    command = next(c for c in zpl.splitlines() if "^GFA" in c)
    head, _, rest = command.partition("^GFA,")
    total, same, per_row, hexdata = rest.removesuffix("^FS").split(",")
    assert total == same == str(len(item.data))
    assert int(per_row) == (item.width + 7) // 8
    assert int(total) == int(per_row) * item.height
    assert len(hexdata) == 2 * int(total)
    assert head == f"^FO{item.x},{item.y}"


def test_logo_svg_draws_the_same_pixels_as_the_zpl() -> None:
    image = Image.new("RGBA", (16, 8), (255, 255, 255, 255))
    for x in range(0, 16, 3):  # a striped logo
        for y in range(8):
            image.putpixel((x, y), (0, 0, 0, 255))
    label = _logo_label(image, pt=5)
    (item,) = label.items
    assert isinstance(item, DrawImage)

    svg = to_svg(label)

    drawn = set()
    for x, y, length in re.findall(r"M(\d+) (\d+)h(\d+)v1h", svg):
        drawn |= {(int(x) + i, int(y)) for i in range(int(length))}
    expected = {
        (item.x + c, item.y + r)
        for r, row in enumerate(_bitmap(item))
        for c, v in enumerate(row)
        if v
    }
    assert drawn == expected and expected


def test_logo_stacks_with_the_text_lines() -> None:
    label = layout(
        page(),
        [TextLine("Top", 12), TextLine("", 12, kind="logo", image=_logo_image())],
    )

    top, logo = label.items
    assert isinstance(logo, DrawImage)
    assert top.y < logo.y
    assert logo.y + logo.height == label.height - page().margin


# --- two columns -----------------------------------------------------------------


def _texts(label) -> dict[str, DrawText]:
    return {i.text: i for i in label.items if isinstance(i, DrawText)}


def test_columns_split_the_printable_width_in_half() -> None:
    p = page(align="left")
    label = layout(p, [Columns([TextLine("L", 10)], [TextLine("R", 10)])])

    texts = _texts(label)
    area = p.width - 2 * p.margin
    assert texts["L"].x == p.margin and texts["L"].width == area // 2
    assert texts["R"].x == p.margin + area // 2
    assert texts["R"].x + texts["R"].width == p.margin + area
    assert texts["L"].y == texts["R"].y


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_column_text_is_aligned_inside_its_column(align) -> None:
    label = layout(page(align=align), [Columns([TextLine("L", 10)], [])])

    item = _texts(label)["L"]

    assert item.align == align and item.width < page().width // 2


def test_column_lines_stack_and_the_row_is_as_tall_as_the_taller_column() -> None:
    p = page(height_mm=30)
    row = Columns(
        [TextLine("A", 10), TextLine("B", 10), TextLine("C", 10)], [TextLine("D", 10)]
    )
    label = layout(p, [row, TextLine("below", 10)])

    texts = _texts(label)
    height = pt_to_dots(10, p.dpi)
    assert texts["B"].y - texts["A"].y == height
    assert texts["C"].y - texts["B"].y == height
    assert texts["D"].y == texts["A"].y
    # the next line starts under the taller (left) column
    assert texts["below"].y >= texts["C"].y + height


def test_overflowing_column_text_is_cut_with_a_warning() -> None:
    label = layout(page(), [Columns([TextLine("W" * 60, 10)], [])])

    (item,) = _texts(label).values()
    assert label.warnings and item.text.endswith("...")


def test_empty_columns_row_draws_nothing() -> None:
    label = layout(page(), [Columns([], [])])

    assert label.items == [] and label.warnings == []


def test_column_logo_is_scaled_into_the_column() -> None:
    image = Image.new("RGB", (400, 100), "black")
    p = page()

    label = layout(p, [Columns([], [TextLine("", 40, kind="logo", image=image)])])

    (logo,) = [i for i in label.items if isinstance(i, DrawImage)]
    area = p.width - 2 * p.margin
    assert logo.x >= p.margin + area // 2
    assert logo.x + logo.width <= p.margin + area


def test_column_barcode_falls_back_to_text() -> None:
    label = layout(page(), [Columns([TextLine("12345", 10, kind="barcode")], [])])

    assert not any(isinstance(i, DrawBarcode) for i in label.items)
    assert "12345" in _texts(label)


# --- per-line alignment, "between" columns, vertical alignment ------------------


def _texts_by_value(label) -> dict[str, DrawText]:
    return {i.text: i for i in label.items if isinstance(i, DrawText)}


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_a_line_overrides_the_page_alignment(align) -> None:
    label = layout(page(align="center"), [TextLine("x", 10, align=align)])

    assert _texts_by_value(label)["x"].align == align


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_aligned_barcode_sits_by_its_line_alignment(align) -> None:
    p = page()

    label = layout(p, [TextLine("12345", 10, kind="barcode", align=align)])

    (bars,) = [i for i in label.items if isinstance(i, DrawBarcode)]
    _, modules = barcode_svg.bars("12345")
    width = modules * bars.module
    left_free, right_free = bars.x - p.margin, p.width - p.margin - (bars.x + width)
    if align == "left":
        assert left_free == 0
    elif align == "right":
        assert right_free == 0
    else:
        assert abs(left_free - right_free) <= 1


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_columns_align_the_text_in_their_halves(align) -> None:
    label = layout(
        page(), [Columns([TextLine("L", 10)], [TextLine("R", 10)], align=align)]
    )

    texts = _texts_by_value(label)
    assert texts["L"].align == texts["R"].align == align
    assert abs(texts["L"].width - texts["R"].width) <= 1  # halves


def test_between_columns_hug_the_opposite_margins() -> None:
    p = page()

    label = layout(
        p, [Columns([TextLine("L", 10)], [TextLine("R", 10)], align="between")]
    )

    texts = _texts_by_value(label)
    assert (texts["L"].align, texts["R"].align) == ("left", "right")
    assert texts["L"].x == p.margin
    assert texts["R"].x + texts["R"].width == p.width - p.margin
    assert texts["L"].width < p.width // 4  # its own width, not a half


def test_between_with_a_single_filled_column() -> None:
    label = layout(page(), [Columns([], [TextLine("R", 10)], align="between")])

    assert _texts_by_value(label)["R"].align == "right"


def test_between_cuts_only_the_wider_column() -> None:
    label = layout(
        page(),
        [Columns([TextLine("ok", 10)], [TextLine("W" * 80, 10)], align="between")],
    )

    assert _texts_by_value(label)["ok"].text == "ok"
    assert len(label.warnings) == 1


@pytest.mark.parametrize("valign", ["top", "middle", "bottom", "between"])
def test_vertical_alignment_of_a_stack(valign) -> None:
    p = page(valign=valign)

    label = layout(p, [TextLine("A", 10), TextLine("B", 10)])

    a, b = (_texts_by_value(label)[t] for t in "AB")
    height = a.height
    if valign in ("top", "between"):
        assert a.y == p.margin
    if valign in ("bottom", "between"):
        assert b.y + height == p.height - p.margin
    if valign == "middle":
        assert a.y - p.margin == (p.height - p.margin) - (b.y + height)
    if valign != "between":
        assert b.y - a.y == height  # stacked tight
