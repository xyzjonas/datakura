from dataclasses import asdict
import datetime
from typing import cast

from django.core.files.uploadedfile import UploadedFile as DjangoUploadedFile
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from ninja import File, Form, Router
from apps.warehouse.core.auth import admin_auth
from ninja.files import UploadedFile
from ninja.pagination import paginate

from apps.warehouse.api.pagination import OutgoingOrdersPagination
from apps.warehouse.api.routes.order_attachments import register_attachment_routes
from apps.warehouse.core.schemas.audit import GetAuditTimelineResponse
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.country import OriginCountryBulkSchema
from apps.warehouse.core.schemas.invoice import InvoiceStoreSchema
from apps.warehouse.core.schemas.orders import (
    ExternalCodeDuplicateSchema,
    GetExternalCodeDuplicatesResponse,
    CreateOutboundOrderItemResponse,
    GetOutboundOrderResponse,
    GetQuickOrderResponse,
    OutboundOrderCreateOrUpdateSchema,
    OutboundOrderItemCreateSchema,
    OutboundOrderReturnSchema,
    OutboundOrderSchema,
    OutboundOrderTransitionSchema,
    QuickOrderCreateSchema,
    ReorderItemSchema,
)
from apps.warehouse.core.schemas.shipping import OutboundOrderShippingUpsertSchema
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.order_import_export import (
    order_import_export_service,
)
from apps.warehouse.core.services.external_code_duplicates import (
    external_code_duplicates_service,
)
from apps.warehouse.core.services.order_returns import order_returns_service
from apps.warehouse.core.services.shipping import shipping_service
from apps.warehouse.core.services.outbound_orders import (
    OutboundInvoiceState,
    outbound_orders_service,
)
from apps.warehouse.models.orders import OutboundOrder

routes = Router(tags=["outbound_order"])
register_attachment_routes(routes, "outbound")


@routes.get("", response={200: list[OutboundOrderSchema]})
@paginate(OutgoingOrdersPagination)
def get_outbound_orders(
    request: HttpRequest,
    search_term: str | None = None,
    stock_product_code: str | None = None,
    customer_code: str | None = None,
    include_all: bool = False,
    invoice_state: OutboundInvoiceState | None = None,
    shipped_from: datetime.date | None = None,
    shipped_to: datetime.date | None = None,
    ordering: str | None = None,
):
    """List sales orders (calculations have their own endpoints)."""
    qs = cast(
        QuerySet[OutboundOrder],
        outbound_orders_service.get_outbound_orders(
            search_term=search_term,
            stock_product_code=stock_product_code,
            customer_code=customer_code,
            include_all=include_all,
            invoice_state=invoice_state,
            shipped_from=shipped_from,
            shipped_to=shipped_to,
            ordering=ordering,
        ),
    )
    return qs.all()


@routes.post("", response={200: GetOutboundOrderResponse})
def create_outbound_order(
    request: HttpRequest, params: OutboundOrderCreateOrUpdateSchema
):
    new_order = outbound_orders_service.update_or_create_outgoing(
        params,
        context=RequestContext.from_django_request(request),
    )
    return GetOutboundOrderResponse(data=new_order)


@routes.post("/quick", response={200: GetQuickOrderResponse})
def create_quick_order(request: HttpRequest, params: QuickOrderCreateSchema):
    """Quick sell: OP created + confirmed and its (empty) V opened in one go."""
    return GetQuickOrderResponse(
        data=outbound_orders_service.create_quick_order(
            params.customer_code,
            RequestContext.from_django_request(request),
        )
    )


@routes.post("/{order_code}/quick/close", response={200: GetOutboundOrderResponse})
def close_quick_order(request: HttpRequest, order_code: str):
    """Quick sell: complete the V (OP goes to SENT); an empty one is cancelled."""
    return GetOutboundOrderResponse(
        data=outbound_orders_service.close_quick_order(
            order_code, RequestContext.from_django_request(request)
        )
    )


@routes.get(
    "/external-code-duplicates", response={200: GetExternalCodeDuplicatesResponse}
)
def get_outbound_external_code_duplicates(
    request: HttpRequest,
    external_code: str,
    customer_code: str,
    exclude_code: str | None = None,
):
    """
    Soft warning: other sales orders / calculations of the customer with the same
    external code.
    """
    found = external_code_duplicates_service.find(
        "outbound", external_code, customer_code, exclude_code
    )
    return GetExternalCodeDuplicatesResponse(
        data=[ExternalCodeDuplicateSchema(**asdict(d)) for d in found]
    )


@routes.post("/import", response={200: GetOutboundOrderResponse})
def import_outbound_order(request: HttpRequest, file: File[UploadedFile]):
    return GetOutboundOrderResponse(
        data=order_import_export_service.import_outbound_order(
            file.read(), context=RequestContext.from_django_request(request)
        )
    )


@routes.get("/{order_code}", response={200: GetOutboundOrderResponse})
def get_outbound_order(request: HttpRequest, order_code: str):
    return GetOutboundOrderResponse(
        data=outbound_orders_service.get_outbound_order(order_code)
    )


@routes.get("/{order_code}/audits", response={200: GetAuditTimelineResponse})
def get_outbound_order_audits(request: HttpRequest, order_code: str):
    order = OutboundOrder.objects.get(code=order_code)
    return GetAuditTimelineResponse(data=audit_service.get_timeline_for_object(order))


@routes.put("/{order_code}", response={200: GetOutboundOrderResponse})
def update_outbound_order(
    request: HttpRequest, order_code: str, params: OutboundOrderCreateOrUpdateSchema
):
    updated_order = outbound_orders_service.update_or_create_outgoing(
        params, context=RequestContext.from_django_request(request), code=order_code
    )
    return GetOutboundOrderResponse(data=updated_order)


@routes.put("/{order_code}/shipping", response={200: GetOutboundOrderResponse})
def upsert_outbound_order_shipping(
    request: HttpRequest, order_code: str, body: OutboundOrderShippingUpsertSchema
):
    return GetOutboundOrderResponse(
        data=shipping_service.upsert_order_shipping(
            order_code, body, context=RequestContext.from_django_request(request)
        )
    )


@routes.post(
    "/{order_code}/invoice", response={200: GetOutboundOrderResponse}, auth=admin_auth
)
def store_outbound_order_invoice(
    request: HttpRequest,
    order_code: str,
    body: Form[InvoiceStoreSchema],
    invoice_file: File[UploadedFile] | None = None,
):
    resolved_invoice_file = invoice_file or cast(
        DjangoUploadedFile | None, request.FILES.get("invoice_file")
    )

    updated_order = outbound_orders_service.store_invoice(
        order_code,
        body,
        context=RequestContext.from_django_request(request),
        invoice_file=resolved_invoice_file,
    )
    return GetOutboundOrderResponse(data=updated_order)


@routes.post(
    "/{order_code}/items", response={200: CreateOutboundOrderItemResponse}, auth=None
)
def add_item_to_outbound_order(
    request: HttpRequest, order_code: str, item: OutboundOrderItemCreateSchema
):
    new_item = outbound_orders_service.add_item(
        order_code,
        item,
        context=RequestContext.from_django_request(request),
    )
    return CreateOutboundOrderItemResponse(data=new_item)


@routes.put(
    "/{order_code}/items/{item_index}",
    response={200: CreateOutboundOrderItemResponse},
    auth=None,
)
def update_item_in_outbound_order(
    request: HttpRequest,
    order_code: str,
    item_index: int,
    item: OutboundOrderItemCreateSchema,
):
    updated_item = outbound_orders_service.update_item(
        order_code,
        item_index,
        item,
        context=RequestContext.from_django_request(request),
    )
    return CreateOutboundOrderItemResponse(data=updated_item)


@routes.post("/{order_code}/origin-country", response={200: GetOutboundOrderResponse})
def set_outbound_order_origin_country(
    request: HttpRequest, order_code: str, body: OriginCountryBulkSchema
):
    """Bulk: require the same origin country on all items of the order."""
    return GetOutboundOrderResponse(
        data=outbound_orders_service.set_items_required_origin_country(
            order_code,
            body.country,
            context=RequestContext.from_django_request(request),
        )
    )


@routes.get("/{order_code}/export")
def export_outbound_order(request: HttpRequest, order_code: str):
    response = HttpResponse(
        order_import_export_service.export_outbound_order(order_code),
        content_type="application/json",
    )
    response["Content-Disposition"] = f'attachment; filename="{order_code}.json"'
    return response


@routes.post("/{order_code}/duplicate", response={200: GetOutboundOrderResponse})
def duplicate_outbound_order(request: HttpRequest, order_code: str):
    return GetOutboundOrderResponse(
        data=outbound_orders_service.duplicate_outbound_order(
            order_code,
            context=RequestContext.from_django_request(request),
        )
    )


@routes.post("/{order_code}/transition", response={200: GetOutboundOrderResponse})
def transition_outbound_order(
    request: HttpRequest, order_code: str, body: OutboundOrderTransitionSchema
):
    new_item = outbound_orders_service.transition_order(
        order_code,
        context=RequestContext.from_django_request(request),
        action=body.action,
    )
    return GetOutboundOrderResponse(data=new_item)


@routes.post("/{order_code}/returns", response={200: GetOutboundOrderResponse})
def return_goods_of_outbound_order(
    request: HttpRequest, order_code: str, body: OutboundOrderReturnSchema
):
    """Take goods of a sent order back: returned rows, a receipt and a credit note."""
    return GetOutboundOrderResponse(
        data=order_returns_service.create_return(
            order_code,
            body,
            context=RequestContext.from_django_request(request),
        )
    )


@routes.put(
    "/{order_code}/items/{item_index}/reorder",
    response={200: GetOutboundOrderResponse},
    auth=None,
)
def reorder_item_in_outbound_order(
    request: HttpRequest, order_code: str, item_index: int, payload: ReorderItemSchema
):
    updated_order = outbound_orders_service.reorder_item(
        order_code, item_index, payload.new_index
    )
    return GetOutboundOrderResponse(data=updated_order)


@routes.delete(
    "/{order_code}/items/{item_index}", response={200: GetOutboundOrderResponse}
)
def remove_items_from_outbound_order(
    request: HttpRequest, order_code: str, item_index: int
):
    result = outbound_orders_service.remove_item(
        order_code,
        item_index,
        context=RequestContext.from_django_request(request),
    )
    return GetOutboundOrderResponse(data=result)
