from __future__ import annotations

from django.http import HttpRequest
from ninja import File, Router
from ninja.files import UploadedFile

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.settings_backup import (
    GetSettingsBackupResponse,
    GetSettingsBackupSummaryResponse,
)
from apps.warehouse.core.services.settings_backup import settings_backup_service

# contains the whole configuration - superusers only
routes = Router(tags=["settings-backup"], auth=superuser_auth)


@routes.get("/export", response={200: GetSettingsBackupResponse})
def export_settings(request: HttpRequest):
    return GetSettingsBackupResponse(data=settings_backup_service.export_bundle())


@routes.post("/preview", response={200: GetSettingsBackupSummaryResponse})
def preview_settings_import(request: HttpRequest, file: File[UploadedFile]):
    """Dry run: what the import would create / update. Writes nothing."""
    bundle = settings_backup_service.parse(file.read())
    return GetSettingsBackupSummaryResponse(
        data=settings_backup_service.preview(bundle)
    )


@routes.post("/import", response={200: GetSettingsBackupSummaryResponse})
def import_settings(request: HttpRequest, file: File[UploadedFile]):
    """Applies the file atomically (upsert by natural key, never deletes)"""
    bundle = settings_backup_service.parse(file.read())
    return GetSettingsBackupSummaryResponse(data=settings_backup_service.apply(bundle))
