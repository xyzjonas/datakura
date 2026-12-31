from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.warehouse.core.exceptions import (
    NotFoundException,
    StockAdjustmentConflictError,
    StockAdjustmentInvalidError,
)
from apps.warehouse.core.schemas.stock_adjustments import (
    StockAdjustmentListSchema,
    StockAdjustmentSchema,
    StockAdjustmentSnapshotLineSchema,
    StockAdjustmentSnapshotSchema,
)
from apps.warehouse.models.audit import AuditAction, create_audit_log
from apps.warehouse.models.stock_adjustment import (
    StockAdjustment,
    StockAdjustmentReason,
    StockAdjustmentSnapshot,
    StockAdjustmentStatus,
)
from apps.warehouse.models.warehouse import WarehouseItem, WarehouseMovement

CONFIRM_PERMISSION = "warehouse.confirm_stock_adjustment"
ZERO = Decimal("0")


def can_confirm(user: User) -> bool:
    """Superusers and holders of the `confirm_stock_adjustment` permission"""
    return bool(
        user.is_active and (user.is_superuser or user.has_perm(CONFIRM_PERMISSION))
    )


def _username(user: User | None) -> str | None:
    return user.username if user else None


def adjustment_to_schema(adjustment: StockAdjustment) -> StockAdjustmentSchema:
    product = adjustment.stock_product
    return StockAdjustmentSchema(
        id=adjustment.pk,
        created=adjustment.created,
        item_id=adjustment.item_id,
        product_id=product.pk,
        product_code=product.code,
        product_name=product.name,
        unit_of_measure=product.unit_of_measure.name,
        location_code=adjustment.location.code if adjustment.location else None,
        batch_id=adjustment.batch_id,
        delta=adjustment.delta,
        reason=StockAdjustmentReason(adjustment.reason),
        note=adjustment.note,
        status=StockAdjustmentStatus(adjustment.status),
        requested_by=_username(adjustment.requested_by),
        decided_by=_username(adjustment.decided_by),
        decided_at=adjustment.decided_at,
        decision_note=adjustment.decision_note,
        unit_price=adjustment.unit_price,
        snapshot_id=adjustment.snapshot_id,
    )


def snapshot_to_schema(
    snapshot: StockAdjustmentSnapshot,
) -> StockAdjustmentSnapshotSchema:
    lines = [StockAdjustmentSnapshotLineSchema(**line) for line in snapshot.summary]
    return StockAdjustmentSnapshotSchema(
        id=snapshot.pk,
        created=snapshot.created,
        period_from=snapshot.period_from,
        period_to=snapshot.period_to,
        created_by=_username(snapshot.created_by),
        adjustments_count=snapshot.adjustments.count(),
        total_value=sum((line.value for line in lines), ZERO),
        lines=lines,
    )


class StockAdjustmentService:
    @staticmethod
    def _queryset() -> QuerySet[StockAdjustment]:
        return StockAdjustment.objects.select_related(
            "stock_product",
            "stock_product__unit_of_measure",
            "location",
            "requested_by",
            "decided_by",
        )

    def list_adjustments(
        self,
        *,
        status: StockAdjustmentStatus | None = None,
        reason: StockAdjustmentReason | None = None,
        product_id: int | None = None,
        product_code: str | None = None,
        user_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> StockAdjustmentListSchema:
        queryset = self._queryset()
        if status:
            queryset = queryset.filter(status=status)
        if reason:
            queryset = queryset.filter(reason=reason)
        if product_id:
            queryset = queryset.filter(stock_product_id=product_id)
        if product_code:
            queryset = queryset.filter(stock_product__code=product_code)
        if user_id:
            queryset = queryset.filter(requested_by_id=user_id)
        if date_from:
            queryset = queryset.filter(created__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created__date__lte=date_to)

        page = max(page, 1)
        page_size = min(max(page_size, 1), 200)
        offset = (page - 1) * page_size
        return StockAdjustmentListSchema(
            items=[
                adjustment_to_schema(adjustment)
                for adjustment in queryset[offset : offset + page_size]
            ],
            count=queryset.count(),
        )

    def get(self, adjustment_id: int) -> StockAdjustment:
        try:
            return self._queryset().get(pk=adjustment_id)
        except StockAdjustment.DoesNotExist:
            raise NotFoundException(f"Stock adjustment {adjustment_id} not found")

    @transaction.atomic
    def create(
        self,
        user: User,
        item_id: int,
        delta: Decimal,
        reason: StockAdjustmentReason = StockAdjustmentReason.INVENTORY_CORRECTION,
        note: str = "",
    ) -> StockAdjustment:
        """Files an adjustment; confirmed on the spot for users allowed to confirm"""
        delta = Decimal(delta)
        if delta == 0:
            raise StockAdjustmentInvalidError("The adjustment must not be zero")
        try:
            item = WarehouseItem.objects.select_related("stock_product").get(pk=item_id)
        except WarehouseItem.DoesNotExist:
            raise NotFoundException(f"Warehouse item {item_id} not found")

        adjustment = StockAdjustment.objects.create(
            item=item,
            stock_product=item.stock_product,
            location=item.location,
            batch=item.batch,
            delta=delta,
            reason=reason,
            note=note.strip(),
            requested_by=user,
        )
        if can_confirm(user):
            self._apply(adjustment, user)
        else:
            # fail early instead of leaving a request that could never be applied
            self._check_applicable(item, delta)
        return self.get(adjustment.pk)

    @transaction.atomic
    def approve(
        self, adjustment_id: int, user: User, note: str = ""
    ) -> StockAdjustment:
        adjustment = self._lock_pending(adjustment_id)
        adjustment.decision_note = note.strip()
        self._apply(adjustment, user)
        return self.get(adjustment.pk)

    @transaction.atomic
    def reject(self, adjustment_id: int, user: User, note: str = "") -> StockAdjustment:
        adjustment = self._lock_pending(adjustment_id)
        adjustment.status = StockAdjustmentStatus.REJECTED
        adjustment.decided_by = user
        adjustment.decided_at = timezone.now()
        adjustment.decision_note = note.strip()
        adjustment.save()
        create_audit_log(
            adjustment,
            AuditAction.TRANSITION,
            user=user,
            changes={"status": {"old": "pending", "new": "rejected"}},
            reason=adjustment.decision_note or None,
        )
        return self.get(adjustment.pk)

    def _lock_pending(self, adjustment_id: int) -> StockAdjustment:
        try:
            adjustment = StockAdjustment.objects.select_for_update().get(
                pk=adjustment_id
            )
        except StockAdjustment.DoesNotExist:
            raise NotFoundException(f"Stock adjustment {adjustment_id} not found")
        if adjustment.status != StockAdjustmentStatus.PENDING:
            raise StockAdjustmentConflictError(
                f"Stock adjustment is already {adjustment.status}"
            )
        return adjustment

    @staticmethod
    def _check_applicable(item: WarehouseItem, delta: Decimal) -> None:
        if item.live_outbound_assignment is not None:
            raise StockAdjustmentConflictError(
                "The item already left the warehouse (picked for an outbound order)"
            )
        if delta >= 0:
            return
        new_amount = item.amount + delta
        if new_amount < 0:
            raise StockAdjustmentConflictError(
                f"The adjustment would make the stock negative ({new_amount})"
            )
        if new_amount < item.reserved_amount:
            raise StockAdjustmentConflictError(
                f"The adjustment would drop the stock ({new_amount}) below the "
                f"reserved amount ({item.reserved_amount})"
            )

    def _apply(self, adjustment: StockAdjustment, user: User) -> None:
        """Writes the stored delta to the (row-locked) item and confirms the adjustment"""
        item = (
            WarehouseItem.objects.select_for_update()
            .select_related("stock_product")
            .get(pk=adjustment.item_id)
        )
        self._check_applicable(item, adjustment.delta)

        old_amount = item.amount
        item.amount = old_amount + adjustment.delta
        item.save(update_fields=["amount", "changed"])

        delta = adjustment.delta
        movement = WarehouseMovement.objects.create(
            location_from=item.location if delta < 0 else None,
            location_to=item.location if delta > 0 else None,
            stock_product=item.stock_product,
            amount=abs(delta),
            item=item,
            batch=item.batch,
            worker=user,
        )
        adjustment.movement = movement
        adjustment.status = StockAdjustmentStatus.CONFIRMED
        adjustment.decided_by = user
        adjustment.decided_at = timezone.now()
        adjustment.unit_price = item.stock_product.purchase_price
        adjustment.save()

        create_audit_log(
            item,
            AuditAction.UPDATE,
            user=user,
            changes={"amount": {"old": str(old_amount), "new": str(item.amount)}},
            reason=f"Stock adjustment #{adjustment.pk} ({adjustment.reason})",
        )
        create_audit_log(
            adjustment,
            AuditAction.TRANSITION,
            user=user,
            changes={"status": {"old": "pending", "new": "confirmed"}},
        )

    # ---- snapshots ----

    def list_snapshots(self) -> list[StockAdjustmentSnapshot]:
        return list(
            StockAdjustmentSnapshot.objects.select_related("created_by").order_by("-id")
        )

    @transaction.atomic
    def create_snapshot(
        self, user: User, period_from: date, period_to: date
    ) -> StockAdjustmentSnapshot:
        """
        Groups the confirmed, not yet snapshotted adjustments decided within the period
        (inclusive) per product and links them to the new snapshot.
        """
        if period_to < period_from:
            raise StockAdjustmentInvalidError("The period end precedes its start")

        adjustments = list(
            StockAdjustment.objects.select_for_update()
            .select_related("stock_product")
            .filter(
                status=StockAdjustmentStatus.CONFIRMED,
                snapshot__isnull=True,
                decided_at__date__gte=period_from,
                decided_at__date__lte=period_to,
            )
        )
        totals: dict[int, dict] = defaultdict(
            lambda: {
                "increase": ZERO,
                "decrease": ZERO,
                "value": ZERO,
            }
        )
        for adjustment in adjustments:
            row = totals[adjustment.stock_product_id]
            row["code"] = adjustment.stock_product.code
            row["name"] = adjustment.stock_product.name
            if adjustment.delta > 0:
                row["increase"] += adjustment.delta
            else:
                row["decrease"] += -adjustment.delta
            row["value"] += adjustment.delta * (adjustment.unit_price or ZERO)

        summary = [
            {
                "product_id": product_id,
                "code": row["code"],
                "name": row["name"],
                "increase": str(row["increase"]),
                "decrease": str(row["decrease"]),
                "net": str(row["increase"] - row["decrease"]),
                "value": str(row["value"].quantize(Decimal("0.01"))),
            }
            for product_id, row in sorted(totals.items(), key=lambda kv: kv[1]["code"])
        ]
        snapshot = StockAdjustmentSnapshot.objects.create(
            period_from=period_from,
            period_to=period_to,
            summary=summary,
            created_by=user,
        )
        StockAdjustment.objects.filter(pk__in=[a.pk for a in adjustments]).update(
            snapshot=snapshot
        )
        return snapshot

    @transaction.atomic
    def delete_snapshot(self, snapshot_id: int) -> None:
        latest = StockAdjustmentSnapshot.objects.order_by("-id").first()
        if (
            latest is None
            or not StockAdjustmentSnapshot.objects.filter(pk=snapshot_id).exists()
        ):
            raise NotFoundException(f"Snapshot {snapshot_id} not found")
        if latest.pk != snapshot_id:
            raise StockAdjustmentConflictError(
                "Only the latest snapshot can be deleted"
            )
        latest.delete()  # adjustments are released (SET_NULL)


stock_adjustment_service = StockAdjustmentService()
