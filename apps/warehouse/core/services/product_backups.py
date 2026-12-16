"""File based (.xlsx) backups of the product catalog, see `ProductBackup`"""

from __future__ import annotations

import uuid
from typing import IO

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from loguru import logger

from apps.warehouse.core.exceptions import ApiBaseException, NotFoundException
from apps.warehouse.core.schemas.product_backup import ProductBackupSchema
from apps.warehouse.core.schemas.product_spreadsheet import (
    ProductSpreadsheetJobStartedSchema,
)
from apps.warehouse.core.services.data_import.staging import (
    discard_staged,
    stage_upload,
)
from apps.warehouse.core.services.product_spreadsheet import (
    ProductExportService,
    ProductSpreadsheetImportService,
)
from apps.warehouse.core.services.products import stock_product_service
from apps.warehouse.models.backup import BackupStatus, BackupTrigger, ProductBackup

BACKUP_DIR = "backups/products"
# prefetching is done per chunk, one giant `IN (...)` exceeds the SQLite variable limit
EXPORT_CHUNK_SIZE = 500


class ProductBackupsService:
    @staticmethod
    def _path(backup: ProductBackup) -> str:
        return f"{BACKUP_DIR}/{backup.filename}"

    @staticmethod
    def _get(backup_id: int) -> ProductBackup:
        try:
            return ProductBackup.objects.get(pk=backup_id)
        except ProductBackup.DoesNotExist:
            raise NotFoundException("Backup not found") from None

    @staticmethod
    def to_schema(backup: ProductBackup) -> ProductBackupSchema:
        return ProductBackupSchema(
            id=backup.pk,
            filename=backup.filename,
            count=backup.count,
            size=backup.size,
            trigger=backup.trigger,
            status=backup.status,
            error=backup.error,
            created=backup.created,
        )

    @classmethod
    def list_backups(cls) -> list[ProductBackupSchema]:
        return [cls.to_schema(b) for b in ProductBackup.objects.all()]

    @staticmethod
    def create(trigger: BackupTrigger) -> ProductBackup:
        """Registers a running backup, `run` does the work"""
        return ProductBackup.objects.create(trigger=trigger)

    @classmethod
    def start(
        cls, trigger: BackupTrigger = BackupTrigger.MANUAL
    ) -> ProductBackupSchema:
        """Registers a backup and queues it in the worker"""
        from apps.warehouse.tasks import run_product_backup

        backup = cls.create(trigger)
        try:
            run_product_backup.apply_async(args=[backup.pk])
        except Exception as exc:
            cls._fail(backup, f"Could not queue the backup: {exc}")
            raise
        return cls.to_schema(backup)

    @classmethod
    def run(cls, backup_id: int) -> ProductBackup | None:
        """Builds the full (unfiltered) export and stores it, failures are recorded"""
        backup = ProductBackup.objects.filter(pk=backup_id).first()
        if backup is None:  # deleted meanwhile
            return None
        path: str | None = None
        try:
            products = stock_product_service.filtered()
            count = products.count()
            content = ProductExportService.build(
                products.iterator(chunk_size=EXPORT_CHUNK_SIZE)
            )
            filename = f"products-{timezone.localtime():%Y%m%d-%H%M%S}-{backup.pk}.xlsx"
            path = default_storage.save(
                f"{BACKUP_DIR}/{filename}", ContentFile(content)
            )
        except Exception as exc:
            logger.exception("Product backup {} failed", backup_id)
            if path:
                discard_staged([path])
            return cls._fail(backup, str(exc) or exc.__class__.__name__)
        backup.filename = path.rsplit("/", 1)[-1]
        backup.count = count
        backup.size = len(content)
        backup.status = BackupStatus.SUCCEEDED
        backup.error = ""
        backup.save()
        logger.info("Product backup {} stored as '{}'", backup.pk, path)
        return backup

    @staticmethod
    def _fail(backup: ProductBackup, error: str) -> ProductBackup:
        backup.status = BackupStatus.FAILED
        backup.error = error[:2000]
        backup.save()
        return backup

    @classmethod
    def open_file(cls, backup_id: int) -> tuple[str, IO[bytes]]:
        backup = cls._get(backup_id)
        if backup.status != BackupStatus.SUCCEEDED or not default_storage.exists(
            cls._path(backup)
        ):
            raise NotFoundException("Backup file not found")
        return backup.filename, default_storage.open(cls._path(backup), "rb")

    @classmethod
    def delete(cls, backup_id: int) -> ProductBackupSchema:
        backup = cls._get(backup_id)
        schema = cls.to_schema(backup)
        if backup.filename:
            # a file missing on disk is fine, `FileSystemStorage.delete` tolerates it
            discard_staged([cls._path(backup)])
        backup.delete()
        return schema

    @classmethod
    def restore(cls, backup_id: int) -> ProductSpreadsheetJobStartedSchema:
        """
        Queues the (upsert) spreadsheet import of a backup, preceded by a fresh backup
        of the current state. The returned job is polled via the import job endpoint.
        """
        from apps.warehouse.tasks import run_product_restore

        backup = cls._get(backup_id)
        if backup.status != BackupStatus.SUCCEEDED:
            raise ApiBaseException("Only a succeeded backup can be restored", 400)
        path = cls._path(backup)
        if not default_storage.exists(path):
            raise NotFoundException("Backup file not found")
        with default_storage.open(path, "rb") as stored:
            content = stored.read()
        ProductSpreadsheetImportService.validate(content)

        job_id = str(uuid.uuid4())
        # the import discards its input, hence a staged copy instead of the backup
        staged = stage_upload(job_id, "products", ContentFile(content), suffix="xlsx")
        pre_restore = cls.create(BackupTrigger.PRE_RESTORE)
        try:
            run_product_restore.apply_async(
                args=[pre_restore.pk, staged], task_id=job_id
            )
        except Exception as exc:
            discard_staged([staged])
            cls._fail(pre_restore, f"Could not queue the restore: {exc}")
            raise
        logger.info("Restore of product backup {} queued as {}", backup_id, job_id)
        return ProductSpreadsheetJobStartedSchema(job_id=job_id)


product_backups_service = ProductBackupsService()
