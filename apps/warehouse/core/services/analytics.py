from __future__ import annotations

from datetime import date, datetime, time, timedelta

from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.utils import timezone

from apps.warehouse.core.schemas.analytics import (
    MonthlyMetricSchema,
    MonthlyValuePointSchema,
    RecentOrdersDailyPointSchema,
    RecentOrdersSchema,
)
from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderState,
    OutboundOrder,
    OutboundOrderState,
)
from apps.warehouse.models.settings import GlobalSettings
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    InboundWarehouseOrderState,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
)

MONTHLY_TREND_MONTHS = 12
_MONEY = Decimal("0.01")


def _shift_month(first_of_month: date, offset: int) -> date:
    index = first_of_month.year * 12 + first_of_month.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1)


def _daily_counts(
    queryset, start: date, end: date
) -> list[RecentOrdersDailyPointSchema]:
    tz = timezone.get_current_timezone()
    raw = (
        queryset.annotate(day=TruncDate("created", tzinfo=tz))
        .values("day")
        .annotate(value=Count("id"))
    )
    counts: dict[date, int] = {row["day"]: row["value"] for row in raw}

    return [
        RecentOrdersDailyPointSchema(
            date=start + timedelta(days=offset),
            value=counts.get(start + timedelta(days=offset), 0),
        )
        for offset in range((end - start).days + 1)
    ]


def _daily_active_counts(
    queryset, start: date, end: date, closed_states: list
) -> list[RecentOrdersDailyPointSchema]:
    """Count active (non-closed) orders that existed on each day."""
    tz = timezone.get_current_timezone()

    result = []
    for offset in range((end - start).days + 1):
        current_date = start + timedelta(days=offset)
        day_end = timezone.make_aware(datetime.combine(current_date, time.max), tz)

        # Count orders that:
        # - were created before or during this day
        # - were NOT in a closed state during this day
        # (either never closed, or closed after this day ended)
        count = (
            queryset.filter(
                created__lte=day_end,
            )
            .exclude(Q(state__in=closed_states) & Q(changed__lte=day_end))
            .count()
        )

        result.append(
            RecentOrdersDailyPointSchema(
                date=current_date,
                value=count,
            )
        )

    return result


class AnalyticsService:
    @staticmethod
    def _monthly_sales(months: int) -> list[tuple[date, Decimal, Decimal]]:
        """
        (month, sales value, cost) of the last `months` calendar months, oldest first.

        Source of truth are the lines of COMPLETED outbound warehouse orders (výdejky),
        each counted in the month the výdejka was completed (`completed_date`, local
        time). Sales value = picked amount × sale unit price of the parent order row,
        cost = the frozen `price_at_shipment`. Returned lines and manufacturing
        (internal) výdejky are ignored.
        """
        tz = timezone.get_current_timezone()
        today = timezone.now().astimezone(tz).date()
        first = _shift_month(today.replace(day=1), -(months - 1))
        start = timezone.make_aware(datetime.combine(first, time.min), tz)

        rows = (
            OutboundWarehouseOrderItem.objects.filter(
                warehouse_order__state=OutboundWarehouseOrderState.COMPLETED,
                warehouse_order__order__isnull=False,
                warehouse_order__completed_date__gte=start,
                source_order_item__isnull=False,
                returned_at__isnull=True,
            )
            .annotate(month=TruncMonth("warehouse_order__completed_date", tzinfo=tz))
            .values("month")
            .annotate(
                sales=Sum(
                    ExpressionWrapper(
                        F("amount") * F("source_order_item__unit_price"),
                        output_field=DecimalField(max_digits=24, decimal_places=8),
                    )
                ),
                cost=Coalesce(
                    Sum("price_at_shipment"),
                    Decimal("0"),
                    output_field=DecimalField(max_digits=24, decimal_places=8),
                ),
            )
        )
        by_month = {
            row["month"].date(): (row["sales"] or Decimal("0"), row["cost"])
            for row in rows
        }

        result = []
        for offset in range(months):
            month = _shift_month(first, offset)
            sales, cost = by_month.get(month, (Decimal("0"), Decimal("0")))
            result.append((month, sales, cost))
        return result

    @classmethod
    def _monthly_metric(cls, pick) -> MonthlyMetricSchema:
        series = [
            MonthlyValuePointSchema(
                month=month,
                value=pick(sales, cost).quantize(_MONEY, rounding=ROUND_HALF_UP),
            )
            for month, sales, cost in cls._monthly_sales(MONTHLY_TREND_MONTHS)
        ]
        return MonthlyMetricSchema(
            currency=GlobalSettings.load().base_currency,
            current=series[-1].value,
            previous=series[-2].value,
            series=series,
        )

    @classmethod
    def get_monthly_turnover(cls) -> MonthlyMetricSchema:
        """Obrat: sale value of goods shipped out per calendar month."""
        return cls._monthly_metric(lambda sales, cost: sales)

    @classmethod
    def get_monthly_profit(cls) -> MonthlyMetricSchema:
        """Zisk: sale value minus the cost of goods shipped out per calendar month."""
        return cls._monthly_metric(lambda sales, cost: sales - cost)

    @staticmethod
    def get_active_warehouse_orders(days: int) -> RecentOrdersSchema:
        days = max(1, days)
        tz = timezone.get_current_timezone()
        today = timezone.now().astimezone(tz).date()
        start = today - timedelta(days=days - 1)

        inbound_qs = InboundWarehouseOrder.objects.all()
        outbound_qs = OutboundWarehouseOrder.objects.all()

        inbound_closed_states = [
            InboundWarehouseOrderState.IN_TRANSIT,
            InboundWarehouseOrderState.COMPLETED,
            InboundWarehouseOrderState.CANCELLED,
        ]
        outbound_closed_states = [
            OutboundWarehouseOrderState.COMPLETED,
            OutboundWarehouseOrderState.CANCELLED,
        ]

        return RecentOrdersSchema(
            days=days,
            inbound=_daily_active_counts(
                inbound_qs, start, today, inbound_closed_states
            ),
            outbound=_daily_active_counts(
                outbound_qs, start, today, outbound_closed_states
            ),
        )

    @staticmethod
    def get_active_orders(days: int) -> RecentOrdersSchema:
        days = max(1, days)
        tz = timezone.get_current_timezone()
        today = timezone.now().astimezone(tz).date()
        start = today - timedelta(days=days - 1)

        inbound_qs = InboundOrder.objects.all()
        outbound_qs = OutboundOrder.objects.all()

        inbound_closed_states = [
            InboundOrderState.DRAFT,
            InboundOrderState.COMPLETED,
            InboundOrderState.CANCELLED,
        ]
        outbound_closed_states = [
            OutboundOrderState.COMPLETED,
            OutboundOrderState.CANCELLED,
            OutboundOrderState.COMPLETED_PAID,
            OutboundOrderState.SENT,
            OutboundOrderState.INVOICED,
            OutboundOrderState.WAITING_FOR_PAYMENT,
        ]

        return RecentOrdersSchema(
            days=days,
            inbound=_daily_active_counts(
                inbound_qs, start, today, inbound_closed_states
            ),
            outbound=_daily_active_counts(
                outbound_qs, start, today, outbound_closed_states
            ),
        )


analytics_service = AnalyticsService()
