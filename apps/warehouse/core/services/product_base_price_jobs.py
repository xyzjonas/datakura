"""API facing part of the asynchronous product base price recalculation"""

import uuid
from typing import Any

from celery.result import AsyncResult
from loguru import logger

from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.core.schemas.product_base_price import (
    ProductBasePriceJobStartedSchema,
    ProductBasePriceJobStatusSchema,
    ProductBasePriceRecalculationSchema,
    ProductBasePriceResultSchema,
)
from apps.warehouse.core.services.product_base_price import product_base_price_service
from apps.warehouse.tasks import PROGRESS_STATE, run_product_base_price_recalculation

STATUS_SUCCEEDED = "succeeded"
_RUNNING_STATES = {"STARTED", "RETRY", PROGRESS_STATE}


class ProductBasePriceJobService:
    def start(
        self, params: ProductBasePriceRecalculationSchema
    ) -> ProductBasePriceJobStartedSchema:
        # fail fast (e.g. no coefficient configured) instead of failing the job later
        product_base_price_service.resolve_coefficient(params)
        job_id = str(uuid.uuid4())
        run_product_base_price_recalculation.apply_async(
            args=[params.model_dump()], task_id=job_id
        )
        logger.info("Product base price recalculation {} queued", job_id)
        return ProductBasePriceJobStartedSchema(job_id=job_id)

    def get_status(self, job_id: str) -> ProductBasePriceJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"Job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            meta = task.info if isinstance(task.info, dict) else {}
            meta = {k: v for k, v in meta.items() if k != "stage"}
            return ProductBasePriceJobStatusSchema(
                job_id=job_id, state="running", **meta
            )
        if state == "SUCCESS":
            return self._finished(job_id, task.result)
        if state in ("FAILURE", "REVOKED"):
            logger.error("Base price recalculation {} crashed: {}", job_id, task.result)
            return ProductBasePriceJobStatusSchema(
                job_id=job_id,
                state="failed",
                error=f"Recalculation interrupted: {task.result}",
            )
        return ProductBasePriceJobStatusSchema(job_id=job_id, state="pending")

    @staticmethod
    def _finished(
        job_id: str, envelope: dict[str, Any]
    ) -> ProductBasePriceJobStatusSchema:
        if envelope.get("status") == STATUS_SUCCEEDED:
            return ProductBasePriceJobStatusSchema(
                job_id=job_id,
                state="succeeded",
                percent=100,
                phase="done",
                result=ProductBasePriceResultSchema(**envelope["result"]),
            )
        return ProductBasePriceJobStatusSchema(
            job_id=job_id, state="failed", error=envelope.get("error")
        )
