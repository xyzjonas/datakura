"""Profit/loss of manufacturing order items with an overridden output unit price."""

from decimal import Decimal

from django.db.models import Sum

from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
)
from apps.warehouse.models.warehouse import OutboundWarehouseOrderItem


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


def item_profit(
    item: ManufacturingOrderItem, picked_cost: Decimal | None
) -> float | None:
    """out_unit_price * out_amount - input cost; None without a price override.

    Input cost is the actual picked cost once available, otherwise estimated
    as in_amount * in_product.purchase_price.
    """
    if item.out_unit_price is None:
        return None
    if picked_cost:
        cost = picked_cost
    else:
        cost = item.in_amount * (item.in_product.purchase_price or Decimal("0"))
    return float(item.out_unit_price * item.out_amount - cost)
