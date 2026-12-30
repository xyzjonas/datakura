"""Non-physical order rows (fees, packaging, services) on the delivery note."""

import pytest

from apps.warehouse.core.services.document_data import SPECS
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    WarehouseOrderOutFactory,
)


def _rows(code: str) -> list[dict]:
    return SPECS[DocumentTarget.DELIVERY_NOTE].build(code).items


def _item(order, index: int, *, non_physical: bool = False, **kwargs):
    return OutboundOrderItemFactory(
        order=order,
        index=index,
        stock_product=StockProductFactory(
            type__name="Fee" if non_physical else "Goods",
            type__non_physical=non_physical,
        ),
        **kwargs,
    )


@pytest.mark.django_db
def test_non_physical_rows_are_printed_in_index_order() -> None:
    order = OutboundOrderFactory.it()
    goods = _item(order, 0)
    _item(order, 1, non_physical=True)
    more_goods = _item(order, 2)
    note = WarehouseOrderOutFactory.it(order=order)
    for source in (goods, more_goods):
        OutboundWarehouseOrderItemFactory.it(
            warehouse_order=note, source_order_item=source
        )

    rows = _rows(note.code)

    assert [r["index"] for r in rows] == [1, 2, 3]
    assert [r["non_physical"] for r in rows] == [False, True, False]


@pytest.mark.django_db
def test_order_without_non_physical_rows_is_unchanged() -> None:
    order = OutboundOrderFactory.it()
    note = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=note, source_order_item=_item(order, 0)
    )

    assert [r["index"] for r in _rows(note.code)] == [1]


@pytest.mark.django_db
def test_only_non_physical_rows() -> None:
    order = OutboundOrderFactory.it()
    _item(order, 0, non_physical=True)
    note = WarehouseOrderOutFactory.it(order=order)

    assert [r["index"] for r in _rows(note.code)] == [1]


@pytest.mark.django_db
def test_returned_non_physical_row_is_excluded() -> None:
    order = OutboundOrderFactory.it()
    sold = _item(order, 0, non_physical=True, amount=1)
    _item(order, 1, non_physical=True, amount=1, is_returned=True, returned_from=sold)
    note = WarehouseOrderOutFactory.it(order=order)

    assert _rows(note.code) == []


@pytest.mark.parametrize(
    "first_state, expect_on_second",
    [
        (OutboundWarehouseOrderState.DRAFT, False),
        (OutboundWarehouseOrderState.CANCELLED, True),
    ],
)
@pytest.mark.django_db
def test_split_order_prints_non_physical_rows_on_first_note_only(
    first_state, expect_on_second
) -> None:
    order = OutboundOrderFactory.it()
    goods_a = _item(order, 0)
    goods_b = _item(order, 1)
    fee = _item(order, 2, non_physical=True)
    first = WarehouseOrderOutFactory.it(order=order, state=first_state)
    second = WarehouseOrderOutFactory.it(order=order)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=first, source_order_item=goods_a
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=second, source_order_item=goods_b
    )

    on_first = [r["index"] for r in _rows(first.code)]
    on_second = [r["index"] for r in _rows(second.code)]

    assert (fee.index + 1 in on_second) is expect_on_second
    assert (fee.index + 1 in on_first) is not expect_on_second


@pytest.mark.django_db
def test_order_code_print_lists_everything_once() -> None:
    order = OutboundOrderFactory.it()
    _item(order, 0)
    _item(order, 1, non_physical=True)

    assert [r["index"] for r in _rows(order.code)] == [1, 2]
