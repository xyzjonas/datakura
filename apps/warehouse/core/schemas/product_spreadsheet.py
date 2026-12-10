from __future__ import annotations

from typing import Literal

from ninja import Schema

from .base import Response


class ProductSpreadsheetErrorSchema(Schema):
    # row number as seen in the spreadsheet (the header is row 1)
    row: int
    code: str
    message: str


class ProductSpreadsheetResultSchema(Schema):
    created: int
    updated: int
    unchanged: int
    failed: int
    errors: list[ProductSpreadsheetErrorSchema]


class ProductSpreadsheetJobStartedSchema(Schema):
    job_id: str


class ProductSpreadsheetJobStartedResponse(
    Response[ProductSpreadsheetJobStartedSchema]
): ...


class ProductSpreadsheetJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    phase: str | None = None
    stage_done: int = 0
    stage_total: int = 0
    percent: float = 0
    result: ProductSpreadsheetResultSchema | None = None
    error: str | None = None


class ProductSpreadsheetJobStatusResponse(
    Response[ProductSpreadsheetJobStatusSchema]
): ...
