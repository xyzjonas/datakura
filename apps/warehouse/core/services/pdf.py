import time

from loguru import logger

PDF_MAGIC = b"%PDF"


class PdfRenderError(Exception):
    """WeasyPrint failed or produced nothing usable"""


def _validate(pdf: bytes | None, label: str) -> bytes:
    if not pdf:
        raise PdfRenderError(f"PDF render of '{label}' produced no output")
    if not pdf.startswith(PDF_MAGIC):
        raise PdfRenderError(f"PDF render of '{label}' produced an invalid file")
    return pdf


def print_html_to_pdf(content_html: str, label: str = "document") -> bytes:
    """HTML -> PDF bytes. Logs every run, raises `PdfRenderError` on failure / no output"""
    logger.info("WeasyPrint render of '{}' started", label)
    started = time.monotonic()
    try:
        # lazy import if requried binaries are missing
        from weasyprint import HTML  # type: ignore

        pdf = _validate(HTML(string=content_html).write_pdf(), label)
    except PdfRenderError:
        logger.exception("WeasyPrint render of '{}' returned no valid PDF", label)
        raise
    except Exception as exc:
        logger.exception("WeasyPrint render of '{}' crashed", label)
        raise PdfRenderError(f"PDF render of '{label}' failed: {exc}") from exc
    logger.info(
        "WeasyPrint render of '{}' done in {:.2f}s, {} bytes",
        label,
        time.monotonic() - started,
        len(pdf),
    )
    return pdf


def free_space_below(content_html: str, css_class: str, label: str = "document") -> int:
    """Pixels between the bottom of the last element with `css_class` and the bottom of
    the printable area of the page it ends up on (0 when it is not in the document).

    Lets a footer be pushed to the bottom of the last page (CSS cannot do this across
    page breaks), the document is laid out once and measured.
    """
    logger.info("WeasyPrint layout measurement of '{}' started", label)
    started = time.monotonic()
    try:
        from weasyprint import HTML  # type: ignore

        gap = _measure(HTML(string=content_html).render().pages, css_class)
    except Exception as exc:
        logger.exception("WeasyPrint layout measurement of '{}' crashed", label)
        raise PdfRenderError(f"PDF layout of '{label}' failed: {exc}") from exc
    logger.info(
        "WeasyPrint layout measurement of '{}' done in {:.2f}s (gap {})",
        label,
        time.monotonic() - started,
        gap,
    )
    return gap


def _measure(pages, css_class: str) -> int:
    if not pages:
        return 0
    page = pages[-1]._page_box  # noqa: SLF001 - the layout tree is the only source
    found = None
    for box in page.descendants():
        classes = getattr(box.element, "attrib", {}).get("class", "").split()
        if box.element is not None and css_class in classes:
            found = box
    if found is None:
        return 0
    area_bottom = page.content_box_y() + page.height
    return max(0, int(area_bottom - (found.position_y + found.margin_height())))
