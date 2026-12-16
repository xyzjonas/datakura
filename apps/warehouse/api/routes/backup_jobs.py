from __future__ import annotations

from django.http import HttpRequest
from ninja import Router

from apps.warehouse.core.schemas.backup_job import BackupJobStatusResponse
from apps.warehouse.core.services.backup_jobs import BackupJobService

routes = Router(tags=["backup-jobs"])


@routes.get("/{job_id}", response={200: BackupJobStatusResponse})
def get_backup_job(request: HttpRequest, job_id: str):
    """State / progress of any backup task (products or settings, create or restore)"""
    return BackupJobStatusResponse(data=BackupJobService.get_status(job_id))
