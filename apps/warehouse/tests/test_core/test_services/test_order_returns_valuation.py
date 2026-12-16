"""Returned goods are valued at the cost they were shipped for, not at today's average."""

from decimal import Decimal

import pytest

from apps.warehouse.core.schemas.orders import (
    OutboundOrderReturnItemSchema,
    OutboundOrderReturnSchema,
)
from apps.warehouse.core.schemas.warehouse import WarehouseOrderCreateSchema
from apps.warehouse.core.services.order_returns import order_returns_service
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    InboundWarehouseOrderState,
)
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InboundOrderItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)

SHIPPED = Decimal("10")


def _confirmed_receipt(product, context, unit_price: str, amount: str = "10") -> None:
    """Regular goods receipt (P-n) confirmed: folds into the average purchase price."""
    parent = InboundOrderFactory.it()
    InboundOrderItemFactory(
        order=parent,
        stock_product=product,
        amount=Decimal(amount),
        unit_price=Decimal(unit_price),
    )
    created = warehouse_service.create_inbound_order(
        WarehouseOrderCreateSchema(purchase_order_code=str(parent.code)),
        context=context,
    )
    warehouse_service.confirm_arrival(
        str(created.code),
        str(WarehouseLocationFactory(is_putaway=True).code),
        context=context,
    )
    warehouse_service.confirm_draft(str(created.code), context=context)


def _sent_order(product, shipments: list[tuple[str, str]]):
    """Order sold in one row, shipped in picks of (amount, total cost at shipment)."""
    amount = sum(Decimal(a) for a, _ in shipments)
    order = OutboundOrderFactory.it(state=OutboundOrderState.SENT)
    row = OutboundOrderItemFactory.it(
        order=order,
        stock_product=product,
        amount=amount,
        unit_price=Decimal("200"),
        total_price=amount * 200,
    )
    pick = WarehouseOrderOutFactory(order=order)
    for pick_amount, cost in shipments:
        OutboundWarehouseOrderItemFactory(
            warehouse_order=pick,
            source_order_item=row,
            warehouse_item=WarehouseItemFactory.it(
                stock_product=product, amount=Decimal(pick_amount), location=None
            ),
            amount=Decimal(pick_amount),
            price_at_shipment=Decimal(cost),
        )
    return order, row


def _return_receipt(order, row, amount, context) -> InboundWarehouseOrder:
    order_returns_service.create_return(
        order.code,
        OutboundOrderReturnSchema(
            items=[
                OutboundOrderReturnItemSchema(
                    item_index=row.index, amount=float(amount)
                )
            ]
        ),
        context,
    )
    receipt = InboundWarehouseOrder.objects.get(return_order=order)
    warehouse_service.confirm_arrival(
        receipt.code, str(WarehouseLocationFactory(is_putaway=True).code), context
    )
    return receipt


@pytest.mark.parametrize(
    ("shipments", "later_price", "returned", "expected_unit"),
    [
        # 10 pcs shipped at 100, average hiked to 101 -> back at 100
        ([("10", "1000")], "102", "10", "100"),
        ([("10", "1000")], "102", "4", "100"),
        ([("10", "1000")], "102", "1", "100"),
        # price drop: still the shipment cost
        ([("10", "1000")], "98", "10", "100"),
        ([("10", "1000")], "98", "3", "100"),
        # no change at all
        ([("10", "1000")], "100", "10", "100"),
        # several picks at different costs -> weighted average (4x90 + 6x110)
        ([("4", "360"), ("6", "660")], "130", "10", "102"),
        ([("4", "360"), ("6", "660")], "130", "5", "102"),
        # fractional cost per unit
        ([("3", "100")], "150", "3", "33.3333"),
    ],
)
def test_return_valued_at_shipment_cost_after_price_change(
    db, context, shipments, later_price, returned, expected_unit
) -> None:
    product = StockProductFactory.it(purchase_price=Decimal("100"))
    order, row = _sent_order(product, shipments)
    # P-1: regular receipt raises the average purchase price
    _confirmed_receipt(product, context, later_price)
    product.refresh_from_db()
    assert product.purchase_price != Decimal("100") or later_price == "100"

    receipt = _return_receipt(order, row, returned, context)
    warehouse_service.confirm_draft(receipt.code, context=context)

    receipt.refresh_from_db()
    assert receipt.state == InboundWarehouseOrderState.PENDING
    assert receipt.valued_at is not None
    [line] = receipt.order_items.all()
    expected = Decimal(expected_unit)
    assert line.amount == Decimal(returned)
    assert line.unit_price_at_receipt == expected


def test_return_without_shipment_cost_falls_back_to_current_average(
    db, context
) -> None:
    product = StockProductFactory.it(purchase_price=Decimal("100"))
    order = OutboundOrderFactory.it(state=OutboundOrderState.SENT)
    row = OutboundOrderItemFactory.it(
        order=order,
        stock_product=product,
        amount=SHIPPED,
        unit_price=Decimal("200"),
        total_price=2000,
    )
    _confirmed_receipt(product, context, "102")
    product.refresh_from_db()

    receipt = _return_receipt(order, row, "2", context)
    warehouse_service.confirm_draft(receipt.code, context=context)

    [line] = receipt.order_items.all()
    assert line.unit_price_at_receipt == pytest.approx(product.purchase_price)
