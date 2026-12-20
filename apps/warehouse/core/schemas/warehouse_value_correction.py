from __future__ import annotations

from decimal import Decimal
from typing import Literal

from ninja import Field, Schema

from .base import Response


class WarehouseValueCorrectionSchema(Schema):
    """Target total value of the stocked goods (in the base currency)"""

    target_value: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class WarehouseValueCorrectionProductSchema(Schema):
    product_id: int
    code: str
    name: str
    currency: str
    amount: Decimal
    old_price: Decimal
    new_price: Decimal
    # set when the price stays untouched
    skipped_reason: str | None = None


class WarehouseValueCorrectionPreviewSchema(Schema):
    currency: str
    current_value: Decimal
    target_value: Decimal
    factor: Decimal
    expected_value: Decimal
    expected_residual: Decimal
    affected_count: int
    skipped_count: int
    # the biggest items only (see `affected_count` for the total)
    products: list[WarehouseValueCorrectionProductSchema]


class WarehouseValueCorrectionPreviewResponse(
    Response[WarehouseValueCorrectionPreviewSchema]
): ...


class WarehouseValueCorrectionResultSchema(Schema):
    correction_id: int
    currency: str
    value_before: Decimal
    target_value: Decimal
    value_after: Decimal
    factor: Decimal
    residual: Decimal
    updated: int
    skipped: int
    failed: int


class WarehouseValueCorrectionJobStartedSchema(Schema):
    job_id: str


class WarehouseValueCorrectionJobStartedResponse(
    Response[WarehouseValueCorrectionJobStartedSchema]
): ...


class WarehouseValueCorrectionJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    phase: str | None = None
    stage_done: int = 0
    stage_total: int = 0
    percent: float = 0
    result: WarehouseValueCorrectionResultSchema | None = None
    error: str | None = None


class WarehouseValueCorrectionJobStatusResponse(
    Response[WarehouseValueCorrectionJobStatusSchema]
): ...
