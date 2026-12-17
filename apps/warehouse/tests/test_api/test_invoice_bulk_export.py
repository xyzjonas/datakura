"""Invoice list paid filters and the bulk ABRA export."""

from datetime import date, timedelta
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.core.services.accounting_export.service import (
    MAX_BULK_EXPORT_INVOICES,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    InvoiceItemFactory,
    OutboundOrderFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(api)


def _outbound(code: str, **kwargs):
    customer = CustomerFactory()
    invoice = InvoiceFactory(code=code, customer=customer, **kwargs)
    OutboundOrderFactory(customer=customer, invoice=invoice)
    InvoiceItemFactory(invoice=invoice)
    return invoice


def _inbound(code: str, **kwargs):
    supplier = CustomerFactory(is_supplier=True)
    invoice = InvoiceFactory(code=code, supplier=supplier, customer=None, **kwargs)
    InboundOrderFactory(supplier=supplier, invoice=invoice)
    return invoice


def _get(client: TestClient, direction: str, query: dict):
    return client.get(f"/invoices/{direction}?{urlencode(query)}")


def _codes(res) -> set[str]:
    assert res.status_code == 200, res.content
    return {row["code"] for row in res.json()["data"]}


@pytest.mark.parametrize(
    "query, expected",
    [
        ({}, {"a", "b", "c", "d", "e", "f"}),
        # inclusive range boundaries, unpaid excluded
        ({"paid_from": "2026-01-31"}, {"b", "c", "d"}),
        ({"paid_to": "2026-01-01"}, {"a", "e"}),
        ({"paid_from": "2026-01-01", "paid_to": "2026-01-31"}, {"a", "b"}),
        ({"paid_from": "2026-02-02"}, {"d"}),
        # accounting month: first/last day included, neighbours not
        ({"paid_month": "2026-01"}, {"a", "b"}),
        ({"paid_month": "2026-02"}, {"c", "d"}),
        ({"paid_month": "2028-02"}, set()),
        # year edges
        ({"paid_year": 2025}, {"e"}),
        ({"paid_year": 2026}, {"a", "b", "c", "d"}),
        # state
        ({"paid_state": "paid"}, {"a", "b", "c", "d", "e"}),
        ({"paid_state": "unpaid"}, {"f"}),
        ({"paid_state": "overdue"}, {"f"}),
        # combinations
        ({"paid_year": 2026, "paid_month": "2026-02"}, {"c", "d"}),
        ({"paid_state": "unpaid", "paid_year": 2026}, set()),
        ({"paid_month": "2026-01", "paid_from": "2026-01-31"}, {"b"}),
    ],
)
def test_outbound_list_paid_filters(db, client, query, expected) -> None:
    due = date(2020, 1, 1)
    for code, paid in {
        "a": date(2026, 1, 1),
        "b": date(2026, 1, 31),
        "c": date(2026, 2, 1),
        "d": date(2026, 2, 28),
        "e": date(2025, 12, 31),
        "f": None,
    }.items():
        _outbound(code, paid_date=paid, due_date=due)

    assert _codes(_get(client, "outbound", query)) == expected


@pytest.mark.parametrize(
    "due_offset, paid, overdue",
    [
        (-1, False, True),
        (0, False, False),  # due today is not overdue yet
        (1, False, False),
        (-1, True, False),  # paid invoices are never overdue
    ],
)
def test_overdue_state(db, client, due_offset, paid, overdue) -> None:
    today = timezone.localdate()
    _outbound(
        "x",
        due_date=today + timedelta(days=due_offset),
        paid_date=today if paid else None,
    )
    res = _get(client, "outbound", {"paid_state": "overdue"})
    assert (_codes(res) == {"x"}) is overdue


def test_inbound_list_uses_same_filters(db, client) -> None:
    _inbound("in-1", paid_date=date(2026, 3, 5))
    _inbound("in-2", paid_date=None)
    _outbound("out-1", paid_date=date(2026, 3, 5))

    assert _codes(_get(client, "inbound", {"paid_month": "2026-03"})) == {"in-1"}
    assert _codes(_get(client, "inbound", {"paid_state": "unpaid"})) == {"in-2"}


@pytest.mark.parametrize(
    "query",
    [{"paid_month": "2026-13"}, {"paid_month": "leden"}, {"paid_month": "2026-1-1"}],
)
def test_invalid_paid_month_is_400(db, client, query) -> None:
    _outbound("a", paid_date=date(2026, 1, 1))
    assert _get(client, "outbound", query).status_code == 400


@pytest.mark.parametrize(
    "query", [{"paid_state": "nope"}, {"paid_year": "abc"}, {"paid_from": "yesterday"}]
)
def test_invalid_filter_values_rejected(db, client, query) -> None:
    assert _get(client, "outbound", query).status_code == 422


def _doc_codes(res) -> list[str | None]:
    assert res.status_code == 200, res.content
    root = ET.fromstring(res.content)
    return [
        doc.findtext("kod") or doc.findtext("cisDosle")
        for tag in ("faktura-vydana", "faktura-prijata")
        for doc in root.iter(tag)
    ]


def test_export_by_codes_mixed_directions_and_duplicates(db, client) -> None:
    _outbound("out-1")
    _outbound("out-2")
    _inbound("in-1", external_code="EXT-IN-1")

    res = client.post(
        "/invoices/export", json={"codes": ["out-1", "in-1", "out-1", "out-2"]}
    )

    assert res.status_code == 200
    assert res["Content-Disposition"].startswith('attachment; filename="abra-export-')
    assert res["Content-Disposition"].endswith('.xml"')
    root = ET.fromstring(res.content)
    assert len(list(root.iter("faktura-vydana"))) == 2
    assert len(list(root.iter("faktura-prijata"))) == 1


def test_export_by_filters(db, client) -> None:
    _outbound("a", paid_date=date(2026, 1, 10))
    _outbound("b", paid_date=date(2026, 1, 20))
    _outbound("c", paid_date=date(2026, 2, 20))
    _inbound("in-1", paid_date=date(2026, 1, 15))

    res = client.post(
        "/invoices/export",
        json={"filters": {"direction": "outbound", "paid_month": "2026-01"}},
    )

    root = ET.fromstring(res.content)
    assert len(list(root.iter("faktura-vydana"))) == 2
    assert root.find("faktura-prijata") is None


@pytest.mark.parametrize(
    "body, status",
    [
        ({"codes": []}, 422),
        ({}, 422),
        ({"codes": ["MISSING"]}, 404),
        ({"codes": ["out-1", "MISSING"]}, 404),
        ({"codes": ["out-1"], "filters": {"direction": "outbound"}}, 422),
        ({"filters": {"direction": "outbound", "paid_year": 1999}}, 422),
        ({"filters": {"direction": "inbound"}}, 422),  # no inbound invoices
        ({"filters": {"direction": "outbound", "paid_month": "bad"}}, 400),
        ({"filters": {"direction": "sideways"}}, 422),
    ],
)
def test_export_errors(db, client, body, status) -> None:
    _outbound("out-1", paid_date=date(2026, 1, 1))
    res = client.post("/invoices/export", json=body)
    assert res.status_code == status
    assert b"<?xml" not in res.content


def test_export_too_many_codes(db, client) -> None:
    codes = [f"c-{i}" for i in range(MAX_BULK_EXPORT_INVOICES + 1)]
    res = client.post("/invoices/export", json={"codes": codes})
    assert res.status_code == 422


def test_export_route_not_shadowed_by_invoice_code(db, client) -> None:
    """POST /export must not be taken for an invoice code route."""
    _outbound("out-1")
    assert client.post("/invoices/export", json={"codes": ["out-1"]}).status_code == 200
