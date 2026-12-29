from datetime import datetime

from django.http import HttpRequest
from ninja import Router, Query
from ninja.pagination import paginate

from apps.warehouse.api.pagination import (
    InventorySnapshotItemsPagination,
    InventorySnapshotsPagination,
    WarehouseMovementsPagination,
)
from apps.warehouse.core.schemas.analytics import (
    DeleteInventorySnapshotResponse,
    GetInventorySnapshotResponse,
    GetLatestInventoryValueResponse,
    GetMonthlyMetricResponse,
    GetRecentActivityResponse,
    GetRecentOrdersActivityResponse,
    GetRecentOrdersResponse,
    GetRecentWarehouseMovementsResponse,
    InventorySnapshotCreateSchema,
    InventorySnapshotLineSchema,
    InventorySnapshotSummarySchema,
    WarehouseMovementSchema,
)
from apps.warehouse.core.services.analytics import analytics_service
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.inventory_snapshots import inventory_snapshot_service
from apps.warehouse.core.services.movements import movement_service

routes = Router(tags=["analytics"])


@routes.get("/inventory-value", response={200: GetLatestInventoryValueResponse})
def get_inventory_value(request: HttpRequest):
    return GetLatestInventoryValueResponse(
        data=inventory_snapshot_service.get_latest_snapshot_value()
    )


@routes.get("/monthly-turnover", response={200: GetMonthlyMetricResponse})
def get_monthly_turnover(request: HttpRequest):
    return GetMonthlyMetricResponse(data=analytics_service.get_monthly_turnover())


@routes.get("/monthly-profit", response={200: GetMonthlyMetricResponse})
def get_monthly_profit(request: HttpRequest):
    return GetMonthlyMetricResponse(data=analytics_service.get_monthly_profit())


@routes.get("/recent-activity", response={200: GetRecentActivityResponse})
def get_recent_activity(request: HttpRequest):
    return GetRecentActivityResponse(data=audit_service.get_recent_activity(limit=8))


@routes.get("/recent-orders", response={200: GetRecentOrdersResponse})
def get_recent_orders(request: HttpRequest, days: int = 14):
    return GetRecentOrdersResponse(
        data=analytics_service.get_active_warehouse_orders(days=days)
    )


@routes.get("/recent-orders-activity", response={200: GetRecentOrdersActivityResponse})
def get_recent_orders_activity(request: HttpRequest, days: int = 14):
    return GetRecentOrdersActivityResponse(
        data=analytics_service.get_active_orders(days=days)
    )


@routes.get(
    "/inventory-snapshots", response={200: list[InventorySnapshotSummarySchema]}
)
@paginate(InventorySnapshotsPagination)
def get_inventory_snapshots(request: HttpRequest):
    return inventory_snapshot_service.list_snapshots_queryset()


@routes.post("/inventory-snapshots", response={200: GetInventorySnapshotResponse})
def create_inventory_snapshot(
    request: HttpRequest,
    body: InventorySnapshotCreateSchema,
):
    snapshot = inventory_snapshot_service.create_snapshot(
        cadence=body.cadence,
        force=body.force,
    )
    return GetInventorySnapshotResponse(data=snapshot)


@routes.get(
    "/inventory-snapshots/{snapshot_id}",
    response={200: GetInventorySnapshotResponse},
)
def get_inventory_snapshot(request: HttpRequest, snapshot_id: int):
    return GetInventorySnapshotResponse(
        data=inventory_snapshot_service.get_snapshot(snapshot_id)
    )


@routes.delete(
    "/inventory-snapshots/{snapshot_id}",
    response={200: DeleteInventorySnapshotResponse},
)
def delete_inventory_snapshot(request: HttpRequest, snapshot_id: int):
    inventory_snapshot_service.delete_latest_snapshot(snapshot_id)
    return DeleteInventorySnapshotResponse()


@routes.get(
    "/inventory-snapshots/{snapshot_id}/items",
    response={200: list[InventorySnapshotLineSchema]},
)
@paginate(InventorySnapshotItemsPagination)
def get_inventory_snapshot_items(
    request: HttpRequest,
    snapshot_id: int,
    search: str | None = Query(None),
):
    return inventory_snapshot_service.get_items_queryset(snapshot_id, search=search)


@routes.get("/warehouse-movements", response={200: list[WarehouseMovementSchema]})
@paginate(WarehouseMovementsPagination)
def get_warehouse_movements(
    request: HttpRequest,
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
    stock_product_id: int | None = Query(None),
    location_from_id: int | None = Query(None),
    location_to_id: int | None = Query(None),
    batch_id: int | None = Query(None),
    worker_id: int | None = Query(None),
    order_code: str | None = Query(None),
    stock_product_code: str | None = Query(None),
    location_from_code: str | None = Query(None),
    location_to_code: str | None = Query(None),
    batch_code: str | None = Query(None),
    search: str | None = Query(None),
):
    return movement_service.get_movements_queryset(
        from_date=from_date,
        to_date=to_date,
        stock_product_id=stock_product_id,
        location_from_id=location_from_id,
        location_to_id=location_to_id,
        batch_id=batch_id,
        worker_id=worker_id,
        order_code=order_code,
        stock_product_code=stock_product_code,
        location_from_code=location_from_code,
        location_to_code=location_to_code,
        batch_code=batch_code,
        search=search,
    )


@routes.get(
    "/recent-warehouse-movements", response={200: GetRecentWarehouseMovementsResponse}
)
def get_recent_warehouse_movements(request: HttpRequest):
    return GetRecentWarehouseMovementsResponse(
        data=movement_service.get_recent_movements(limit=8)
    )
