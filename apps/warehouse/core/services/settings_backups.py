"""File based (.json) backups of the app settings, see `SettingsBackup`"""

from __future__ import annotations

import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from loguru import logger

from apps.warehouse.core.exceptions import (
    ApiBaseException,
    NotFoundException,
)
from apps.warehouse.core.schemas.backup_job import BackupJobStartedSchema
from apps.warehouse.core.schemas.settings_backup import SettingsBackupSchema
from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.core.services.data_import.staging import discard_staged
from apps.warehouse.core.services.file_backups import FileBackupsService
from apps.warehouse.core.services.settings_backup import settings_backup_service
from apps.warehouse.models.backup import BackupStatus, BackupTrigger, SettingsBackup

BACKUP_DIR = "backups/settings"


class SettingsBackupsService(FileBackupsService[SettingsBackup]):
    model = SettingsBackup
    backup_dir = BACKUP_DIR

    @staticmethod
    def to_schema(backup: SettingsBackup) -> SettingsBackupSchema:
        return SettingsBackupSchema(
            id=backup.pk,
            filename=backup.filename,
            size=backup.size,
            trigger=backup.trigger,
            status=backup.status,
            error=backup.error,
            created=backup.created,
            job_id=backup.task_id,
        )

    @classmethod
    def list_backups(cls) -> list[SettingsBackupSchema]:
        return [cls.to_schema(b) for b in SettingsBackup.objects.all()]

    @staticmethod
    def create(trigger: BackupTrigger, task_id: str = "") -> SettingsBackup:
        """Registers a running backup, `run` does the work"""
        return SettingsBackup.objects.create(trigger=trigger, task_id=task_id)

    @classmethod
    def start(
        cls, trigger: BackupTrigger = BackupTrigger.MANUAL
    ) -> SettingsBackupSchema:
        """Registers a backup and queues it in the worker"""
        from apps.warehouse.tasks import run_settings_backup

        backup = cls.create(trigger, task_id=str(uuid.uuid4()))
        try:
            run_settings_backup.apply_async(args=[backup.pk], task_id=backup.task_id)
        except Exception as exc:
            cls._fail(backup, f"Could not queue the backup: {exc}")
            raise
        return cls.to_schema(backup)

    @classmethod
    def run(
        cls, backup_id: int, progress: ImportProgress | None = None
    ) -> SettingsBackup | None:
        """Exports the settings and stores them, failures are recorded"""
        backup = SettingsBackup.objects.filter(pk=backup_id).first()
        if backup is None:  # deleted meanwhile
            return None
        progress = progress or ImportProgress()
        path: str | None = None
        try:
            content = (
                settings_backup_service.export_bundle(progress)
                .model_dump_json(indent=2)
                .encode()
            )
            progress.set_phase("storing")
            filename = f"settings-{timezone.localtime():%Y%m%d-%H%M%S}-{backup.pk}.json"
            path = default_storage.save(
                f"{BACKUP_DIR}/{filename}", ContentFile(content)
            )
        except Exception as exc:
            logger.exception("Settings backup {} failed", backup_id)
            if path:
                discard_staged([path])
            return cls._fail(backup, str(exc) or exc.__class__.__name__)
        backup.filename = path.rsplit("/", 1)[-1]
        backup.size = len(content)
        backup.status = BackupStatus.SUCCEEDED
        backup.error = ""
        backup.save()
        logger.info("Settings backup {} stored as '{}'", backup.pk, path)
        return backup

    @classmethod
    def delete(cls, backup_id: int) -> SettingsBackupSchema:
        backup = cls._get(backup_id)
        schema = cls.to_schema(backup)
        cls._discard_file(backup)
        backup.delete()
        return schema

    @classmethod
    def restore(cls, backup_id: int) -> BackupJobStartedSchema:
        """
        Queues the (upsert) import of a backup, preceded by a fresh backup of the
        current state. The returned job is polled via the backup job endpoint.
        """
        from apps.warehouse.tasks import run_settings_restore

        backup = cls._get(backup_id)
        if backup.status != BackupStatus.SUCCEEDED:
            raise ApiBaseException("Only a succeeded backup can be restored", 400)
        # reject a broken file right away instead of failing the job later
        settings_backup_service.parse(cls._read(backup))

        job_id = str(uuid.uuid4())
        pre_restore = cls.create(BackupTrigger.PRE_RESTORE, task_id=job_id)
        try:
            run_settings_restore.apply_async(
                args=[pre_restore.pk, backup.pk], task_id=job_id
            )
        except Exception as exc:
            cls._fail(pre_restore, f"Could not queue the restore: {exc}")
            raise
        logger.info("Restore of settings backup {} queued as {}", backup_id, job_id)
        return BackupJobStartedSchema(job_id=job_id)

    @classmethod
    def apply(cls, backup_id: int, progress: ImportProgress | None = None):
        """Imports a stored backup (the restore task), see `SettingsBackupService.apply`"""
        backup = SettingsBackup.objects.filter(pk=backup_id).first()
        if backup is None:
            raise NotFoundException("Backup was deleted")
        bundle = settings_backup_service.parse(cls._read(backup))
        return settings_backup_service.apply(bundle, progress)

    @classmethod
    def _read(cls, backup: SettingsBackup) -> bytes:
        path = cls._path(backup)
        if not backup.filename or not default_storage.exists(path):
            raise NotFoundException("Backup file not found")
        with default_storage.open(path, "rb") as stored:
            return stored.read()


settings_backups_service = SettingsBackupsService()
