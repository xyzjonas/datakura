"""ABRA Flexi (winstrom XML) exporter: https://podpora.flexibee.eu/cs/collections/2681949-podpora-flexi-xml"""

import re
from decimal import Decimal
from xml.etree import ElementTree as ET

from .document import ExportDocument, ExportLine

CONTENT_TYPE = "application/xml"
FILE_EXTENSION = "xml"

SALES_ACCOUNTING_OPERATION = "code:TRŽBA ZBOŽÍ"


def _vat_type(rate: Decimal) -> str:
    """Czech VAT slots: 21 % basic, 12/15 % reduced, 10 % 2nd reduced, 0 % exempt."""
    if rate <= 0:
        return "typSzbDph.dphOsv"
    if rate >= 20:
        return "typSzbDph.dphZakl"
    if rate >= 12:
        return "typSzbDph.dphSniz"
    return "typSzbDph.dphSniz2"


def _amount(value: Decimal) -> str:
    return f"{value:.2f}"


def _rate(value: Decimal) -> str:
    return f"{value:f}" if value == value.to_integral() else f"{value.normalize():f}"


def _variable_symbol(*candidates: str | None) -> str:
    """Czech variable symbols are numeric, max 10 digits."""
    for candidate in candidates:
        digits = re.sub(r"\D", "", candidate or "")
        if digits:
            return digits[-10:]
    return ""


def _add(parent: ET.Element, tag: str, value: str | None) -> ET.Element | None:
    text = (value or "").strip()
    if not text:
        return None
    element = ET.SubElement(parent, tag)
    element.text = text
    return element


def _signed(document: ExportDocument) -> list[ExportLine]:
    """Flexi wants credit note amounts negative; flip the whole note if it is positive."""
    if document.kind != "credit_note":
        return document.lines
    total = sum((line.taxable_amount for line in document.lines), Decimal("0"))
    if total <= 0:
        return document.lines
    return [
        ExportLine(
            line.vat_rate, line.analytical_account, -line.taxable_amount, line.name
        )
        for line in document.lines
    ]


def _line(parent: ET.Element, document: ExportDocument, line: ExportLine) -> None:
    tag = "faktura-prijata-polozka" if document.incoming else "faktura-vydana-polozka"
    item = ET.SubElement(parent, tag)
    _add(item, "nazev", line.name or document.description or document.code)
    _add(item, "mnozMj", "1")
    # always the taxable amount, Flexi derives the VAT
    _add(item, "typCenyDphK", "typCeny.bezDph")
    _add(item, "cenaMj", _amount(line.taxable_amount))
    _add(item, "typSzbDphK", _vat_type(line.vat_rate))
    _add(item, "szbDph", _rate(line.vat_rate))
    if line.analytical_account:
        # an incoming document books the cost (debit), an outgoing one the revenue (credit)
        account_tag = "zklMdUcet" if document.incoming else "zklDalUcet"
        _add(item, "kopZklMdUcet" if document.incoming else "kopZklDalUcet", "false")
        _add(item, account_tag, f"code:{line.analytical_account}")


def _document(root: ET.Element, document: ExportDocument) -> None:
    credit = document.kind == "credit_note"
    element = ET.SubElement(
        root, "faktura-prijata" if document.incoming else "faktura-vydana"
    )
    _add(element, "kod", document.code)
    _add(element, "typDokl", "code:DOBROPIS" if credit else "code:FAKTURA")
    if document.incoming:
        _add(element, "cisDosle", document.external_code)
    _add(
        element,
        "varSym",
        _variable_symbol(
            document.external_code if document.incoming else None, document.code
        ),
    )
    for tag, value in (
        ("datVyst", document.issued_date),
        ("duzpPuv", document.taxable_supply_date),
        ("datSplat", document.due_date),
    ):
        _add(element, tag, value.isoformat() if value else None)
    _add(element, "mena", f"code:{document.currency}")
    if not document.incoming:
        _add(element, "typUcOp", SALES_ACCOUNTING_OPERATION)

    partner = document.partner
    if partner:
        _add(element, "firma", f"code:{partner.code}")
        _add(element, "nazFirmy", partner.name)
        _add(element, "ulice", partner.street)
        _add(element, "mesto", partner.city)
        _add(element, "psc", partner.postal_code)
        _add(element, "ic", partner.identification)
        _add(element, "dic", partner.tax_identification)

    _add(element, "popis", (document.description or "")[:255])
    _add(element, "poznam", document.note)
    _add(element, "bezPolozek", "false")
    items = ET.SubElement(element, "polozkyFaktury", removeAll="true")
    for line in _signed(document):
        _line(items, document, line)

    if credit and not document.incoming and document.parent_code:
        link = ET.SubElement(element, "vytvor-vazbu-dobropis")
        _add(link, "dobropisovanyDokl", f"code:{document.parent_code}")


def _address_book(root: ET.Element, document: ExportDocument) -> None:
    partner = document.partner
    if not partner:
        return
    # update="ignore": an existing address-book record stays untouched
    element = ET.SubElement(root, "adresar", update="ignore")
    _add(element, "id", f"code:{partner.code}")
    _add(element, "kod", partner.code)
    _add(element, "nazev", partner.name)
    _add(element, "ulice", partner.street)
    _add(element, "mesto", partner.city)
    _add(element, "psc", partner.postal_code)
    _add(element, "ic", partner.identification)
    _add(element, "dic", partner.tax_identification)
    state = partner.state.strip()
    if len(state) == 2 and state.isalpha():
        _add(element, "stat", f"code:{state.upper()}")


def export_documents(documents: list[ExportDocument]) -> bytes:
    root = ET.Element("winstrom", version="1.0")
    seen: set[str] = set()
    for document in documents:
        if document.partner and document.partner.code not in seen:
            seen.add(document.partner.code)
            _address_book(root, document)
    for document in documents:
        _document(root, document)
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
