from __future__ import annotations

from django.http import FileResponse, HttpRequest
from ninja import Router, Status

from apps.warehouse.core.schemas.product_backup import (
    GetProductBackupsResponse,
    ProductBackupResponse,
    ProductBackupRestoreResponse,
    ProductBackupScheduleResponse,
    ProductBackupScheduleUpdateSchema,
)
from apps.warehouse.core.services.product_backup_schedule import (
    product_backup_schedule_service,
)
from apps.warehouse.core.services.product_backups import product_backups_service

routes = Router(tags=["product-backups"])

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@routes.get("", response={200: GetProductBackupsResponse})
def get_product_backups(request: HttpRequest):
    return GetProductBackupsResponse(data=product_backups_service.list_backups())


@routes.post("", response={202: ProductBackupResponse})
def create_product_backup(request: HttpRequest):
    """Queues a manual backup, the new (running) record is returned right away"""
    return Status(202, ProductBackupResponse(data=product_backups_service.start()))


@routes.get("/schedule", response={200: ProductBackupScheduleResponse})
def get_product_backup_schedule(request: HttpRequest):
    return ProductBackupScheduleResponse(data=product_backup_schedule_service.get())


@routes.put("/schedule", response={200: ProductBackupScheduleResponse})
def update_product_backup_schedule(
    request: HttpRequest, body: ProductBackupScheduleUpdateSchema
):
    return ProductBackupScheduleResponse(
        data=product_backup_schedule_service.update(body)
    )


@routes.get("/{backup_id}/download", response={200: bytes})
def download_product_backup(request: HttpRequest, backup_id: int):
    filename, file = product_backups_service.open_file(backup_id)
    return FileResponse(
        file,
        as_attachment=True,
        filename=filename,
        content_type=XLSX_CONTENT_TYPE,
    )


@routes.post("/{backup_id}/restore", response={202: ProductBackupRestoreResponse})
def restore_product_backup(request: HttpRequest, backup_id: int):
    """
    Queues the import of the backup (upsert by code, products are never deleted)
    after a pre-restore backup. Poll `GET /products/import/jobs/{job_id}`.
    """
    return Status(
        202,
        ProductBackupRestoreResponse(data=product_backups_service.restore(backup_id)),
    )


@routes.delete("/{backup_id}", response={200: ProductBackupResponse})
def delete_product_backup(request: HttpRequest, backup_id: int):
    return ProductBackupResponse(data=product_backups_service.delete(backup_id))
