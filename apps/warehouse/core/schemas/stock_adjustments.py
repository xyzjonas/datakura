from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from ninja import Field, Schema

from apps.warehouse.models.stock_adjustment import (
    StockAdjustmentReason,
    StockAdjustmentStatus,
)

from .base import Response


class StockAdjustmentCreateSchema(Schema):
    item_id: int
    # signed change in the product UOM
    delta: Decimal = Field(max_digits=10, decimal_places=4)
    reason: StockAdjustmentReason = StockAdjustmentReason.INVENTORY_CORRECTION
    note: str = ""


class StockAdjustmentDecisionSchema(Schema):
    note: str = ""


class StockAdjustmentSchema(Schema):
    id: int
    created: datetime
    item_id: int
    product_id: int
    product_code: str
    product_name: str
    unit_of_measure: str
    location_code: str | None = None
    batch_id: int | None = None
    delta: Decimal
    reason: StockAdjustmentReason
    note: str
    status: StockAdjustmentStatus
    requested_by: str | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_note: str
    unit_price: Decimal | None = None
    snapshot_id: int | None = None


class StockAdjustmentListSchema(Schema):
    items: list[StockAdjustmentSchema]
    count: int


class StockAdjustmentResponse(Response[StockAdjustmentSchema]): ...


class StockAdjustmentListResponse(Response[StockAdjustmentListSchema]): ...


class StockAdjustmentSnapshotCreateSchema(Schema):
    period_from: date
    period_to: date


class StockAdjustmentSnapshotLineSchema(Schema):
    product_id: int
    code: str
    name: str
    increase: Decimal
    decrease: Decimal
    net: Decimal
    # net amount valued at the (frozen) purchase prices
    value: Decimal


class StockAdjustmentSnapshotSchema(Schema):
    id: int
    created: datetime
    period_from: date
    period_to: date
    created_by: str | None = None
    adjustments_count: int
    total_value: Decimal
    lines: list[StockAdjustmentSnapshotLineSchema]


class StockAdjustmentSnapshotResponse(Response[StockAdjustmentSnapshotSchema]): ...


class StockAdjustmentSnapshotListResponse(
    Response[list[StockAdjustmentSnapshotSchema]]
): ...


class StockAdjustmentPermissionSchema(Schema):
    can_confirm: bool


class StockAdjustmentPermissionResponse(Response[StockAdjustmentPermissionSchema]): ...
