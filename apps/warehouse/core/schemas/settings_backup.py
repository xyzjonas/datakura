from __future__ import annotations

from datetime import datetime
from typing import Any

from ninja import Schema

from .backup_job import BackupJobStartedSchema
from .base import BaseResponse, Response

SETTINGS_BACKUP_FORMAT_VERSION = 1


class SettingsBackupBundleSchema(Schema):
    """The whole exported file: versioned, one entry per settings section"""

    format_version: int
    exported_at: datetime
    sections: dict[str, Any]


class SettingsBackupSectionSummarySchema(Schema):
    key: str
    created: int = 0
    updated: int = 0
    unchanged: int = 0


class SettingsBackupSummarySchema(Schema):
    sections: list[SettingsBackupSectionSummarySchema]
    warnings: list[str]


class GetSettingsBackupResponse(BaseResponse):
    data: SettingsBackupBundleSchema


class GetSettingsBackupSummaryResponse(BaseResponse):
    data: SettingsBackupSummarySchema


class SettingsBackupSchema(Schema):
    """A stored settings backup file"""

    id: int
    filename: str
    size: int
    trigger: str
    status: str
    error: str
    created: datetime
    # Celery task of the backup (poll `GET /backups/jobs/{job_id}`)
    job_id: str


class GetSettingsBackupsResponse(BaseResponse):
    data: list[SettingsBackupSchema]


class SettingsBackupResponse(Response[SettingsBackupSchema]): ...


class SettingsBackupRestoreResponse(Response[BackupJobStartedSchema]): ...
