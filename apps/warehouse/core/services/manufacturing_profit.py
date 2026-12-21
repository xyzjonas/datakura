"""Profit/loss of manufacturing order items with an overridden output unit price."""

from decimal import Decimal

from django.db.models import Sum

from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
)
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    OutboundWarehouseOrderItem,
)


def picked_cost_by_item(order: ManufacturingOrder) -> dict[int, Decimal]:
    """Frozen cost (sum of price_at_shipment) of the picked ZV rows per item id."""
    rows = (
        OutboundWarehouseOrderItem.objects.filter(
            warehouse_order__manufacturing_order=order,
            source_manufacturing_item__isnull=False,
            price_at_shipment__isnull=False,
        )
        .values("source_manufacturing_item")
        .annotate(total=Sum("price_at_shipment"))
    )
    return {r["source_manufacturing_item"]: r["total"] for r in rows}


def unpriced_item_ids(w_order: InboundWarehouseOrder) -> list[int]:
    """Rows of the receipt's manufacturing order still lacking the contractor price.

    External orders only (0 counts as set). Works for child receipts too, as it goes
    through the rows' manufacturing items.
    """
    return list(
        ManufacturingOrderItem.objects.filter(
            order__is_external=True,
            added_price__isnull=True,
            order__in=ManufacturingOrder.objects.filter(
                items__inbound_warehouse_order_items__warehouse_order=w_order
            ),
        ).values_list("pk", flat=True)
    )


def receipt_unit_price(
    item: ManufacturingOrderItem, picked_cost: Decimal | None
) -> Decimal:
    """Unit price the produced goods are received at (ZP).

    Base is the explicit out_unit_price override when present, otherwise the frozen
    input cost spread over out_amount. The contractor surcharge (added_price, external
    orders) is added on top of either, spread over out_amount.
    """
    if item.out_amount <= 0:
        return item.out_unit_price if item.out_unit_price is not None else Decimal("0")
    surcharge = (item.added_price or Decimal("0")) / item.out_amount
    if item.out_unit_price is not None:
        return item.out_unit_price + surcharge
    return (picked_cost or Decimal("0")) / item.out_amount + surcharge


def _issue_price(item: ManufacturingOrderItem, picked_cost: Decimal | None) -> Decimal:
    """Input cost: actual picked cost once available, otherwise estimated."""
    if picked_cost:
        return picked_cost
    return item.in_amount * (item.in_product.purchase_price or Decimal("0"))


def item_issue_price(
    item: ManufacturingOrderItem, picked_cost: Decimal | None
) -> float:
    return float(_issue_price(item, picked_cost))


def item_receipt_price(
    item: ManufacturingOrderItem, picked_cost: Decimal | None
) -> float:
    """Total value of the produced goods at receipt (provisional until the ZP is valued)."""
    unit = receipt_unit_price(item, _issue_price(item, picked_cost))
    return float(unit * item.out_amount)


def price_editable(order: ManufacturingOrder) -> bool:
    """External order whose ZP is not confirmed yet (no receipt past the draft state)."""
    from apps.warehouse.models.manufacturing import ManufacturingOrderState
    from apps.warehouse.models.warehouse import InboundWarehouseOrderState

    if not order.is_external or order.state == ManufacturingOrderState.CANCELLED:
        return False
    return (
        not order.inbound_warehouse_orders.filter(
            state__gte=InboundWarehouseOrderState.PENDING
        )
        .exclude(state=InboundWarehouseOrderState.CANCELLED)
        .exists()
    )


def order_total_price(order: ManufacturingOrder, picked: dict[int, Decimal]) -> float:
    """Total receipt value - total issue value (should match the contractor invoice)."""
    total = Decimal("0")
    for item in order.items.all():
        cost = picked.get(item.pk)
        total += Decimal(str(item_receipt_price(item, cost))) - _issue_price(item, cost)
    return float(total)


def item_profit(
    item: ManufacturingOrderItem, picked_cost: Decimal | None
) -> float | None:
    """out_unit_price * out_amount - input cost; None without a price override.

    Input cost is the actual picked cost once available, otherwise estimated
    as in_amount * in_product.purchase_price.
    """
    if item.out_unit_price is None:
        return None
    cost = _issue_price(item, picked_cost)
    return float(item.out_unit_price * item.out_amount - cost)
