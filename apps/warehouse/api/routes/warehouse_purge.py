from __future__ import annotations

from typing import cast

from django.http import HttpRequest
from ninja import Router, Status

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.warehouse_purge import (
    WarehousePurgeJobStartedResponse,
    WarehousePurgeJobStatusResponse,
    WarehousePurgeRequest,
)
from apps.warehouse.core.services.warehouse_purge_jobs import (
    warehouse_purge_job_service,
)

# irreversible - superusers only
routes = Router(tags=["warehouse-purge"], auth=superuser_auth)


@routes.post("/{warehouse_id}", response={202: WarehousePurgeJobStartedResponse})
def start_warehouse_purge(
    request: HttpRequest, warehouse_id: int, body: WarehousePurgeRequest
):
    """
    Queues the irreversible deletion of all the stock (items, movements, batches) of
    the warehouse. Poll `GET /jobs/{job_id}` for progress and the counts.
    """
    return Status(
        202,
        WarehousePurgeJobStartedResponse(
            data=warehouse_purge_job_service.start(
                warehouse_id, body.confirm_name, cast(int, request.user.pk)
            )
        ),
    )


@routes.get("/jobs/{job_id}", response={200: WarehousePurgeJobStatusResponse})
def get_warehouse_purge_job(request: HttpRequest, job_id: str):
    return WarehousePurgeJobStatusResponse(
        data=warehouse_purge_job_service.get_status(job_id)
    )
