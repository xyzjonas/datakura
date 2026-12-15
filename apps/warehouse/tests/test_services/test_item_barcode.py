"""Item barcode ("čárový kód položky") - the code scanned to find the warehouse item."""

import pytest

from apps.warehouse.core.services.document_data import SPECS, _item_barcode
from apps.warehouse.core.services.label_templates import label_template_service
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.label_template import LabelTarget
from apps.warehouse.models.warehouse import TrackingLevel
from apps.warehouse.tests.factories.order import OutboundOrderItemFactory
from apps.warehouse.tests.factories.packaging import BatchFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    InboundWarehouseOrderItemFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseOrderOutFactory,
)

S, P, B, F = (
    TrackingLevel.SERIALIZED_PIECE,
    TrackingLevel.SERIALIZED_PACKAGE,
    TrackingLevel.BATCH,
    TrackingLevel.FUNGIBLE,
)


@pytest.mark.parametrize(
    "level, own, batch, product, expected",
    [
        (S, "OWN", "BATCH", "EAN", "OWN"),
        (P, "OWN", "BATCH", "EAN", "OWN"),
        (B, "OWN", "BATCH", "EAN", "BATCH"),
        (F, "OWN", "BATCH", "EAN", "EAN"),
        (None, None, "BATCH", "EAN", "BATCH"),  # not picked yet, batch requested
        (None, None, None, "EAN", "EAN"),
        # a missing code is never replaced by another level's one
        (S, None, "BATCH", "EAN", None),
        (B, "OWN", None, "EAN", None),
        (F, "OWN", "BATCH", None, None),
    ],
)
def test_item_barcode_by_tracking_level(level, own, batch, product, expected) -> None:
    assert _item_barcode(level, own=own, batch=batch, product=product) == expected


@pytest.mark.parametrize("target", list(DocumentTarget))
def test_item_barcode_is_not_a_document_column(target) -> None:
    """Documents list products; the unique item codes are for the scanner / labels"""
    assert "item_barcode" not in SPECS[target].fields_of("items")


@pytest.mark.parametrize(
    "target", [DocumentTarget.GOODS_RECEIPT, DocumentTarget.ISSUE_NOTE]
)
def test_item_barcode_is_offered_for_warehouse_labels(target) -> None:
    assert "item_barcode" in {f.key for f in SPECS[target].label_columns}


@pytest.fixture
def product(db):
    product = StockProductFactory()
    product.attach_barcode("8590000000011", is_primary=True)
    return product


def _receipt_item(product, level, *, batch_barcode=None, own=None):
    receipt = InboundWarehouseOrderFactory.it()
    line = InboundWarehouseOrderItemFactory(
        warehouse_order=receipt,
        stock_product=product,
        tracking_level=level,
        batch_barcode=batch_barcode,
        index=0,
    )
    item = WarehouseItemFactory.it(
        order_in=receipt,
        source_order_item=line,
        stock_product=product,
        tracking_level=level,
        amount=1,
    )
    if own:
        item.attach_barcode(own, is_primary=True)
    return receipt, SPECS[DocumentTarget.GOODS_RECEIPT].build_for_labels(
        receipt.code
    ).items[0]


@pytest.mark.parametrize(
    "level, expected",
    [
        (S, "SER-1"),
        (P, "SER-1"),
        (B, "BATCH-1"),
        (F, "8590000000011"),
    ],
)
def test_goods_receipt_item_barcode(product, level, expected) -> None:
    _, row = _receipt_item(product, level, batch_barcode="BATCH-1", own="SER-1")

    assert row["item_barcode"] == expected


def test_goods_receipt_serialized_without_own_barcode_is_empty(product) -> None:
    _, row = _receipt_item(product, S, batch_barcode="BATCH-1")

    assert row["item_barcode"] is None


def _issue_row(product, level, *, picked: bool, batch=None, own=None):
    warehouse_item = None
    if picked:
        warehouse_item = WarehouseItemFactory.it(
            stock_product=product, tracking_level=level, amount=1, batch=batch
        )
        if own:
            warehouse_item.attach_barcode(own, is_primary=True)
    note = WarehouseOrderOutFactory.it()
    OutboundWarehouseOrderItemFactory(
        warehouse_order=note,
        stock_product=product,
        source_order_item=OutboundOrderItemFactory(
            order=note.order, stock_product=product
        ),
        warehouse_item=warehouse_item,
        desired_batch=batch if not picked else None,
        index=0,
    )
    return SPECS[DocumentTarget.ISSUE_NOTE].build_for_labels(note.code).items[0]


@pytest.mark.parametrize(
    "level, expected",
    [(S, "SER-1"), (P, "SER-1"), (B, "BATCH-1"), (F, "8590000000011")],
)
def test_issue_note_picked_item_barcode(product, level, expected) -> None:
    batch = BatchFactory.it()
    batch.attach_barcode("BATCH-1", is_primary=True)

    row = _issue_row(product, level, picked=True, batch=batch, own="SER-1")

    assert row["item_barcode"] == expected


@pytest.mark.parametrize(
    "with_batch, expected", [(True, "BATCH-1"), (False, "8590000000011")]
)
def test_issue_note_unpicked_item_barcode(product, with_batch, expected) -> None:
    batch = None
    if with_batch:
        batch = BatchFactory.it()
        batch.attach_barcode("BATCH-1", is_primary=True)

    row = _issue_row(product, F, picked=False, batch=batch)

    assert row["item_barcode"] == expected


def test_label_is_printed_with_the_item_barcode(product) -> None:
    receipt, _ = _receipt_item(product, S, own="SER-1")
    layout, _ = label_template_service.get_layout(LabelTarget.GOODS_RECEIPT)
    assert layout.sections[1].columns[0]
    layout.sections[1].columns[0][0].key = "item_barcode"

    zpl = label_template_service.render_preview(
        LabelTarget.GOODS_RECEIPT, receipt.code, 1, layout
    ).zpl

    assert "^FD>:SER-1^FS" in zpl
