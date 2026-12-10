"""API facing part of the asynchronous product spreadsheet import"""

import uuid
from typing import Any

from celery.result import AsyncResult
from django.core.files.uploadedfile import UploadedFile
from loguru import logger

from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.core.schemas.product_spreadsheet import (
    ProductSpreadsheetJobStartedSchema,
    ProductSpreadsheetJobStatusSchema,
    ProductSpreadsheetResultSchema,
)
from apps.warehouse.core.services.data_import.staging import (
    discard_staged,
    stage_upload,
)
from apps.warehouse.core.services.product_spreadsheet import (
    ProductSpreadsheetError,
    ProductSpreadsheetImportService,
)
from apps.warehouse.tasks import PROGRESS_STATE, run_product_spreadsheet_import

STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"
_RUNNING_STATES = {"STARTED", "RETRY", PROGRESS_STATE}
_STAGE_LABEL = "products"


class ProductSpreadsheetJobService:
    def start(self, file: UploadedFile) -> ProductSpreadsheetJobStartedSchema:
        if not (file.name or "").lower().endswith(".xlsx"):
            raise ProductSpreadsheetError("Only .xlsx files are supported")
        # reject a broken file right away instead of failing the job later
        ProductSpreadsheetImportService.validate(file.read())
        file.seek(0)

        job_id = str(uuid.uuid4())
        path = stage_upload(job_id, _STAGE_LABEL, file, suffix="xlsx")
        try:
            run_product_spreadsheet_import.apply_async(args=[path], task_id=job_id)
        except Exception:
            discard_staged([path])
            raise
        logger.info("Product spreadsheet import {} queued", job_id)
        return ProductSpreadsheetJobStartedSchema(job_id=job_id)

    def get_status(self, job_id: str) -> ProductSpreadsheetJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"Import job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            meta = task.info if isinstance(task.info, dict) else {}
            meta = {k: v for k, v in meta.items() if k != "stage"}
            return ProductSpreadsheetJobStatusSchema(
                job_id=job_id, state="running", **meta
            )
        if state == "SUCCESS":
            return self._finished(job_id, task.result)
        if state in ("FAILURE", "REVOKED"):
            logger.error("Product import job {} crashed: {}", job_id, task.result)
            return ProductSpreadsheetJobStatusSchema(
                job_id=job_id,
                state="failed",
                error=f"Import interrupted: {task.result}",
            )
        return ProductSpreadsheetJobStatusSchema(job_id=job_id, state="pending")

    @staticmethod
    def _finished(
        job_id: str, envelope: dict[str, Any]
    ) -> ProductSpreadsheetJobStatusSchema:
        if envelope.get("status") == STATUS_SUCCEEDED:
            return ProductSpreadsheetJobStatusSchema(
                job_id=job_id,
                state="succeeded",
                percent=100,
                phase="done",
                result=ProductSpreadsheetResultSchema(**envelope["result"]),
            )
        return ProductSpreadsheetJobStatusSchema(
            job_id=job_id, state="failed", error=envelope.get("error")
        )
