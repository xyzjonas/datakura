from dataclasses import asdict
from typing import Any

from celery import shared_task
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.warehouse.core.exceptions import ApiBaseException, WarehouseGenericError

from apps.warehouse.core.services.data_import.progress import (
    ImportProgress,
    ProgressSnapshot,
)
from apps.warehouse.core.services.data_import.staging import (
    discard_staged,
    read_staged,
)
from apps.warehouse.core.services.product_spreadsheet import (
    ProductSpreadsheetError,
    ProductSpreadsheetImportService,
)
from apps.warehouse.core.schemas.product_base_price import (
    ProductBasePriceRecalculationSchema,
)
from apps.warehouse.core.services.product_base_price import product_base_price_service
from apps.warehouse.core.services.pdf_jobs import (
    PDF_SOFT_TIME_LIMIT,
    PDF_TIME_LIMIT,
)
from apps.warehouse.core.services.norm_backfill import norm_backfill_service
from apps.warehouse.core.services.warehouse_purge import warehouse_purge_service
from apps.warehouse.core.services.product_backups import product_backups_service
from apps.warehouse.core.services.settings_backups import settings_backups_service
from apps.warehouse.models.backup import BackupStatus, BackupTrigger
from apps.warehouse.core.services.inventory_snapshots import inventory_snapshot_service
from apps.warehouse.core.services.printing.service import (
    PRINT_MAX_RETRIES,
    run_print_task,
)
from apps.warehouse.core.services.snapshot_schedules import is_last_day_of_month
from apps.warehouse.models.warehouse import InventorySnapshotTriggerSource
from apps.warehouse.core.services.data_import.staged_import import (
    StagedWarehouse,
    run_staged_import,
)

PROGRESS_STATE = "PROGRESS"


@shared_task
def add(x: int, y: int) -> int:
    """Example task: proves the worker round-trip works."""
    return x + y


@shared_task(bind=True, name="data_import.run", time_limit=3 * 60 * 60)
def run_data_import(
    self,
    products: str | None,
    customers: str | None,
    warehouses: list[StagedWarehouse],
) -> dict[str, Any]:
    """
    Legacy data import on files staged by the API. The state is published through the
    task result backend (not the DB: the import transaction is invisible until commit).
    """

    def publish(snapshot: ProgressSnapshot) -> None:
        self.update_state(state=PROGRESS_STATE, meta=asdict(snapshot))

    return run_staged_import(products, customers, warehouses, sink=publish)


def _import_staged_spreadsheet(task, path: str) -> dict[str, Any]:
    def publish(snapshot: ProgressSnapshot) -> None:
        task.update_state(state=PROGRESS_STATE, meta=asdict(snapshot))

    try:
        service = ProductSpreadsheetImportService(read_staged(path))
        result = service.run(ImportProgress(publish))
        return {"status": "succeeded", "result": result.model_dump()}
    except ProductSpreadsheetError as exc:
        return {"status": "failed", "error": str(exc)}
    finally:
        discard_staged([path])


@shared_task(bind=True, name="products.spreadsheet_import", time_limit=60 * 60)
def run_product_spreadsheet_import(self, path: str) -> dict[str, Any]:
    """Row by row import of a staged product spreadsheet (see `ProductSpreadsheetImportService`)"""
    return _import_staged_spreadsheet(self, path)


def _progress(task, total_weight: float = 1.0) -> ImportProgress:
    def publish(snapshot: ProgressSnapshot) -> None:
        if task.request.id:  # called directly (not by a worker) otherwise
            task.update_state(state=PROGRESS_STATE, meta=asdict(snapshot))

    return ImportProgress(publish, total_weight=total_weight)


@shared_task(bind=True, name="products.backup", time_limit=30 * 60)
def run_product_backup(self, backup_id: int | None = None) -> int | None:
    """
    Full product catalog backup. Ad hoc runs get the id of the registered record, the
    periodic schedule (django-celery-beat) calls it without one.
    """
    if backup_id is None:
        backup_id = product_backups_service.create(BackupTrigger.SCHEDULED).pk
    progress = _progress(self)
    progress.begin_stage("backup", 1)
    backup = product_backups_service.run(backup_id, progress)
    progress.end_stage()
    return backup.pk if backup else None


@shared_task(bind=True, name="products.backup_restore", time_limit=90 * 60)
def run_product_restore(self, pre_restore_backup_id: int, path: str) -> dict[str, Any]:
    """Backs up the current catalog first, then imports the staged backup file"""
    progress = _progress(self)
    progress.begin_stage("pre_restore_backup", 1)
    backup = product_backups_service.run(pre_restore_backup_id)
    if backup is None or backup.status != BackupStatus.SUCCEEDED:
        discard_staged([path])
        error = backup.error if backup else "backup was deleted"
        return {"status": "failed", "error": f"Pre-restore backup failed: {error}"}
    return _import_staged_spreadsheet(self, path)


@shared_task(bind=True, name="settings.backup", time_limit=10 * 60)
def run_settings_backup(self, backup_id: int | None = None) -> int | None:
    """Export of the whole app configuration into a stored file"""
    if backup_id is None:
        backup_id = settings_backups_service.create(BackupTrigger.SCHEDULED).pk
    progress = _progress(self)
    progress.begin_stage("backup", 1)
    backup = settings_backups_service.run(backup_id, progress)
    progress.end_stage()
    return backup.pk if backup else None


@shared_task(bind=True, name="settings.backup_restore", time_limit=30 * 60)
def run_settings_restore(
    self, pre_restore_backup_id: int, backup_id: int
) -> dict[str, Any]:
    """Backs up the current settings first, then applies the stored backup"""
    progress = _progress(self)
    progress.begin_stage("pre_restore_backup", 0.4)
    pre_restore = settings_backups_service.run(pre_restore_backup_id, progress)
    if pre_restore is None or pre_restore.status != BackupStatus.SUCCEEDED:
        error = pre_restore.error if pre_restore else "backup was deleted"
        return {"status": "failed", "error": f"Pre-restore backup failed: {error}"}
    progress.end_stage()
    progress.begin_stage("restore", 0.6)
    try:
        summary = settings_backups_service.apply(backup_id, progress)
    except (ApiBaseException, ValidationError) as exc:
        return {"status": "failed", "error": str(exc)}
    progress.end_stage()
    progress.finish()
    return {"status": "succeeded", "result": summary.model_dump()}


@shared_task(bind=True, name="products.base_price_recalculation", time_limit=60 * 60)
def run_product_base_price_recalculation(
    self, params: dict[str, Any]
) -> dict[str, Any]:
    """Reprices all products matching the filters (see `ProductBasePriceRecalculationService`)"""

    def publish(snapshot: ProgressSnapshot) -> None:
        self.update_state(state=PROGRESS_STATE, meta=asdict(snapshot))

    try:
        result = product_base_price_service.run(
            ProductBasePriceRecalculationSchema(**params), ImportProgress(publish)
        )
        return {"status": "succeeded", "result": result.model_dump()}
    except WarehouseGenericError as exc:
        return {"status": "failed", "error": str(exc)}


@shared_task(bind=True, name="warehouse.value_correction", time_limit=60 * 60)
def run_warehouse_value_correction(self, correction_id: int) -> dict[str, Any]:
    """Rescales the purchase prices to hit the target stock value (see the service)"""
    from apps.warehouse.core.services.warehouse_value_correction import (
        warehouse_value_correction_service,
    )

    def publish(snapshot: ProgressSnapshot) -> None:
        self.update_state(state=PROGRESS_STATE, meta=asdict(snapshot))

    try:
        result = warehouse_value_correction_service.run(
            correction_id, ImportProgress(publish)
        )
        return {"status": "succeeded", "result": result.model_dump(mode="json")}
    except WarehouseGenericError as exc:
        return {"status": "failed", "error": str(exc)}


@shared_task(bind=True, name="norms.backfill", time_limit=60 * 60)
def run_norm_backfill(self) -> dict[str, Any]:
    """Fills product norms / customs nomenclature from the legacy metas"""

    def publish(snapshot: ProgressSnapshot) -> None:
        self.update_state(state=PROGRESS_STATE, meta=asdict(snapshot))

    result = norm_backfill_service.run(ImportProgress(publish))
    return result.model_dump()


@shared_task(bind=True, name="warehouse.purge", time_limit=3 * 60 * 60)
def run_warehouse_purge(self, warehouse_id: int, user_id: int | None) -> dict[str, Any]:
    """Irreversibly deletes all the stock of a warehouse (see `WarehousePurgeService`)"""
    result = warehouse_purge_service.run(warehouse_id, user_id, _progress(self))
    return result.model_dump()


@shared_task(name="email.send", time_limit=5 * 60)
def send_email_task(payload: dict[str, Any]) -> dict[str, Any]:
    """Delivers a queued e-mail, the result tells whether the server accepted it"""
    from apps.warehouse.core.services.email import email_service

    return email_service.run_queued(payload)


@shared_task(name="warehouse.create_scheduled_inventory_snapshot")
def create_scheduled_inventory_snapshot(last_day_only: bool = False) -> int | None:
    """
    Periodic task (django-celery-beat) capturing the inventory snapshot.

    `last_day_only` schedules fire on days 28-31 - the task is skipped (returns None)
    unless today really is the last day of the month.
    """
    today = timezone.localdate()
    if last_day_only and not is_last_day_of_month(today):
        return None

    # bucket_key only labels the run - without a cadence no deduplication applies, so
    # any number of schedules may legitimately fire on the same day.
    snapshot = inventory_snapshot_service.create_snapshot(
        trigger_source=InventorySnapshotTriggerSource.SCHEDULED,
        bucket_key=today.isoformat(),
    )
    return snapshot.id


@shared_task(
    bind=True,
    name="printers.print_job",
    time_limit=2 * 60,
    max_retries=PRINT_MAX_RETRIES,
)
def print_job(
    self,
    printer_code: str,
    job: dict[str, Any],
    options: dict[str, Any],
    audit: dict[str, Any] | None = None,
) -> None:
    """
    Delivers a print job (see `printing.service.encode_job`) to the printer, retrying
    transient errors. `audit` points to the record whose trail gets the outcome.
    """
    run_print_task(self, printer_code, job, options, audit)


@shared_task(name="printers.check_status", time_limit=10 * 60)
def check_printers_status() -> dict[str, int]:
    """Periodic task (django-celery-beat): pings the configured printers"""
    from apps.warehouse.core.services.printing.service import printing_service

    return printing_service.check_all()


@shared_task(
    name="documents.render_pdf",
    soft_time_limit=PDF_SOFT_TIME_LIMIT,
    time_limit=PDF_TIME_LIMIT,
)
def render_pdf(params: dict[str, Any]) -> str:
    """Renders a document to a PDF in the media folder, returns the relative path"""
    from apps.warehouse.core.services.pdf_jobs import pdf_job_service

    return pdf_job_service.render_to_file(params)


@shared_task(name="documents.cleanup_rendered_pdfs")
def cleanup_rendered_pdfs() -> int:
    """Periodic task (django-celery-beat): deletes day-old rendered PDFs"""
    from apps.warehouse.core.services.pdf_jobs import pdf_job_service

    return pdf_job_service.cleanup()
