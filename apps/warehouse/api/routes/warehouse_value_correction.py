from __future__ import annotations

from django.contrib.auth.models import User
from django.http import HttpRequest
from ninja import Router, Status

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.warehouse_value_correction import (
    WarehouseValueCorrectionJobStartedResponse,
    WarehouseValueCorrectionJobStatusResponse,
    WarehouseValueCorrectionPreviewResponse,
    WarehouseValueCorrectionSchema,
)
from apps.warehouse.core.services.warehouse_value_correction import (
    warehouse_value_correction_service,
)
from apps.warehouse.core.services.warehouse_value_correction_jobs import (
    warehouse_value_correction_job_service,
)

# rewrites the purchase prices of the whole stock - superusers only
routes = Router(tags=["warehouse-value-correction"], auth=superuser_auth)


@routes.post("/preview", response={200: WarehouseValueCorrectionPreviewResponse})
def preview_warehouse_value_correction(
    request: HttpRequest, body: WarehouseValueCorrectionSchema
):
    return WarehouseValueCorrectionPreviewResponse(
        data=warehouse_value_correction_service.preview(body.target_value)
    )


@routes.post("", response={202: WarehouseValueCorrectionJobStartedResponse})
def start_warehouse_value_correction(
    request: HttpRequest, body: WarehouseValueCorrectionSchema
):
    """
    Queues the uniform rescaling of the purchase prices so that the total warehouse
    value hits the target. Poll `GET /jobs/{job_id}`.
    """
    user = request.user if isinstance(request.user, User) else None
    return Status(
        202,
        WarehouseValueCorrectionJobStartedResponse(
            data=warehouse_value_correction_job_service.start(body.target_value, user)
        ),
    )


@routes.get("/jobs/{job_id}", response={200: WarehouseValueCorrectionJobStatusResponse})
def get_warehouse_value_correction_job(request: HttpRequest, job_id: str):
    return WarehouseValueCorrectionJobStatusResponse(
        data=warehouse_value_correction_job_service.get_status(job_id)
    )
