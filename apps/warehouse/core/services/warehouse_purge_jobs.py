"""API facing part of the asynchronous warehouse purge: start a job, read its state"""

import uuid

from celery.result import AsyncResult
from loguru import logger

from apps.warehouse.core.exceptions import NotFoundException, WarehouseGenericError
from apps.warehouse.core.schemas.warehouse_purge import (
    WarehousePurgeJobStartedSchema,
    WarehousePurgeJobStatusSchema,
    WarehousePurgeResultSchema,
)
from apps.warehouse.models.warehouse import Warehouse
from apps.warehouse.tasks import PROGRESS_STATE, run_warehouse_purge

_RUNNING_STATES = {"STARTED", "RETRY", PROGRESS_STATE}
_PROGRESS_FIELDS = ("phase", "stage_done", "stage_total", "percent")


class WarehousePurgeJobService:
    def start(
        self, warehouse_id: int, confirm_name: str, user_id: int
    ) -> WarehousePurgeJobStartedSchema:
        warehouse = Warehouse.objects.filter(pk=warehouse_id).first()
        if warehouse is None:
            raise NotFoundException(f"Warehouse {warehouse_id} not found")
        if confirm_name != warehouse.name:
            raise WarehouseGenericError(
                "Confirmation does not match the warehouse name"
            )

        job_id = str(uuid.uuid4())
        run_warehouse_purge.apply_async(args=(warehouse.pk, user_id), task_id=job_id)
        logger.warning(
            "Purge of warehouse '{}' queued as job {} by user {}",
            warehouse.name,
            job_id,
            user_id,
        )
        return WarehousePurgeJobStartedSchema(job_id=job_id)

    def get_status(self, job_id: str) -> WarehousePurgeJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"Purge job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            info = task.info if isinstance(task.info, dict) else {}
            meta = {k: info[k] for k in _PROGRESS_FIELDS if k in info}
            return WarehousePurgeJobStatusSchema(job_id=job_id, state="running", **meta)
        if state == "SUCCESS":
            return WarehousePurgeJobStatusSchema(
                job_id=job_id,
                state="succeeded",
                percent=100,
                phase="done",
                result=WarehousePurgeResultSchema(**task.result),
            )
        if state in ("FAILURE", "REVOKED"):
            logger.error("Warehouse purge job {} crashed: {}", job_id, task.result)
            return WarehousePurgeJobStatusSchema(
                job_id=job_id, state="failed", error=f"Purge interrupted: {task.result}"
            )
        # Celery reports unknown ids as PENDING, too
        return WarehousePurgeJobStatusSchema(job_id=job_id, state="pending")


warehouse_purge_job_service = WarehousePurgeJobService()
