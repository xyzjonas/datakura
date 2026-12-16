"""
HTML helpers of the outgoing e-mails: sanitising the user edited body, converting
legacy plain-text templates to HTML and the plain-text alternative of an HTML mail.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

import nh3

# what the rich text editor offers; no images (the logo is added by the sender),
# no styles / classes (mail clients differ), only safe link schemes
_ALLOWED_TAGS = {
    "p",
    "div",
    "br",
    "hr",
    "span",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "s",
    "strike",
    "h1",
    "h2",
    "h3",
    "h4",
    "ul",
    "ol",
    "li",
    "blockquote",
    "a",
}
_ALLOWED_ATTRIBUTES = {"a": {"href"}}
_ALLOWED_SCHEMES = {"http", "https", "mailto", "tel"}

_BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "ul", "ol", "blockquote", "hr"}


def sanitize_html(value: str) -> str:
    """Allowlist clean - scripts, event handlers, `javascript:` links, images go"""
    return nh3.clean(
        value,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        url_schemes=_ALLOWED_SCHEMES,
        link_rel="noopener noreferrer",
    )


def wrap_html_document(fragment: str, subject: str = "", lang: str = "cs") -> str:
    """
    The body fragment as a complete, table based HTML document (robust across mail
    clients). The fragment is intentionally HTML, subject / lang are plain text -> escaped.
    """
    title = html.escape(subject.strip() or "E-mail")
    # sanitised headings carry no attributes; clients differ in the default size
    fragment = re.sub(r"<h2>", '<h2 style="font-size:20px;">', fragment)
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{html.escape(lang, quote=True)}">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title>\n"
        "</head>\n"
        '<body style="margin:0; padding:0;">\n'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">\n'
        "<tr>\n"
        '<td style="padding:16px; font-family:Arial, Helvetica, sans-serif; font-size:14px;">\n'
        f"{fragment}\n"
        "</td>\n"
        "</tr>\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )


def plain_to_html(value: str) -> str:
    """Legacy plain text -> HTML: escaped, blank line = paragraph, newline = <br>"""
    paragraphs = re.split(r"\n\s*\n", value.replace("\r\n", "\n"))
    escaped = (html.escape(p.strip("\n")) for p in paragraphs if p.strip())
    return "".join(f"<p>{p.replace('\n', '<br>')}</p>" for p in escaped)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._links: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.parts.append("\n")
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n\n")
        elif tag == "a":
            self._links.append(dict(attrs).get("href"))

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n\n")
        elif tag == "a" and self._links:
            href = self._links.pop()
            text = "".join(self.parts[-1:])
            if href and href not in text and not href.startswith("mailto:"):
                self.parts.append(f" ({href})")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(value: str) -> str:
    """Plain-text alternative of an HTML mail"""
    extractor = _TextExtractor()
    extractor.feed(value)
    extractor.close()
    text = "".join(extractor.parts)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
