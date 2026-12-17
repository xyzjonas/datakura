"""
Bookkeeping of the picking itinerary on outbound warehouse order (V) rows.

A row either carries a reservation (`reserved_item` + `reserved_amount`), is
flagged `unavailable` (stock could not cover it) or is blank (revoked by an admin).
The planning itself lives in `picking_planner`.
"""

from collections.abc import Iterable
from decimal import Decimal

from django.db import transaction

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services import audit_service
from apps.warehouse.core.services.picking_planner import plan_for_order_item
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.warehouse import (
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    WarehouseItem,
    live_reservations,
)

ZERO = Decimal("0")


def is_interchangeable(reserved: WarehouseItem, other: WarehouseItem) -> bool:
    """
    `other` can physically replace `reserved` on the shelf: same product, tracking
    level, package type and batch (None only matches None). Location is irrelevant.
    """
    return (
        other.stock_product_id == reserved.stock_product_id
        and other.tracking_level == reserved.tracking_level
        and other.package_type_id == reserved.package_type_id
        and other.batch_id == reserved.batch_id
    )


class PickingReservationsService:
    @staticmethod
    def reserved_by_others(
        order_item: OutboundWarehouseOrderItem,
    ) -> dict[int, Decimal]:
        """Reserved amount per item of this row's product, ignoring the row itself."""
        rows = (
            live_reservations(OutboundWarehouseOrderItem.objects)
            .filter(stock_product_id=order_item.stock_product_id)
            .exclude(pk=order_item.pk)
            .exclude(reserved_item__isnull=True)
            .values("reserved_item_id", "reserved_amount")
        )
        result: dict[int, Decimal] = {}
        for row in rows:
            key = row["reserved_item_id"]
            result[key] = result.get(key, ZERO) + row["reserved_amount"]
        return result

    @classmethod
    def allowed_item_ids(
        cls,
        order_item: OutboundWarehouseOrderItem,
        candidates: Iterable[WarehouseItem],
    ) -> set[int]:
        """
        Items the worker may scan for the row.

        - reserved row: the reserved item, plus every interchangeable item
          (see `is_interchangeable`) with enough free stock for the reserved amount
        - blank / unavailable row: any item with free stock left
        """
        others = cls.reserved_by_others(order_item)
        reserved = order_item.reserved_item
        if reserved is None:
            return {
                c.pk
                for c in candidates
                if Decimal(str(c.amount)) - others.get(c.pk, ZERO) > ZERO
            }

        needed = order_item.reserved_amount
        allowed = {reserved.pk}
        for c in candidates:
            if (
                c.pk != reserved.pk
                and is_interchangeable(reserved, c)
                and Decimal(str(c.amount)) - others.get(c.pk, ZERO) >= needed
            ):
                allowed.add(c.pk)
        return allowed

    @classmethod
    def apply_pick(
        cls,
        picked_row: OutboundWarehouseOrderItem,
        original_row: OutboundWarehouseOrderItem,
    ) -> None:
        """After a pick: the picked row is done, the remainder keeps a clamped plan."""
        picked_row.reserved_item = None
        picked_row.reserved_amount = ZERO
        picked_row.unavailable = False
        picked_row.save(
            update_fields=["reserved_item", "reserved_amount", "unavailable", "changed"]
        )
        if original_row.pk != picked_row.pk:
            cls.clamp(original_row)

    @staticmethod
    def clamp(row: OutboundWarehouseOrderItem) -> None:
        """Reservation of a row can never exceed the row's amount."""
        if row.reserved_item_id and row.reserved_amount > row.amount:
            row.reserved_amount = row.amount
            row.save(update_fields=["reserved_amount", "changed"])

    @classmethod
    def split_off(
        cls,
        source: OutboundWarehouseOrderItem,
        target: OutboundWarehouseOrderItem,
        amount: Decimal,
    ) -> None:
        """`amount` of `source` moved into the new row `target`: the plan follows."""
        if source.reserved_item_id and not source.warehouse_item_id:
            target.reserved_item_id = source.reserved_item_id
            target.reserved_amount = min(source.reserved_amount, amount)
            target.save(update_fields=["reserved_item", "reserved_amount", "changed"])
            source.reserved_amount = min(
                source.reserved_amount - target.reserved_amount, source.amount
            )
            if source.reserved_amount <= ZERO:
                source.reserved_item = None
                source.reserved_amount = ZERO
            source.save(update_fields=["reserved_item", "reserved_amount", "changed"])
        elif source.unavailable:
            target.unavailable = True
            target.save(update_fields=["unavailable", "changed"])

    @staticmethod
    def release_order(warehouse_order: OutboundWarehouseOrder) -> None:
        """V cancelled: nothing is planned any more."""
        warehouse_order.order_items.filter(warehouse_item__isnull=True).update(
            reserved_item=None, reserved_amount=ZERO, unavailable=False
        )

    @staticmethod
    def revoke(
        order_item: OutboundWarehouseOrderItem, context: RequestContext
    ) -> OutboundWarehouseOrderItem:
        """Admin drops the suggestion: the row becomes blank, the worker picks freely."""
        if order_item.warehouse_item_id is not None:
            raise WarehouseItemBadRequestError(
                "Row is already picked, there is no reservation to revoke."
            )
        if order_item.reserved_item_id is None:
            raise WarehouseItemBadRequestError("Row has no reservation to revoke.")
        old = {
            "reserved_item": order_item.reserved_item_id,
            "reserved_amount": str(order_item.reserved_amount),
        }
        order_item.reserved_item = None
        order_item.reserved_amount = ZERO
        order_item.save(update_fields=["reserved_item", "reserved_amount", "changed"])
        audit_service.add_entry(
            order_item,
            action=AuditAction.UPDATE,
            user=context.user_id,
            reason=AuditMessages.PICK_RESERVATION_REVOKED.CS,
            changes={
                "reserved_item": {"old": old["reserved_item"], "new": None},
                "reserved_amount": {"old": old["reserved_amount"], "new": "0"},
            },
        )
        return order_item

    @classmethod
    def reoptimize(
        cls, warehouse_order: OutboundWarehouseOrder, context: RequestContext
    ) -> None:
        """
        Re-run the planner for every row not picked yet (picked rows are left alone).
        Rows of one OP item are re-planned together, their own reservations don't
        block themselves.
        """
        if warehouse_order.state not in (
            OutboundWarehouseOrderState.DRAFT,
            OutboundWarehouseOrderState.PENDING,
            OutboundWarehouseOrderState.STARTED,
        ):
            raise WarehouseItemBadRequestError(
                f"Warehouse order '{warehouse_order.code}' is not editable."
            )
        with transaction.atomic():
            groups: dict[int, list[OutboundWarehouseOrderItem]] = {}
            for row in warehouse_order.order_items.select_related(
                "stock_product"
            ).filter(warehouse_item__isnull=True, source_order_item__isnull=False):
                groups.setdefault(row.source_order_item_id, []).append(row)  # type: ignore[arg-type]

            for rows in groups.values():
                cls._replan_group(rows)

            audit_service.add_entry(
                warehouse_order,
                action=AuditAction.OTHER,
                user=context.user_id,
                reason=AuditMessages.PICK_PLAN_REOPTIMIZED.CS,
            )

    @staticmethod
    def _replan_group(rows: list[OutboundWarehouseOrderItem]) -> None:
        first = rows[0]
        total = sum((Decimal(str(r.amount)) for r in rows), ZERO)
        picking_plan = plan_for_order_item(
            stock_product_id=first.stock_product_id,
            package_type_id=first.desired_package_type_id,
            batch_id=first.desired_batch_id,
            amount=total,
            exclude_reservations_of=[r.pk for r in rows],
        )
        targets: list[tuple[Decimal, WarehouseItem | None]] = [
            (p.amount, p.item) for p in picking_plan.proposals
        ]
        if picking_plan.missing > 0:
            targets.append((picking_plan.missing, None))

        for position, (amount, item) in enumerate(targets):
            values = {
                "amount": amount,
                "reserved_item": item,
                "reserved_amount": amount if item else ZERO,
                "unavailable": item is None,
            }
            if position < len(rows):
                row = rows[position]
                for field, value in values.items():
                    setattr(row, field, value)
                row.save(update_fields=[*values, "changed"])
            else:
                OutboundWarehouseOrderItem.objects.create(
                    warehouse_order=first.warehouse_order,
                    source_order_item=first.source_order_item,
                    source_manufacturing_item=first.source_manufacturing_item,
                    stock_product=first.stock_product,
                    desired_package_type=first.desired_package_type,
                    desired_batch=first.desired_batch,
                    required_origin_country=first.required_origin_country,
                    index=first.index,
                    **values,
                )
        for row in rows[len(targets) :]:
            row.delete()


picking_reservations_service = PickingReservationsService()
