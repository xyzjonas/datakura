from decimal import Decimal

from django.http import HttpRequest
from ninja import Router
from ninja.pagination import paginate

from apps.warehouse.api.pagination import ManufacturingOrdersPagination
from apps.warehouse.api.routes.order_attachments import register_attachment_routes
from apps.warehouse.core.schemas.audit import GetAuditTimelineResponse
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.manufacturing import (
    CreateManufacturingOrderItemResponse,
    GetManufacturingInspectionResponse,
    GetManufacturingOrderResponse,
    ManufacturingInspectionSchema,
    ManufacturingOrderCreateOrUpdateSchema,
    ManufacturingItemPriceSchema,
    ManufacturingOrderItemCreateSchema,
    ManufacturingOrderOutboundOrderLinkSchema,
    ManufacturingOrderSchema,
    ManufacturingOrderTransitionSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.manufacturing import manufacturing_orders_service
from apps.warehouse.core.transformation import manufacturing_order_orm_to_schema
from apps.warehouse.models.manufacturing import ManufacturingOrder

routes = Router(tags=["manufacturing_order"])
register_attachment_routes(routes, "manufacturing")


@routes.get("", response={200: list[ManufacturingOrderSchema]})
@paginate(ManufacturingOrdersPagination)
def get_manufacturing_orders(
    request: HttpRequest,
    search_term: str | None = None,
    state: str | None = None,
    outbound_order_code: str | None = None,
    include_all: bool = False,
):
    return manufacturing_orders_service.get_manufacturing_orders(
        search_term=search_term,
        state=state,
        outbound_order_code=outbound_order_code,
        include_all=include_all,
    )


@routes.post("", response={200: GetManufacturingOrderResponse})
def create_manufacturing_order(
    request: HttpRequest,
    params: ManufacturingOrderCreateOrUpdateSchema,
):
    order = manufacturing_orders_service.create_or_update(
        params,
        context=RequestContext.from_django_request(request),
    )
    return GetManufacturingOrderResponse(data=order)


@routes.get("/{order_code}", response={200: GetManufacturingOrderResponse})
def get_manufacturing_order(request: HttpRequest, order_code: str):
    return GetManufacturingOrderResponse(
        data=manufacturing_order_orm_to_schema(
            ManufacturingOrder.objects.get(code=order_code)
        )
    )


@routes.put("/{order_code}", response={200: GetManufacturingOrderResponse})
def update_manufacturing_order(
    request: HttpRequest,
    order_code: str,
    params: ManufacturingOrderCreateOrUpdateSchema,
):
    order = manufacturing_orders_service.create_or_update(
        params,
        context=RequestContext.from_django_request(request),
        code=order_code,
    )
    return GetManufacturingOrderResponse(data=order)


@routes.put(
    "/{order_code}/outbound-order", response={200: GetManufacturingOrderResponse}
)
def set_manufacturing_order_outbound_order(
    request: HttpRequest,
    order_code: str,
    params: ManufacturingOrderOutboundOrderLinkSchema,
):
    order = manufacturing_orders_service.set_outbound_order(
        order_code,
        params.outbound_order_code,
        context=RequestContext.from_django_request(request),
    )
    return GetManufacturingOrderResponse(data=order)


@routes.post("/{order_code}/transition", response={200: GetManufacturingOrderResponse})
def transition_manufacturing_order(
    request: HttpRequest,
    order_code: str,
    body: ManufacturingOrderTransitionSchema,
):
    order = manufacturing_orders_service.transition_order(
        order_code,
        context=RequestContext.from_django_request(request),
        action=body.action,
        print_receipt=body.print,
    )
    return GetManufacturingOrderResponse(data=order)


@routes.post(
    "/{order_code}/items", response={200: CreateManufacturingOrderItemResponse}
)
def add_item_to_manufacturing_order(
    request: HttpRequest,
    order_code: str,
    item: ManufacturingOrderItemCreateSchema,
):
    new_item = manufacturing_orders_service.add_item(
        order_code,
        item,
        context=RequestContext.from_django_request(request),
    )
    return CreateManufacturingOrderItemResponse(data=new_item)


@routes.put(
    "/{order_code}/items/{item_id}",
    response={200: CreateManufacturingOrderItemResponse},
)
def update_item_in_manufacturing_order(
    request: HttpRequest,
    order_code: str,
    item_id: int,
    item: ManufacturingOrderItemCreateSchema,
):
    updated_item = manufacturing_orders_service.update_item(
        order_code,
        item_id,
        item,
        context=RequestContext.from_django_request(request),
    )
    return CreateManufacturingOrderItemResponse(data=updated_item)


@routes.put(
    "/{order_code}/items/{item_id}/price",
    response={200: CreateManufacturingOrderItemResponse},
)
def set_manufacturing_item_price(
    request: HttpRequest,
    order_code: str,
    item_id: int,
    payload: ManufacturingItemPriceSchema,
):
    item = manufacturing_orders_service.set_item_price(
        order_code,
        item_id,
        Decimal(str(payload.added_price)),
        context=RequestContext.from_django_request(request),
    )
    return CreateManufacturingOrderItemResponse(data=item)


@routes.delete("/{order_code}/items/{item_id}", response={200: EmptyResponse})
def remove_item_from_manufacturing_order(
    request: HttpRequest,
    order_code: str,
    item_id: int,
):
    result = manufacturing_orders_service.remove_item(
        order_code,
        item_id,
        context=RequestContext.from_django_request(request),
    )
    return EmptyResponse(success=result)


@routes.get(
    "/{order_code}/items/{item_id}/inspection",
    response={200: GetManufacturingInspectionResponse},
)
def get_item_inspection(request: HttpRequest, order_code: str, item_id: int):
    return GetManufacturingInspectionResponse(
        data=manufacturing_orders_service.get_inspection(order_code, item_id)
    )


@routes.put(
    "/{order_code}/items/{item_id}/inspection",
    response={200: GetManufacturingInspectionResponse},
)
def save_item_inspection(
    request: HttpRequest,
    order_code: str,
    item_id: int,
    table: ManufacturingInspectionSchema,
):
    return GetManufacturingInspectionResponse(
        data=manufacturing_orders_service.save_inspection(
            order_code,
            item_id,
            table,
            context=RequestContext.from_django_request(request),
        )
    )


@routes.delete(
    "/{order_code}/items/{item_id}/inspection", response={200: EmptyResponse}
)
def delete_item_inspection(request: HttpRequest, order_code: str, item_id: int):
    result = manufacturing_orders_service.delete_inspection(
        order_code,
        item_id,
        context=RequestContext.from_django_request(request),
    )
    return EmptyResponse(success=result)


@routes.get("/{order_code}/audits", response={200: GetAuditTimelineResponse})
def get_manufacturing_order_audits(request: HttpRequest, order_code: str):
    order = ManufacturingOrder.objects.get(code=order_code)
    return GetAuditTimelineResponse(data=audit_service.get_timeline_for_object(order))
