from __future__ import annotations

from datetime import date

from django.db.models import Q
from django.utils import timezone

from apps.warehouse.core.services.working_days import subtract_working_days
from apps.warehouse.models.orders import OutboundOrder, OutboundOrderState
from apps.warehouse.models.settings import GlobalSettings
from apps.warehouse.models.shipping import OutboundOrderShipping


class ExpeditionDateService:
    """
    "Expedition planned" date of a sales order: the requested delivery date minus the
    carrier's lead time (`ShippingType.delivery_days`, else the global default) in
    Czech working days. The planned date is stored on the order
    (`OutboundOrder.planned_expedition_date`) so lists can be sorted by it in SQL.
    """

    @staticmethod
    def _lead_days(order: OutboundOrder, default_days: int) -> int:
        if order.pk is None:
            return default_days
        shipping = (
            OutboundOrderShipping.objects.filter(order_id=order.pk)
            .select_related("shipping_type")
            .first()
        )
        days = shipping.shipping_type.delivery_days if shipping else None
        return default_days if days is None else days

    @classmethod
    def compute(
        cls, order: OutboundOrder, default_days: int | None = None
    ) -> date | None:
        """Planned expedition date of the order (None: not applicable)."""
        if (
            order.requested_delivery_date is None
            or order.state == OutboundOrderState.CANCELLED
        ):
            return None
        if default_days is None:
            default_days = GlobalSettings.load().default_delivery_days
        delivery = timezone.localtime(order.requested_delivery_date).date()
        return subtract_working_days(delivery, cls._lead_days(order, default_days))

    @classmethod
    def recompute(cls, order: OutboundOrder) -> None:
        """Re-stores the planned date (queryset update: no other side effects)."""
        planned = cls.compute(order)
        order.planned_expedition_date = planned
        OutboundOrder.objects.filter(pk=order.pk).update(
            planned_expedition_date=planned
        )

    @classmethod
    def recompute_open_orders(cls) -> None:
        """Re-stores the planned date of every not yet fulfilled / cancelled order."""
        default_days = GlobalSettings.load().default_delivery_days
        open_orders = OutboundOrder.objects.filter(
            Q(requested_delivery_date__isnull=False)
            | Q(planned_expedition_date__isnull=False),
            fulfilled_date__isnull=True,
            cancelled_date__isnull=True,
        ).exclude(state=OutboundOrderState.CANCELLED)
        for order in open_orders.iterator():
            planned = cls.compute(order, default_days)
            if planned != order.planned_expedition_date:
                OutboundOrder.objects.filter(pk=order.pk).update(
                    planned_expedition_date=planned
                )

    @staticmethod
    def displayed(order: OutboundOrder) -> tuple[date | None, bool]:
        """(date shown to the user, True when it is the frozen actual one)."""
        if order.state == OutboundOrderState.CANCELLED:
            return None, False
        if order.fulfilled_date is not None:
            return timezone.localtime(order.fulfilled_date).date(), True
        return order.planned_expedition_date, False


expedition_date_service = ExpeditionDateService()
