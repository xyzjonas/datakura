from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction

from apps.warehouse.core.exceptions import DashboardLayoutValidationError
from apps.warehouse.core.schemas.dashboard_layout import (
    DashboardLayoutItemSchema,
    DashboardLayoutSchema,
)
from apps.warehouse.models.printer import UserAppSettings

# keep in sync with the widget catalogue in frontend `dashboard-widgets.ts`
DASHBOARD_WIDGET_KEYS = frozenset(
    {
        "hero",
        "warehouseValue",
        "activeOrders",
        "activeWarehouseOrders",
        "monthlyTurnover",
        "monthlyProfit",
        "recentActivity",
        "recentStockMovements",
        "outboundOrdersList",
    }
)
DASHBOARD_COLUMNS = 12
DASHBOARD_MAX_ROW = 1000
DASHBOARD_MAX_HEIGHT = 50


class DashboardLayoutService:
    @staticmethod
    def _validate_item(item: DashboardLayoutItemSchema) -> None:
        if item.key not in DASHBOARD_WIDGET_KEYS:
            raise DashboardLayoutValidationError(f"Unknown widget '{item.key}'")
        if item.x < 0 or item.y < 0:
            raise DashboardLayoutValidationError(
                f"Widget '{item.key}' has a negative position"
            )
        if item.w < 1 or item.h < 1:
            raise DashboardLayoutValidationError(
                f"Widget '{item.key}' must be at least 1x1"
            )
        if item.x + item.w > DASHBOARD_COLUMNS:
            raise DashboardLayoutValidationError(
                f"Widget '{item.key}' exceeds the {DASHBOARD_COLUMNS}-column grid"
            )
        if item.y > DASHBOARD_MAX_ROW or item.h > DASHBOARD_MAX_HEIGHT:
            raise DashboardLayoutValidationError(
                f"Widget '{item.key}' is out of bounds"
            )

    @classmethod
    def _validate(cls, items: list[DashboardLayoutItemSchema]) -> None:
        keys = [item.key for item in items]
        if len(set(keys)) != len(keys):
            raise DashboardLayoutValidationError("Duplicate widget in layout")
        for item in items:
            cls._validate_item(item)

    @staticmethod
    def get_layout(user: User) -> DashboardLayoutSchema:
        stored = (
            UserAppSettings.objects.filter(user=user)
            .values_list("dashboard_layout", flat=True)
            .first()
        )
        if stored is None:
            return DashboardLayoutSchema(items=None)
        return DashboardLayoutSchema(
            items=[DashboardLayoutItemSchema(**item) for item in stored]
        )

    @classmethod
    @transaction.atomic
    def save_layout(
        cls, user: User, items: list[DashboardLayoutItemSchema]
    ) -> DashboardLayoutSchema:
        cls._validate(items)
        settings_obj, _ = UserAppSettings.objects.get_or_create(user=user)
        settings_obj.dashboard_layout = [item.model_dump() for item in items]
        settings_obj.save(update_fields=["dashboard_layout", "changed"])
        return cls.get_layout(user)

    @staticmethod
    @transaction.atomic
    def reset_layout(user: User) -> DashboardLayoutSchema:
        UserAppSettings.objects.filter(user=user).update(dashboard_layout=None)
        return DashboardLayoutSchema(items=None)


dashboard_layout_service = DashboardLayoutService()
