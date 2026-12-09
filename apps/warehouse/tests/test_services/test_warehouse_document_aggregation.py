"""Výdejka / příjemka print products (aggregated), not every single warehouse item."""

from decimal import Decimal

import pytest

from apps.warehouse.core.services.document_data import SPECS
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.tests.factories.certification import CertificationFactory
from apps.warehouse.tests.factories.order import OutboundOrderItemFactory
from apps.warehouse.tests.factories.packaging import BatchFactory, PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    InboundWarehouseOrderItemFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseOrderOutFactory,
)


def _issue_note(*lines):
    """lines: (product, amount, index, origin) -> the built document's rows"""
    note = WarehouseOrderOutFactory.it()
    for product, amount, index, origin in lines:
        OutboundWarehouseOrderItemFactory(
            warehouse_order=note,
            stock_product=product,
            source_order_item=OutboundOrderItemFactory(
                order=note.order, stock_product=product
            ),
            amount=amount,
            index=index,
            required_origin_country=origin,
        )
    return SPECS[DocumentTarget.ISSUE_NOTE].build(note.code).items


def _receipt(*lines):
    """lines: (product, amount, index, origin, unit_price)"""
    receipt = InboundWarehouseOrderFactory.it()
    for product, amount, index, origin, price in lines:
        InboundWarehouseOrderItemFactory(
            warehouse_order=receipt,
            stock_product=product,
            amount=amount,
            index=index,
            origin_country=origin,
            unit_price_at_receipt=price,
        )
    return SPECS[DocumentTarget.GOODS_RECEIPT].build(receipt.code).items


@pytest.fixture
def a(db):
    return StockProductFactory()


@pytest.fixture
def b(db):
    return StockProductFactory()


def test_issue_note_merges_same_product_and_requirement(a) -> None:
    rows = _issue_note((a, 3, 0, None), (a, 2, 1, None), (a, 5, 2, None))

    assert len(rows) == 1
    assert rows[0]["amount"] == Decimal("10")
    assert rows[0]["index"] == 1


def test_issue_note_keeps_different_requirements_apart(a) -> None:
    rows = _issue_note((a, 1, 0, "CZ"), (a, 2, 1, "DE"), (a, 4, 2, "CZ"))

    assert [(r["origin_country"], r["amount"]) for r in rows] == [
        ("CZ", Decimal("5")),
        ("DE", Decimal("2")),
    ]


def test_issue_note_follows_parent_order_and_renumbers(a, b) -> None:
    # b is first in the parent order, a's second line merges into a's first
    rows = _issue_note((a, 1, 5, None), (b, 1, 2, None), (a, 1, 9, None))

    assert [(r["product_code"], r["index"]) for r in rows] == [
        (b.code, 1),
        (a.code, 2),
    ]


def test_issue_note_without_items_is_empty(db) -> None:
    assert _issue_note() == []


def test_goods_receipt_merges_and_sums_prices(a) -> None:
    rows = _receipt((a, 2, 0, None, 10), (a, 3, 1, None, 10))

    assert len(rows) == 1
    assert rows[0]["amount"] == Decimal("5")
    assert rows[0]["total_price"] == Decimal("50")


@pytest.mark.parametrize(
    "first, second",
    [
        ((None, 10), ("CZ", 10)),  # origin differs
        ((None, 10), (None, 12)),  # unit price differs
    ],
)
def test_goods_receipt_keeps_different_lines_apart(a, first, second) -> None:
    rows = _receipt((a, 1, 0, *first), (a, 1, 1, *second))

    assert len(rows) == 2
    assert [r["index"] for r in rows] == [1, 2]


def test_summaries_count_aggregated_rows(a, b) -> None:
    note = WarehouseOrderOutFactory.it()
    for product, index in ((a, 0), (a, 1), (b, 2)):
        OutboundWarehouseOrderItemFactory(
            warehouse_order=note,
            stock_product=product,
            source_order_item=OutboundOrderItemFactory(
                order=note.order, stock_product=product
            ),
            amount=2,
            index=index,
        )

    summaries = SPECS[DocumentTarget.ISSUE_NOTE].build(note.code).summaries

    assert summaries["items_count"] == 2
    assert summaries["total_quantity"] == Decimal("6")


def _requirement_note(product, *lines):
    """lines: (amount, index, package_type_name | None, certification_code | None)"""
    note = WarehouseOrderOutFactory.it()
    for amount, index, package_type, cert in lines:
        OutboundWarehouseOrderItemFactory(
            warehouse_order=note,
            stock_product=product,
            source_order_item=OutboundOrderItemFactory(
                order=note.order, stock_product=product
            ),
            amount=amount,
            index=index,
            desired_package_type=(
                PackageTypeFactory(name=package_type) if package_type else None
            ),
            desired_batch=(
                BatchFactory(certification=CertificationFactory(code=cert))
                if cert
                else None
            ),
        )
    return SPECS[DocumentTarget.ISSUE_NOTE].build(note.code).items


def test_issue_note_exposes_certification_and_package_type_columns() -> None:
    keys = {f.key: f.label for f in SPECS[DocumentTarget.ISSUE_NOTE].item_columns}

    assert keys["certification"] == "Certifikace"
    assert keys["package_type"] == "Typ balení"
    assert "certification" not in {
        f.key for f in SPECS[DocumentTarget.GOODS_RECEIPT].item_columns
    }


@pytest.mark.parametrize(
    "package_type, cert, expected",
    [
        ("B0100", "ISO-9001", ("B0100", "ISO-9001")),
        (None, "ISO-9001", (None, "ISO-9001")),
        ("B0200", None, ("B0200", None)),
        (None, None, (None, None)),
    ],
)
def test_issue_note_carries_package_type_and_certification(
    a, package_type, cert, expected
) -> None:
    rows = _requirement_note(a, (1, 0, package_type, cert))

    assert (rows[0]["package_type"], rows[0]["certification"]) == expected


def test_issue_note_keeps_lines_with_different_certifications_apart(a) -> None:
    rows = _requirement_note(
        a, (1, 0, None, "ISO-1"), (2, 1, None, "ISO-2"), (4, 2, None, "ISO-1")
    )

    assert [(r["certification"], r["amount"]) for r in rows] == [
        ("ISO-1", Decimal("5")),
        ("ISO-2", Decimal("2")),
    ]


def test_issue_note_keeps_lines_with_different_package_types_apart(a) -> None:
    rows = _requirement_note(
        a, (1, 0, "B0100", None), (2, 1, "B0200", None), (4, 2, "B0100", None)
    )

    assert [(r["package_type"], r["amount"]) for r in rows] == [
        ("B0100", Decimal("5")),
        ("B0200", Decimal("2")),
    ]
