from __future__ import annotations

from typing import Annotated, Literal

from ninja import Schema
from pydantic import StringConstraints

from .base import Response


class WarehousePurgeRequest(Schema):
    # must match the warehouse name (typed by the user as the confirmation)
    confirm_name: Annotated[str, StringConstraints(strip_whitespace=True)]


class WarehousePurgeResultSchema(Schema):
    items_deleted: int
    movements_deleted: int
    batches_deleted: int


class WarehousePurgeJobStartedSchema(Schema):
    job_id: str


class WarehousePurgeJobStartedResponse(Response[WarehousePurgeJobStartedSchema]): ...


class WarehousePurgeJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    phase: str | None = None
    stage_done: int = 0
    stage_total: int = 0
    percent: float = 0
    result: WarehousePurgeResultSchema | None = None
    error: str | None = None


class WarehousePurgeJobStatusResponse(Response[WarehousePurgeJobStatusSchema]): ...
