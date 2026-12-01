import pytest

from apps.warehouse.core.services import barcode_svg
from apps.warehouse.core.services.label_renderer import (
    DrawBarcode,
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
