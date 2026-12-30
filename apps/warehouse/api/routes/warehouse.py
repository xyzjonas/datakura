from decimal import Decimal

from django.http import HttpRequest
from ninja import Router
from ninja.pagination import paginate

from apps.warehouse.api.pagination import (
    IncomingWarehouseOrdersPagination,
    OutgoingWarehouseOrdersPagination,
    WarehouseLocationsPagination,
)
from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.audit import GetAuditTimelineResponse
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.code_finder import CodeFinderResponseWrapper
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.warehouse import (
    AddAndPickQuickSellItemRequest,
    AssignOutboundWarehouseOrderItemRequest,
    GetWarehouseLocationResponse,
    GetWarehouseItemResponse,
    GetWarehouseOrderResponse,
    GetOutboundWarehouseOrderItemCandidatesResponse,
    GetOutboundWarehouseOrderResponse,
    UndoPickPreviewResponse,
    UndoPickResponse,
    WarehouseOrderCreateSchema,
    InboundWarehouseOrderSchema,
    OutboundWarehouseOrderSchema,
    UpdateWarehouseOrderDraftItemsRequest,
    InboundWarehouseOrderUpdateSchema,
    SetupTrackingWarehouseItemRequest,
    GetReturnedItemMatchResponse,
    RemoveItemToCreditNoteRequest,
    ReturnedItemClaimRequest,
    ReturnedItemMatchRequest,
    InboundWarehouseOrderSetStateSchema,
    WarehouseLocationStockSchema,
    PutawayItemRequest,
    GetWarehousesWithCountsResponse,
    WarehouseWithCountsSchema,
    OffloadItemsToChildOrderRequest,
    BarcodeLookupRequest,
    BarcodeLookupResponseWrapper,
    MoveItemRequest,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.code_finder import code_finder_service
from apps.warehouse.core.services.order_returns import order_returns_service
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.core.services.warehouse_locations import (
    warehouse_location_service,
)
from apps.warehouse.core.transformation import (
    location_orm_to_detail_schema,
    location_orm_to_schema_with_count,
)
from apps.warehouse.models.warehouse import (
    Warehouse,
    WarehouseLocation,
    InboundWarehouseOrder,
    OutboundWarehouseOrder,
)

routes = Router(tags=["warehouse"])


@routes.get("warehouses", response={200: GetWarehousesWithCountsResponse})
def get_warehouses(request: HttpRequest):
    warehouses = Warehouse.objects.prefetch_related("locations").all()
    return GetWarehousesWithCountsResponse(
        data=[
            WarehouseWithCountsSchema(
                id=warehouse.pk,
                name=warehouse.name,
                description=warehouse.description,
                priority=warehouse.priority,
                created=warehouse.created,
                changed=warehouse.changed,
                locations=[
                    location_orm_to_schema_with_count(location)
                    for location in warehouse.locations.all()
                ],
            )
            for warehouse in warehouses
        ]
    )


@routes.get(
    "locations",
    response={200: list[WarehouseLocationStockSchema]},
)
@paginate(WarehouseLocationsPagination)
def get_warehouse_locations(
    request: HttpRequest,
    search_term: str | None = None,
    stock_product_code: str | None = None,
):
    return warehouse_service.search_locations(
        search_term=search_term, stock_product_code=stock_product_code
    )


@routes.get(
    "locations/{warehouse_location_code}",
    response={200: GetWarehouseLocationResponse},
)
def get_warehouse_location(request: HttpRequest, warehouse_location_code: str):
    # user = authenticate(
    #     request, username=credentials.username, password=credentials.password
    # )
    location = warehouse_location_service.resolve(
        warehouse_location_code,
        WarehouseLocation.objects.prefetch_related(
            "items",
            "items__stock_product",
            "items__stock_product__unit_of_measure",
            "items__package_type",
            "items__package_type__unit_of_measure",
        ),
    )
    return GetWarehouseLocationResponse(data=location_orm_to_detail_schema(location))


@routes.get(
    "items/{item_id}",
    response={200: GetWarehouseItemResponse},
)
def get_warehouse_item(request: HttpRequest, item_id: int):
    item = warehouse_service.get_warehouse_item_detail(item_id)
    return GetWarehouseItemResponse(data=item)


@routes.post(
    "barcode-lookup",
    response={200: BarcodeLookupResponseWrapper},
)
def barcode_lookup(request: HttpRequest, body: BarcodeLookupRequest):
    result = warehouse_service.barcode_lookup(
        barcode=body.barcode,
        product_code=body.product_code,
    )
    return BarcodeLookupResponseWrapper(data=result)


@routes.get("find-code", response={200: CodeFinderResponseWrapper})
def find_code(request: HttpRequest, code: str):
    return CodeFinderResponseWrapper(data=code_finder_service.find(code))


@routes.post(
    "orders-incoming",
    response={200: GetWarehouseOrderResponse},
)
def create_inbound_warehouse_order(
    request: HttpRequest, body: WarehouseOrderCreateSchema
):
    # user = authenticate(
    #     request, username=credentials.username, password=credentials.password
    # )
    warehouse_order = warehouse_service.create_inbound_order(
        body, context=RequestContext.from_django_request(request)
    )
    return GetWarehouseOrderResponse(data=warehouse_order)


@routes.get(
    "orders-incoming",
    response={200: list[InboundWarehouseOrderSchema]},
)
@paginate(IncomingWarehouseOrdersPagination)
def get_inbound_warehouse_orders(
    request: HttpRequest,
    search_term: str | None = None,
    include_all: bool = False,
    hide_manufacturing: bool = False,
    hide_finished: bool = False,
    ordering: str | None = None,
):
    return warehouse_service.list_inbound_warehouse_orders(
        search_term=search_term,
        include_all=include_all,
        hide_manufacturing=hide_manufacturing,
        hide_finished=hide_finished,
        ordering=ordering,
    )


@routes.get(
    "orders-outgoing",
    response={200: list[OutboundWarehouseOrderSchema]},
)
@paginate(OutgoingWarehouseOrdersPagination)
def get_outbound_warehouse_orders(
    request: HttpRequest,
    search_term: str | None = None,
    include_all: bool = False,
    hide_manufacturing: bool = False,
    hide_finished: bool = False,
    ordering: str | None = None,
    show_completed: bool = False,
):
    return warehouse_service.list_outbound_warehouse_orders(
        search_term=search_term,
        include_all=include_all,
        hide_manufacturing=hide_manufacturing,
        hide_finished=hide_finished,
        ordering=ordering,
        show_completed=show_completed,
    )


@routes.get(
    "orders-incoming/{code}",
    response={200: GetWarehouseOrderResponse},
)
def get_inbound_warehouse_order(request: HttpRequest, code: str):
    # user = authenticate(
    #     request, username=credentials.username, password=credentials.password
    # )
    order = warehouse_service.get_inbound_warehouse_order(code)
    return GetWarehouseOrderResponse(data=order)


@routes.get(
    "orders-outgoing/{code}",
    response={200: GetOutboundWarehouseOrderResponse},
)
def get_outbound_warehouse_order(request: HttpRequest, code: str):
    order = warehouse_service.get_outbound_warehouse_order(code)
    return GetOutboundWarehouseOrderResponse(data=order)


@routes.get(
    "orders-outgoing/{code}/audits",
    response={200: GetAuditTimelineResponse},
)
def get_outbound_warehouse_order_audits(request: HttpRequest, code: str):
    order = OutboundWarehouseOrder.objects.get(code=code)
    return GetAuditTimelineResponse(data=audit_service.get_timeline_for_object(order))


@routes.get(
    "orders-outgoing/{code}/order-items/{item_id}/candidates",
    response={200: GetOutboundWarehouseOrderItemCandidatesResponse},
)
def get_outbound_warehouse_order_item_candidates(
    request: HttpRequest,
    code: str,
    item_id: int,
):
    return GetOutboundWarehouseOrderItemCandidatesResponse(
        data=warehouse_service.get_outbound_item_candidates(code, item_id)
    )


@routes.post(
    "orders-outgoing/{code}/order-items/{item_id}/assign",
    response={200: GetOutboundWarehouseOrderResponse},
)
def assign_outbound_warehouse_order_item(
    request: HttpRequest,
    code: str,
    item_id: int,
    body: AssignOutboundWarehouseOrderItemRequest,
):
    order = warehouse_service.assign_outbound_item(
        warehouse_order_code=code,
        order_item_id=item_id,
        warehouse_item_id=body.warehouse_item_id,
        context=RequestContext.from_django_request(request),
        amount=body.amount,
    )
    return GetOutboundWarehouseOrderResponse(data=order)


@routes.get(
    "orders-outgoing/{code}/order-items/{item_id}/unassign",
    response={200: UndoPickPreviewResponse},
)
def preview_unassign_outbound_warehouse_order_item(
    request: HttpRequest, code: str, item_id: int
):
    return UndoPickPreviewResponse(
        data=warehouse_service.preview_unassign_outbound_item(code, item_id)
    )


@routes.post(
    "orders-outgoing/{code}/order-items/{item_id}/unassign",
    response={200: UndoPickResponse},
)
def unassign_outbound_warehouse_order_item(
    request: HttpRequest, code: str, item_id: int
):
    return UndoPickResponse(
        data=warehouse_service.unassign_outbound_item(
            code, item_id, RequestContext.from_django_request(request)
        )
    )


@routes.post(
    "orders-outgoing/{code}/quick/add-and-pick",
    response={200: GetOutboundWarehouseOrderResponse},
)
def add_and_pick_quick_sell_item(
    request: HttpRequest,
    code: str,
    body: AddAndPickQuickSellItemRequest,
):
    """Quick sell: add the scanned warehouse item to the OP and pick it at once."""
    order = warehouse_service.add_and_pick_item(
        warehouse_order_code=code,
        warehouse_item_id=body.warehouse_item_id,
        amount=Decimal(str(body.amount)),
        context=RequestContext.from_django_request(request),
    )
    return GetOutboundWarehouseOrderResponse(data=order)


@routes.post(
    "orders-outgoing/{code}/reoptimize",
    response={200: GetOutboundWarehouseOrderResponse},
)
def reoptimize_outbound_warehouse_order(request: HttpRequest, code: str):
    order = warehouse_service.reoptimize_outbound_picking(
        code, RequestContext.from_django_request(request)
    )
    return GetOutboundWarehouseOrderResponse(data=order)


@routes.post(
    "orders-outgoing/{code}/order-items/{item_id}/revoke-reservation",
    response={200: GetOutboundWarehouseOrderResponse},
    auth=superuser_auth,
)
def revoke_outbound_reservation(request: HttpRequest, code: str, item_id: int):
    order = warehouse_service.revoke_outbound_reservation(
        code, item_id, RequestContext.from_django_request(request)
    )
    return GetOutboundWarehouseOrderResponse(data=order)


@routes.get(
    "orders-incoming/{code}/audits",
    response={200: GetAuditTimelineResponse},
)
def get_inbound_warehouse_order_audits(request: HttpRequest, code: str):
    order = InboundWarehouseOrder.objects.get(code=code)
    return GetAuditTimelineResponse(data=audit_service.get_timeline_for_object(order))


@routes.put(
    "orders-incoming/{code}",
    response={200: GetWarehouseOrderResponse},
)
def update_inbound_warehouse_order(
    request: HttpRequest, code: str, body: InboundWarehouseOrderUpdateSchema
):
    warehouse_service.update_inbound_order(
        code, body, context=RequestContext.from_django_request(request)
    )
    return GetWarehouseOrderResponse(
        data=warehouse_service.get_inbound_warehouse_order(code)
    )


@routes.post(
    "orders-incoming/{code}/order-items",
    response={200: GetWarehouseOrderResponse},
)
def update_inbound_warehouse_order_items(
    request: HttpRequest, code: str, body: UpdateWarehouseOrderDraftItemsRequest
):
    order = warehouse_service.add_or_remove_inbound_order_items(
        code,
        body.to_be_removed,
        body.to_be_added,
        context=RequestContext.from_django_request(request),
    )
    return GetWarehouseOrderResponse(data=order)


@routes.post(
    "orders-incoming/{code}/order-items/{item_id}/track",
    response={200: GetWarehouseOrderResponse},
)
def track_inbound_warehouse_order_item(
    request: HttpRequest,
    code: str,
    item_id: int,
    body: SetupTrackingWarehouseItemRequest,
):
    order = warehouse_service.setup_tracking_for_inbound_order_item(
        code,
        item_id,
        body.to_be_added,
        context=RequestContext.from_django_request(request),
    )
    return GetWarehouseOrderResponse(data=order)


@routes.post(
    "orders-incoming/{code}/returned-items/match",
    response={200: GetReturnedItemMatchResponse},
)
def match_returned_item(
    request: HttpRequest, code: str, body: ReturnedItemMatchRequest
):
    """Recognise an item we shipped earlier by its barcode (receipts of returns)."""
    return GetReturnedItemMatchResponse(
        data=order_returns_service.match_returned_item(code, body.barcode)
    )


@routes.post(
    "orders-incoming/{code}/returned-items",
    response={200: GetWarehouseOrderResponse},
)
def claim_returned_item(
    request: HttpRequest, code: str, body: ReturnedItemClaimRequest
):
    """Receive the very item we shipped earlier back, instead of a new one."""
    order = order_returns_service.claim_returned_item(
        code,
        body.order_item_id,
        body.warehouse_item_id,
        context=RequestContext.from_django_request(request),
    )
    return GetWarehouseOrderResponse(data=order)


@routes.delete(
    "orders-incoming/{code}/order-items/{item_id}",
    response={200: GetWarehouseOrderResponse},
)
def dissolve_inbound_warehouse_order_item(
    request: HttpRequest, code: str, item_id: int
):
    order = warehouse_service.dissolve_inbound_order_item(code, item_id)
    return GetWarehouseOrderResponse(data=order)


@routes.post(
    "orders-incoming/{code}/credit",
    response={200: GetWarehouseOrderResponse},
)
def remove_from_order_to_credit_note(
    request: HttpRequest, code: str, body: RemoveItemToCreditNoteRequest
):
    order = warehouse_service.remove_from_order_to_credit_note(
        code,
        body.item_id,
        body.amount,
        context=RequestContext.from_django_request(request),
    )
    return GetWarehouseOrderResponse(data=order)


@routes.post(
    "orders-incoming/{code}/transition",
    response={200: GetWarehouseOrderResponse},
)
def transition_inbound_warehouse_order(
    request: HttpRequest, code: str, body: InboundWarehouseOrderSetStateSchema
):
    warehouse_service.transition_inbound_order(
        code,
        context=RequestContext.from_django_request(request),
        location_code=body.location_code,
    )

    return GetWarehouseOrderResponse(
        data=warehouse_service.get_inbound_warehouse_order(code)
    )


@routes.post(
    "orders-incoming/{code}/items/{item_id}/putaway",
    response={200: GetWarehouseOrderResponse},
)
def putaway_inbound_warehouse_order_item(
    request: HttpRequest,
    code: str,
    item_id: int,
    body: PutawayItemRequest,
):
    warehouse_service.putaway_item(
        item_id=item_id,
        warehouse_order_code=code,
        new_location_code=body.new_location_code,
        context=RequestContext.from_django_request(request),
        amount=body.amount,
    )
    order = warehouse_service.get_inbound_warehouse_order(code)
    return GetWarehouseOrderResponse(data=order)


@routes.post(
    "orders-incoming/{code}/offload",
    response={200: GetWarehouseOrderResponse},
)
def offload_items_to_child_order(
    request: HttpRequest,
    code: str,
    body: OffloadItemsToChildOrderRequest,
):
    from decimal import Decimal

    items = [(item.item_id, Decimal(str(item.amount))) for item in body.items]
    order = warehouse_service.offload_items_to_child_order(
        parent_code=code,
        items=items,
        context=RequestContext.from_django_request(request),
    )
    return GetWarehouseOrderResponse(data=order)


@routes.post(
    "orders-outgoing/{code}/offload",
    response={200: GetOutboundWarehouseOrderResponse},
)
def offload_outbound_items_to_child_order(
    request: HttpRequest,
    code: str,
    body: OffloadItemsToChildOrderRequest,
):
    from decimal import Decimal

    items = [(item.item_id, Decimal(str(item.amount))) for item in body.items]
    order = warehouse_service.offload_outbound_items_to_child_order(
        parent_code=code,
        items=items,
        context=RequestContext.from_django_request(request),
    )
    return GetOutboundWarehouseOrderResponse(data=order)


@routes.post(
    "movement",
    response={200: EmptyResponse},
)
def create_movement(request: HttpRequest, body: MoveItemRequest):
    warehouse_service.move_item_standalone(
        request=body,
        context=RequestContext.from_django_request(request),
    )
    return EmptyResponse()
