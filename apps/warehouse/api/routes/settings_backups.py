from __future__ import annotations

from django.http import FileResponse, HttpRequest
from ninja import Router, Status

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.settings_backup import (
    GetSettingsBackupsResponse,
    SettingsBackupResponse,
    SettingsBackupRestoreResponse,
)
from apps.warehouse.core.services.settings_backups import settings_backups_service

# the files contain the whole configuration - superusers only
routes = Router(tags=["settings-backups"], auth=superuser_auth)


@routes.get("", response={200: GetSettingsBackupsResponse})
def get_settings_backups(request: HttpRequest):
    return GetSettingsBackupsResponse(data=settings_backups_service.list_backups())


@routes.post("", response={202: SettingsBackupResponse})
def create_settings_backup(request: HttpRequest):
    """Queues a manual backup, the new (running) record is returned right away"""
    return Status(202, SettingsBackupResponse(data=settings_backups_service.start()))


@routes.get("/{backup_id}/download", response={200: bytes})
def download_settings_backup(request: HttpRequest, backup_id: int):
    filename, file = settings_backups_service.open_file(backup_id)
    return FileResponse(
        file,
        as_attachment=True,
        filename=filename,
        content_type="application/json",
    )


@routes.post("/{backup_id}/restore", response={202: SettingsBackupRestoreResponse})
def restore_settings_backup(request: HttpRequest, backup_id: int):
    """
    Queues the import of the backup (upsert, nothing is deleted) after a pre-restore
    backup. Poll `GET /backups/jobs/{job_id}`.
    """
    return Status(
        202,
        SettingsBackupRestoreResponse(data=settings_backups_service.restore(backup_id)),
    )


@routes.delete("/{backup_id}", response={200: SettingsBackupResponse})
def delete_settings_backup(request: HttpRequest, backup_id: int):
    return SettingsBackupResponse(data=settings_backups_service.delete(backup_id))
