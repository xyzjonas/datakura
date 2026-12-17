"""State of the Celery tasks behind both backup kinds (create, restore)"""

import uuid
from typing import Any

from celery.result import AsyncResult
from loguru import logger

from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.core.schemas.backup_job import BackupJobStatusSchema

PROGRESS_STATE = "PROGRESS"
STATUS_SUCCEEDED = "succeeded"
_RUNNING_STATES = {"STARTED", "RETRY", PROGRESS_STATE}


class BackupJobService:
    @classmethod
    def get_status(cls, job_id: str) -> BackupJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"Backup job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            meta = task.info if isinstance(task.info, dict) else {}
            return BackupJobStatusSchema(job_id=job_id, state="running", **meta)
        if state == "SUCCESS":
            return cls._finished(job_id, task.result)
        if state in ("FAILURE", "REVOKED"):
            logger.error("Backup job {} crashed: {}", job_id, task.result)
            return BackupJobStatusSchema(
                job_id=job_id,
                state="failed",
                error=f"Backup interrupted: {task.result}",
            )
        # Celery reports unknown ids as PENDING, too
        return BackupJobStatusSchema(job_id=job_id, state="pending")

    @staticmethod
    def _finished(job_id: str, outcome: Any) -> BackupJobStatusSchema:
        # restores return an envelope, backups the id of their (self reporting) record
        if isinstance(outcome, dict) and outcome.get("status") != STATUS_SUCCEEDED:
            return BackupJobStatusSchema(
                job_id=job_id, state="failed", error=outcome.get("error")
            )
        result = outcome.get("result") if isinstance(outcome, dict) else None
        return BackupJobStatusSchema(
            job_id=job_id,
            state="succeeded",
            percent=100,
            phase="done",
            result=result,
        )
