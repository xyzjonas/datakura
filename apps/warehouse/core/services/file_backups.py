"""Shared plumbing of the file based backups (`FileBackup` models)"""

from __future__ import annotations

from typing import IO, ClassVar, cast

from django.core.files.storage import default_storage

from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.core.services.data_import.staging import discard_staged
from apps.warehouse.models.backup import BackupStatus, FileBackup


class FileBackupsService[B: FileBackup]:
    """List / get / delete / open / fail, subclasses bind the model and the directory"""

    model: ClassVar[type[FileBackup]]
    backup_dir: ClassVar[str]

    @classmethod
    def _path(cls, backup: B) -> str:
        return f"{cls.backup_dir}/{backup.filename}"

    @classmethod
    def _get(cls, backup_id: int) -> B:
        try:
            return cast(B, cls.model._default_manager.get(pk=backup_id))
        except cls.model.DoesNotExist:
            raise NotFoundException("Backup not found") from None

    @classmethod
    def _fail(cls, backup: B, error: str) -> B:
        backup.status = BackupStatus.FAILED
        backup.error = error[:2000]
        backup.save()
        return backup

    @classmethod
    def _discard_file(cls, backup: B) -> None:
        if backup.filename:
            # a file missing on disk is fine, `FileSystemStorage.delete` tolerates it
            discard_staged([cls._path(backup)])

    @classmethod
    def open_file(cls, backup_id: int) -> tuple[str, IO[bytes]]:
        backup = cls._get(backup_id)
        if backup.status != BackupStatus.SUCCEEDED or not default_storage.exists(
            cls._path(backup)
        ):
            raise NotFoundException("Backup file not found")
        return backup.filename, default_storage.open(cls._path(backup), "rb")
