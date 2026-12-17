"""ABRA Flexi XML export of invoices and credit notes."""

from datetime import date
from decimal import Decimal
from xml.etree import ElementTree as ET

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.api.routes.credit_notes import routes as credit_note_routes
from apps.warehouse.api.routes.invoices import routes as invoice_routes
from apps.warehouse.core.services.accounting_export.document import group_lines
from apps.warehouse.models.orders import CreditNoteState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    CreditNoteCustomerFactory,
    CreditNoteCustomerItemFactory,
    CreditNoteSupplierFactory,
    CreditNoteSupplierItemFactory,
    InboundOrderFactory,
    InboundOrderItemFactory,
    InvoiceFactory,
    InvoiceItemFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.product import (
    ProductTypeFactory,
    StockProductFactory,
)


@pytest.fixture
def invoice_client() -> TestClient:
    return TestClient(invoice_routes)


@pytest.fixture
def api_client() -> TestClient:
    """Full API: error handlers are registered on it."""
    return TestClient(api)


@pytest.fixture
def credit_client() -> TestClient:
    return TestClient(credit_note_routes)


def _xml(res) -> ET.Element:
    assert res.status_code == 200, res.content
    return ET.fromstring(res.content)


def _lines(root: ET.Element, tag: str) -> list[dict[str, str | None]]:
    return [
        {child.tag: child.text for child in line}
        for line in root.iter(f"{tag}-polozka")
    ]


def _product(account: str | None, rate: str = "21", name: str = "T"):
    type_ = ProductTypeFactory(
        name=name, tax_rate=Decimal(rate), analytical_account=account
    )
    return StockProductFactory(type=type_)


def _outbound_invoice(items: list[tuple], **kwargs):
    """items: (product, total_price[, is_returned])"""
    customer = CustomerFactory(code="CUST1", name="Acme")
    invoice = InvoiceFactory(customer=customer, **kwargs)
    for index, (product, total, *rest) in enumerate(items):
        InvoiceItemFactory(
            invoice=invoice,
            index=index,
            product_code=product.code,
            product_name=product.name,
            total_price=Decimal(total),
            unit_price=Decimal(total),
            is_returned=bool(rest and rest[0]),
        )
    return invoice


@pytest.mark.parametrize(
    "rows, expected",
    [
        ([], []),
        (
            [
                (Decimal("21"), "604", Decimal("10")),
                (Decimal("21"), "604", Decimal("5")),
            ],
            [("21", "604", "15")],
        ),
        # split by account and by rate
        (
            [
                (Decimal("21"), "604", Decimal("10")),
                (Decimal("21"), "601", Decimal("5")),
                (Decimal("12"), "604", Decimal("1")),
            ],
            [("12", "604", "1"), ("21", "601", "5"), ("21", "604", "10")],
        ),
        # blank account is one group with None, rows netting to zero vanish
        (
            [
                (Decimal("21"), "", Decimal("3")),
                (Decimal("21"), None, Decimal("2")),
                (Decimal("0"), "604", Decimal("4")),
                (Decimal("0"), "604", Decimal("-4")),
            ],
            [("21", None, "5")],
        ),
    ],
)
def test_group_lines(rows, expected) -> None:
    got = [
        (str(line.vat_rate), line.analytical_account, str(line.taxable_amount))
        for line in group_lines(rows)
    ]
    assert got == expected


def test_outbound_invoice_one_line_per_account_and_rate(db, invoice_client) -> None:
    goods_a = _product("604100", name="A")
    goods_b = _product("604100", name="B")
    goods_c = _product("604200", name="C")
    reduced = _product("604100", rate="12", name="R")
    invoice = _outbound_invoice(
        [
            (goods_a, "100.00"),
            (goods_b, "50.50"),
            (goods_c, "20.00"),
            (reduced, "10.00"),
            (goods_c, "5.00", True),  # returned goods are subtracted
        ],
        code="2026001",
        issued_date=date(2026, 1, 5),
        due_date=date(2026, 1, 19),
        taxable_supply_date=date(2026, 1, 5),
        currency="CZK",
    )

    res = invoice_client.get(f"/{invoice.code}/export")

    assert res.status_code == 200
    assert res["Content-Type"] == "application/xml"
    assert res["Content-Disposition"] == 'attachment; filename="2026001.xml"'
    root = _xml(res)
    assert root.tag == "winstrom"
    doc = root.find("faktura-vydana")
    assert doc is not None
    assert doc.findtext("kod") == "2026001"
    assert doc.findtext("typDokl") == "code:FAKTURA"
    assert doc.findtext("firma") == "code:CUST1"
    assert doc.findtext("datVyst") == "2026-01-05"
    assert doc.findtext("bezPolozek") == "false"
    lines = _lines(root, "faktura-vydana")
    assert [
        (line["szbDph"], line["zklDalUcet"], line["cenaMj"], line["typSzbDphK"])
        for line in lines
    ] == [
        ("12", "code:604100", "10.00", "typSzbDph.dphSniz"),
        ("21", "code:604100", "150.50", "typSzbDph.dphZakl"),
        ("21", "code:604200", "15.00", "typSzbDph.dphZakl"),
    ]
    assert {line["typCenyDphK"] for line in lines} == {"typCeny.bezDph"}


def test_missing_analytical_account_exports_line_without_account(
    db, invoice_client
) -> None:
    invoice = _outbound_invoice([(_product(None), "100.00")])

    lines = _lines(
        _xml(invoice_client.get(f"/{invoice.code}/export")), "faktura-vydana"
    )

    assert len(lines) == 1
    assert "zklDalUcet" not in lines[0]
    assert lines[0]["cenaMj"] == "100.00"


def test_invoice_item_of_unknown_product_gets_default_rate(db, invoice_client) -> None:
    invoice = InvoiceFactory(customer=CustomerFactory())
    InvoiceItemFactory(
        invoice=invoice, product_code="GONE", total_price=Decimal("10.00")
    )

    lines = _lines(
        _xml(invoice_client.get(f"/{invoice.code}/export")), "faktura-vydana"
    )

    assert [(line["szbDph"], line["cenaMj"]) for line in lines] == [("21", "10.00")]


def test_inbound_invoice_uses_order_items_and_debit_account(db, invoice_client) -> None:
    supplier = CustomerFactory(code="SUP1", name="Supplier", is_supplier=True)
    invoice = InvoiceFactory(
        supplier=supplier, customer=None, external_code="FV-123/45"
    )
    order = InboundOrderFactory(supplier=supplier, invoice=invoice)
    InboundOrderItemFactory(
        order=order,
        stock_product=_product("501000", name="P"),
        total_price=Decimal("80.00"),
    )
    InboundOrderItemFactory(
        order=order,
        stock_product=_product("501000", name="P"),
        total_price=Decimal("20.005"),
    )

    root = _xml(invoice_client.get(f"/{invoice.code}/export"))

    doc = root.find("faktura-prijata")
    assert doc is not None
    assert root.find("faktura-vydana") is None
    assert doc.findtext("firma") == "code:SUP1"
    assert doc.findtext("cisDosle") == "FV-123/45"
    assert doc.findtext("varSym") == "12345"
    assert doc.find("typUcOp") is None
    lines = _lines(root, "faktura-prijata")
    assert [(line["zklMdUcet"], line["cenaMj"]) for line in lines] == [
        ("code:501000", "100.01")
    ]
    assert "zklDalUcet" not in lines[0]


def test_partner_is_exported_to_address_book(db, invoice_client) -> None:
    invoice = _outbound_invoice([(_product("604"), "1.00")])

    root = _xml(invoice_client.get(f"/{invoice.code}/export"))

    book = root.find("adresar")
    assert book is not None
    assert book.get("update") == "ignore"
    assert book.findtext("kod") == "CUST1"
    assert list(root)[0] is book


def test_export_unknown_invoice_404(db, api_client) -> None:
    assert api_client.get("/invoices/NOPE/export").status_code == 404


def test_export_unknown_system_422(db, invoice_client) -> None:
    invoice = _outbound_invoice([(_product("604"), "1.00")])

    assert invoice_client.get(f"/{invoice.code}/export?system=nope").status_code == 422


def test_export_invoice_without_items_has_no_lines(db, invoice_client) -> None:
    invoice = InvoiceFactory(customer=CustomerFactory())

    root = _xml(invoice_client.get(f"/{invoice.code}/export"))

    assert _lines(root, "faktura-vydana") == []


def test_issued_credit_note_negative_lines_and_link(db, credit_client) -> None:
    customer = CustomerFactory(code="CUST1")
    invoice = InvoiceFactory(customer=customer, code="2026007")
    order = OutboundOrderFactory(customer=customer, invoice=invoice)
    note = CreditNoteCustomerFactory(
        order=order,
        state=CreditNoteState.CONFIRMED,
        confirmed_date=date(2026, 2, 1),
        reason="Damaged",
    )
    for account in ("604100", "604100", "604200"):
        CreditNoteCustomerItemFactory(
            credit_note=note,
            stock_product=_product(account, name=f"T{account}"),
            amount=Decimal("1"),
            unit_price=Decimal("10"),
        )

    res = credit_client.get(f"/issued/{note.code}/export")

    root = _xml(res)
    doc = root.find("faktura-vydana")
    assert doc is not None
    assert doc.findtext("typDokl") == "code:DOBROPIS"
    assert doc.findtext("popis") == "Damaged"
    assert doc.findtext("vytvor-vazbu-dobropis/dobropisovanyDokl") == "code:2026007"
    assert [
        (line["zklDalUcet"], line["cenaMj"]) for line in _lines(root, "faktura-vydana")
    ] == [
        ("code:604100", "-20.00"),
        ("code:604200", "-10.00"),
    ]


def test_received_credit_note_has_no_link(db, credit_client) -> None:
    supplier = CustomerFactory(code="SUP1", is_supplier=True)
    invoice = InvoiceFactory(supplier=supplier)
    order = InboundOrderFactory(supplier=supplier, invoice=invoice)
    note = CreditNoteSupplierFactory(
        order=order, state=CreditNoteState.CONFIRMED, confirmed_date=date(2026, 2, 1)
    )
    CreditNoteSupplierItemFactory(
        credit_note=note,
        stock_product=_product("501"),
        amount=Decimal("1"),
        unit_price=Decimal("-10"),  # already negative stays negative
    )

    root = _xml(credit_client.get(f"/received/{note.code}/export"))

    doc = root.find("faktura-prijata")
    assert doc is not None
    assert doc.find("vytvor-vazbu-dobropis") is None
    assert [
        (line["zklMdUcet"], line["cenaMj"]) for line in _lines(root, "faktura-prijata")
    ] == [("code:501", "-10.00")]


@pytest.mark.parametrize("state", [CreditNoteState.WAITING, CreditNoteState.REJECTED])
def test_unconfirmed_credit_note_cannot_be_exported(db, api_client, state) -> None:
    note = CreditNoteCustomerFactory(state=state)

    res = api_client.get(f"/credit-notes/issued/{note.code}/export")

    assert res.status_code == 422


@pytest.mark.parametrize("direction", ["issued", "received", "nope"])
def test_export_unknown_credit_note(db, api_client, direction) -> None:
    expected = 422 if direction == "nope" else 404
    res = api_client.get(f"/credit-notes/{direction}/MISSING/export")
    assert res.status_code == expected


def test_export_rejects_invoice_without_duzp(db, api_client) -> None:
    invoice = _outbound_invoice(
        [(_product("604100"), "10.00")], taxable_supply_date=None
    )

    res = api_client.get(f"/invoices/{invoice.code}/export")

    assert res.status_code == 400
    assert invoice.code in res.content.decode()


def test_bulk_export_is_all_or_nothing_without_duzp(db, api_client) -> None:
    good = _outbound_invoice([(_product("604100"), "10.00")], code="OK1")
    bad = _outbound_invoice(
        [(_product("604100"), "10.00")], code="BAD1", taxable_supply_date=None
    )

    res = api_client.post("/invoices/export", json={"codes": [good.code, bad.code]})

    assert res.status_code == 400
    body = res.content.decode()
    assert "BAD1" in body
    assert "OK1" not in body
