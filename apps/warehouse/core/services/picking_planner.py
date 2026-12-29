"""
Picking itinerary planner for outbound warehouse orders (V).

Decides WHICH warehouse items (and how much of each) a worker should pick for a V
row. It only plans - physical split/unpack still happens when the item is picked.

Layout:
- `candidate_sort_key` - the single place that defines the preference order.
  Swap it (e.g. for walking-path optimisation) without touching anything else.
- `plan` - pure allocation over `StockLine`s, no DB access.
- `plan_for_order_item` - thin DB layer: loads free stock, locks it, returns a plan.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import QuerySet

from apps.warehouse.models.warehouse import (
    Warehouse,
    OutboundWarehouseOrderItem,
    TrackingLevel,
    WarehouseItem,
    live_reservations,
)

ZERO = Decimal("0")


@dataclass(frozen=True)
class StockLine:
    """A warehouse item together with the amount not yet reserved by any V."""

    item: WarehouseItem
    free: Decimal


@dataclass(frozen=True)
class PickProposal:
    item: WarehouseItem
    amount: Decimal


@dataclass(frozen=True)
class PickPlan:
    proposals: list[PickProposal]
    missing: Decimal  # amount that stock cannot cover ("unavailable")


def is_sealed(item: WarehouseItem) -> bool:
    """A full, untouched package. Opened / partial packages and loose goods are not."""
    if item.tracking_level != TrackingLevel.SERIALIZED_PACKAGE:
        return False
    package_amount = item.package_amount_in_product_uom
    if package_amount is None:
        return True
    return Decimal(str(item.amount)) >= Decimal(str(package_amount))


DEFAULT_PRIORITY = Warehouse._meta.get_field("priority").default


def candidate_sort_key(line: StockLine) -> tuple[Any, ...]:
    """
    Preference order (lowest first):
    0. warehouse priority (`Warehouse.priority`, lower first; no location = default)
    1. goods without batch/certificates (keep certified stock for those who need it)
    2. opened / partial before sealed
    3. smaller free stock first (empties locations)
    4. oldest first (FIFO)
    5. location code, then pk - deterministic tiebreak
    """
    item = line.item
    return (
        item.location.warehouse.priority if item.location else DEFAULT_PRIORITY,
        item.batch_id is not None,
        is_sealed(item),
        line.free,
        item.created,
        item.location.code if item.location else "",
        item.pk,
    )


def _can_take(line: StockLine, amount: Decimal) -> bool:
    """Items that cannot be split or unpacked may only be taken as a whole."""
    item = line.item
    if amount >= Decimal(str(item.amount)):
        return True
    if item.tracking_level == TrackingLevel.SERIALIZED_PIECE:
        return False
    if item.tracking_level == TrackingLevel.SERIALIZED_PACKAGE:
        return not item.stock_product.disallow_unpacking
    return True


def plan(amount: Decimal, stock: list[StockLine]) -> PickPlan:
    """Allocate `amount` over `stock` in preference order. Pure function."""
    remaining = Decimal(str(amount))
    proposals: list[PickProposal] = []
    for line in sorted(stock, key=candidate_sort_key):
        if remaining <= ZERO:
            break
        if line.free <= ZERO:
            continue
        take = min(remaining, line.free)
        if not _can_take(line, take):
            continue
        proposals.append(PickProposal(item=line.item, amount=take))
        remaining -= take
    return PickPlan(proposals=proposals, missing=max(remaining, ZERO))


def free_stock_qs(
    *,
    stock_product_id: int,
    package_type_id: int | None,
    batch_id: int | None,
) -> QuerySet[WarehouseItem]:
    """Items matching the hard requirements of a row (product, package, batch)."""
    queryset = WarehouseItem.physical_stock.filter(
        stock_product_id=stock_product_id,
        amount__gt=0,
    )
    if package_type_id is not None:
        queryset = queryset.filter(package_type_id=package_type_id)
    if batch_id is not None:
        queryset = queryset.filter(batch_id=batch_id)
    return queryset


def load_stock(
    *,
    stock_product_id: int,
    package_type_id: int | None,
    batch_id: int | None,
    exclude_reservations_of: Any = None,
) -> list[StockLine]:
    """Lock matching items and compute their free amount."""
    items = list(
        free_stock_qs(
            stock_product_id=stock_product_id,
            package_type_id=package_type_id,
            batch_id=batch_id,
        )
        .select_related(
            "stock_product",
            "location",
            "location__warehouse",
            "batch",
            "package_type",
            "package_type__unit_of_measure",
        )
        .select_for_update(of=("self",))
    )
    if not items:
        return []
    reservations = live_reservations(
        OutboundWarehouseOrderItem.objects.filter(reserved_item__in=items)
    )
    if exclude_reservations_of is not None:
        reservations = reservations.exclude(pk__in=exclude_reservations_of)
    reserved: dict[int, Decimal] = {}
    for row in reservations.values("reserved_item_id", "reserved_amount"):
        reserved[row["reserved_item_id"]] = (
            reserved.get(row["reserved_item_id"], ZERO) + row["reserved_amount"]
        )
    return [
        StockLine(item=i, free=Decimal(str(i.amount)) - reserved.get(i.pk, ZERO))
        for i in items
    ]


def plan_for_order_item(
    *,
    stock_product_id: int,
    package_type_id: int | None,
    batch_id: int | None,
    amount: Decimal,
    exclude_reservations_of: Any = None,
) -> PickPlan:
    return plan(
        amount,
        load_stock(
            stock_product_id=stock_product_id,
            package_type_id=package_type_id,
            batch_id=batch_id,
            exclude_reservations_of=exclude_reservations_of,
        ),
    )
