from __future__ import annotations

from typing import Literal

from ninja import Field, Schema

from .base import Response


class ProductBasePriceRecalculationSchema(Schema):
    """List filters (same as `GET /products`) selecting the products to reprice"""

    search_term: str | None = None
    product_type: str | None = None
    product_group: str | None = None
    # defaults to the global setting, never persisted
    coefficient: float | None = Field(default=None, gt=0, le=1000)


class ProductBasePriceExampleSchema(Schema):
    code: str
    name: str
    purchase_price: float
    old_base_price: float
    new_base_price: float


class ProductBasePricePreviewSchema(Schema):
    count: int
    coefficient: float
    example: ProductBasePriceExampleSchema | None = None


class ProductBasePricePreviewResponse(Response[ProductBasePricePreviewSchema]): ...


class ProductBasePriceErrorSchema(Schema):
    code: str
    message: str


class ProductBasePriceResultSchema(Schema):
    updated: int
    unchanged: int
    skipped: int
    failed: int
    errors: list[ProductBasePriceErrorSchema]


class ProductBasePriceJobStartedSchema(Schema):
    job_id: str


class ProductBasePriceJobStartedResponse(
    Response[ProductBasePriceJobStartedSchema]
): ...


class ProductBasePriceJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    phase: str | None = None
    stage_done: int = 0
    stage_total: int = 0
    percent: float = 0
    result: ProductBasePriceResultSchema | None = None
    error: str | None = None


class ProductBasePriceJobStatusResponse(Response[ProductBasePriceJobStatusSchema]): ...
