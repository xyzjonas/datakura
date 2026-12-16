from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from ninja import Schema
from pydantic import Field, model_validator

from apps.warehouse.core.schemas.product_spreadsheet import (
    ProductSpreadsheetJobStartedSchema,
)

from .base import BaseResponse, Response


class ProductBackupSchema(Schema):
    id: int
    filename: str
    count: int
    size: int
    trigger: str
    status: str
    error: str
    created: datetime
    # Celery task of the backup (poll `GET /backups/jobs/{job_id}`), empty for legacy rows
    job_id: str


class GetProductBackupsResponse(BaseResponse):
    data: list[ProductBackupSchema]


class ProductBackupResponse(Response[ProductBackupSchema]): ...


class ProductBackupRestoreResponse(Response[ProductSpreadsheetJobStartedSchema]): ...


class ProductBackupFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class ProductBackupScheduleUpdateSchema(Schema):
    enabled: bool = False
    frequency: ProductBackupFrequency = ProductBackupFrequency.DAILY
    # crontab convention: 0 = Sunday ... 6 = Saturday
    weekday: int | None = Field(default=None, ge=0, le=6)
    day_of_month: int | None = Field(default=None, ge=1, le=28)
    hour: int = Field(default=2, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)

    @model_validator(mode="after")
    def _required_by_frequency(self):
        if self.frequency == ProductBackupFrequency.WEEKLY and self.weekday is None:
            raise ValueError("weekday is required for frequency 'weekly'")
        if (
            self.frequency == ProductBackupFrequency.MONTHLY
            and self.day_of_month is None
        ):
            raise ValueError("day_of_month is required for frequency 'monthly'")
        return self


class ProductBackupScheduleSchema(ProductBackupScheduleUpdateSchema):
    last_run_at: datetime | None = None


class ProductBackupScheduleResponse(Response[ProductBackupScheduleSchema]): ...
