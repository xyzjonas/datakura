"""API facing part of the asynchronous warehouse value correction"""

import uuid
from decimal import Decimal
from typing import Any

from celery.result import AsyncResult
from django.contrib.auth.models import User
from loguru import logger

from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.core.schemas.warehouse_value_correction import (
    WarehouseValueCorrectionJobStartedSchema,
    WarehouseValueCorrectionJobStatusSchema,
    WarehouseValueCorrectionResultSchema,
)
from apps.warehouse.core.services.warehouse_value_correction import (
    warehouse_value_correction_service,
)
from apps.warehouse.tasks import PROGRESS_STATE, run_warehouse_value_correction

STATUS_SUCCEEDED = "succeeded"
_RUNNING_STATES = {"STARTED", "RETRY", PROGRESS_STATE}


class WarehouseValueCorrectionJobService:
    def start(
        self, target: Decimal, user: User | None
    ) -> WarehouseValueCorrectionJobStartedSchema:
        # fail fast (nothing to scale, bad rates, another run) instead of in the job
        warehouse_value_correction_service.preview(target)
        job_id = str(uuid.uuid4())
        correction = warehouse_value_correction_service.create_record(target, user)
        correction.task_id = job_id
        correction.save(update_fields=["task_id", "changed"])
        run_warehouse_value_correction.apply_async(args=[correction.pk], task_id=job_id)
        logger.info("Warehouse value correction {} queued", job_id)
        return WarehouseValueCorrectionJobStartedSchema(job_id=job_id)

    def get_status(self, job_id: str) -> WarehouseValueCorrectionJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"Job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            meta = task.info if isinstance(task.info, dict) else {}
            meta = {k: v for k, v in meta.items() if k != "stage"}
            return WarehouseValueCorrectionJobStatusSchema(
                job_id=job_id, state="running", **meta
            )
        if state == "SUCCESS":
            return self._finished(job_id, task.result)
        if state in ("FAILURE", "REVOKED"):
            logger.error(
                "Warehouse value correction {} crashed: {}", job_id, task.result
            )
            return WarehouseValueCorrectionJobStatusSchema(
                job_id=job_id,
                state="failed",
                error=f"Correction interrupted: {task.result}",
            )
        return WarehouseValueCorrectionJobStatusSchema(job_id=job_id, state="pending")

    @staticmethod
    def _finished(
        job_id: str, envelope: dict[str, Any]
    ) -> WarehouseValueCorrectionJobStatusSchema:
        if envelope.get("status") == STATUS_SUCCEEDED:
            return WarehouseValueCorrectionJobStatusSchema(
                job_id=job_id,
                state="succeeded",
                percent=100,
                phase="done",
                result=WarehouseValueCorrectionResultSchema(**envelope["result"]),
            )
        return WarehouseValueCorrectionJobStatusSchema(
            job_id=job_id, state="failed", error=envelope.get("error")
        )


warehouse_value_correction_job_service = WarehouseValueCorrectionJobService()
