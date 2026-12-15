from __future__ import annotations

from datetime import datetime
from typing import Any

from ninja import Schema

from .base import BaseResponse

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
