from __future__ import annotations

from datetime import date
from typing import cast

from django.contrib.auth.models import User
from django.http import HttpRequest
from ninja import Body, Router

from apps.warehouse.core.auth import stock_adjustment_confirm_auth
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.stock_adjustments import (
    StockAdjustmentCreateSchema,
    StockAdjustmentDecisionSchema,
    StockAdjustmentListResponse,
    StockAdjustmentPermissionResponse,
    StockAdjustmentPermissionSchema,
    StockAdjustmentResponse,
    StockAdjustmentSnapshotCreateSchema,
    StockAdjustmentSnapshotListResponse,
    StockAdjustmentSnapshotResponse,
)
from apps.warehouse.core.services.stock_adjustments import (
    adjustment_to_schema,
    can_confirm,
    snapshot_to_schema,
    stock_adjustment_service,
)
from apps.warehouse.models.stock_adjustment import (
    StockAdjustmentReason,
    StockAdjustmentStatus,
)

# any logged in user may file adjustments, deciding needs the confirm permission
routes = Router(tags=["stock-adjustments"])


@routes.get("", response={200: StockAdjustmentListResponse})
def list_stock_adjustments(
    request: HttpRequest,
    status: StockAdjustmentStatus | None = None,
    reason: StockAdjustmentReason | None = None,
    product_id: int | None = None,
    product_code: str | None = None,
    user_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 50,
):
    return StockAdjustmentListResponse(
        data=stock_adjustment_service.list_adjustments(
            status=status,
            reason=reason,
            product_id=product_id,
            product_code=product_code,
            user_id=user_id,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
    )


@routes.post("", response={200: StockAdjustmentResponse})
def create_stock_adjustment(request: HttpRequest, body: StockAdjustmentCreateSchema):
    adjustment = stock_adjustment_service.create(
        cast(User, request.user),
        item_id=body.item_id,
        delta=body.delta,
        reason=body.reason,
        note=body.note,
    )
    return StockAdjustmentResponse(data=adjustment_to_schema(adjustment))


@routes.get("/permission", response={200: StockAdjustmentPermissionResponse})
def get_stock_adjustment_permission(request: HttpRequest):
    return StockAdjustmentPermissionResponse(
        data=StockAdjustmentPermissionSchema(
            can_confirm=can_confirm(cast(User, request.user))
        )
    )


@routes.get(
    "/snapshots",
    response={200: StockAdjustmentSnapshotListResponse},
    auth=stock_adjustment_confirm_auth,
)
def list_stock_adjustment_snapshots(request: HttpRequest):
    return StockAdjustmentSnapshotListResponse(
        data=[
            snapshot_to_schema(snapshot)
            for snapshot in stock_adjustment_service.list_snapshots()
        ]
    )


@routes.post(
    "/snapshots",
    response={200: StockAdjustmentSnapshotResponse},
    auth=stock_adjustment_confirm_auth,
)
def create_stock_adjustment_snapshot(
    request: HttpRequest, body: StockAdjustmentSnapshotCreateSchema
):
    snapshot = stock_adjustment_service.create_snapshot(
        cast(User, request.user), body.period_from, body.period_to
    )
    return StockAdjustmentSnapshotResponse(data=snapshot_to_schema(snapshot))


@routes.delete(
    "/snapshots/{snapshot_id}",
    response={200: EmptyResponse},
    auth=stock_adjustment_confirm_auth,
)
def delete_stock_adjustment_snapshot(request: HttpRequest, snapshot_id: int):
    """Only the latest snapshot can be deleted"""
    stock_adjustment_service.delete_snapshot(snapshot_id)
    return EmptyResponse()


@routes.post(
    "/{adjustment_id}/approve",
    response={200: StockAdjustmentResponse},
    auth=stock_adjustment_confirm_auth,
)
def approve_stock_adjustment(
    request: HttpRequest,
    adjustment_id: int,
    body: Body[StockAdjustmentDecisionSchema] = StockAdjustmentDecisionSchema(),
):
    adjustment = stock_adjustment_service.approve(
        adjustment_id, cast(User, request.user), body.note
    )
    return StockAdjustmentResponse(data=adjustment_to_schema(adjustment))


@routes.post(
    "/{adjustment_id}/reject",
    response={200: StockAdjustmentResponse},
    auth=stock_adjustment_confirm_auth,
)
def reject_stock_adjustment(
    request: HttpRequest,
    adjustment_id: int,
    body: Body[StockAdjustmentDecisionSchema] = StockAdjustmentDecisionSchema(),
):
    adjustment = stock_adjustment_service.reject(
        adjustment_id, cast(User, request.user), body.note
    )
    return StockAdjustmentResponse(data=adjustment_to_schema(adjustment))
