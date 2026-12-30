from dataclasses import asdict
from typing import cast

from django.core.files.uploadedfile import UploadedFile as DjangoUploadedFile
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from ninja import File, Form, Router
from apps.warehouse.core.auth import admin_auth
from ninja.files import UploadedFile
from ninja.pagination import paginate

from apps.warehouse.api.pagination import IncomingOrdersPagination
from apps.warehouse.api.routes.order_attachments import register_attachment_routes
from apps.warehouse.core.schemas.audit import GetAuditTimelineResponse
from apps.warehouse.core.schemas.certification import CertificationAttachSchema
from apps.warehouse.core.schemas.country import OriginCountryBulkSchema
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.invoice import InboundInvoiceStoreSchema
from apps.warehouse.core.schemas.orders import (
    ExternalCodeDuplicateSchema,
    GetExternalCodeDuplicatesResponse,
    InboundOrderSchema,
    InboundOrderItemCreateSchema,
    CreateInboundOrderItemResponse,
    InboundOrderCreateOrUpdateSchema,
    GetInboundOrderResponse,
    InboundOrderTransitionSchema,
    ReorderItemSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.order_import_export import (
    order_import_export_service,
)
from apps.warehouse.core.services.external_code_duplicates import (
    external_code_duplicates_service,
)
from apps.warehouse.core.services.orders import inbound_orders_service
from apps.warehouse.core.query_optimization import inbound_orders_for_schema
from apps.warehouse.core.transformation import inbound_order_orm_to_schema
from apps.warehouse.models.orders import InboundOrder

routes = Router(tags=["inbound_order"])
register_attachment_routes(routes, "inbound")


@routes.get("", response={200: list[InboundOrderSchema]})
@paginate(IncomingOrdersPagination)
def get_inbound_orders(
    request: HttpRequest,
    search_term: str | None = None,
    stock_product_code: str | None = None,
    include_all: bool = False,
    supplier_code: str | None = None,
    ordering: str | None = None,
):
    """
    List incoming orders, optionally filtered by code or supplier name.
    """
    qs = cast(
        QuerySet[InboundOrder],
        inbound_orders_service.get_inbound_orders(
            search_term=search_term,
            stock_product_code=stock_product_code,
            include_all=include_all,
            supplier_code=supplier_code,
            ordering=ordering,
        ),
    )
    return qs.all()


@routes.post("", response={200: GetInboundOrderResponse})
def create_inbound_order(
    request: HttpRequest, params: InboundOrderCreateOrUpdateSchema
):
    """
    Create an order
    """
    new_order = inbound_orders_service.update_or_create_incoming(
        params,
        context=RequestContext.from_django_request(request),
    )
    return GetInboundOrderResponse(data=new_order)


@routes.get(
    "/external-code-duplicates", response={200: GetExternalCodeDuplicatesResponse}
)
def get_inbound_external_code_duplicates(
    request: HttpRequest,
    external_code: str,
    supplier_code: str,
    exclude_code: str | None = None,
):
    """
    Soft warning: other purchase orders of the supplier with the same external code.
    """
    found = external_code_duplicates_service.find(
        "inbound", external_code, supplier_code, exclude_code
    )
    return GetExternalCodeDuplicatesResponse(
        data=[ExternalCodeDuplicateSchema(**asdict(d)) for d in found]
    )


@routes.post("/import", response={200: GetInboundOrderResponse})
def import_inbound_order(request: HttpRequest, file: File[UploadedFile]):
    return GetInboundOrderResponse(
        data=order_import_export_service.import_inbound_order(
            file.read(), context=RequestContext.from_django_request(request)
        )
    )


@routes.get("/{order_code}", response={200: GetInboundOrderResponse})
def get_inbound_order(request: HttpRequest, order_code: str):
    """
    Retrieve a single incoming order by code.
    """
    return GetInboundOrderResponse(
        data=inbound_order_orm_to_schema(
            inbound_orders_for_schema().get(code=order_code)
        )
    )


@routes.get("/{order_code}/audits", response={200: GetAuditTimelineResponse})
def get_inbound_order_audits(request: HttpRequest, order_code: str):
    order = InboundOrder.objects.get(code=order_code)
    return GetAuditTimelineResponse(data=audit_service.get_timeline_for_object(order))


@routes.put("/{order_code}", response={200: GetInboundOrderResponse})
def update_inbound_order(
    request: HttpRequest, order_code: str, params: InboundOrderCreateOrUpdateSchema
):
    """
    Update an order
    """
    updated_order = inbound_orders_service.update_or_create_incoming(
        params, context=RequestContext.from_django_request(request), code=order_code
    )
    return GetInboundOrderResponse(data=updated_order)


@routes.post(
    "/{order_code}/invoice", response={200: GetInboundOrderResponse}, auth=admin_auth
)
def store_inbound_order_invoice(
    request: HttpRequest,
    order_code: str,
    body: Form[InboundInvoiceStoreSchema],
    invoice_file: File[UploadedFile] | None = None,
):
    resolved_invoice_file = invoice_file or cast(
        DjangoUploadedFile | None, request.FILES.get("invoice_file")
    )

    updated_order = inbound_orders_service.store_invoice(
        order_code,
        body,
        context=RequestContext.from_django_request(request),
        invoice_file=resolved_invoice_file,
    )
    return GetInboundOrderResponse(data=updated_order)


@routes.get("/{order_code}/pdf")
def get_inbound_order_pdf(request: HttpRequest, order_code: str):
    response = HttpResponse(
        inbound_orders_service.get_pdf(order_code), content_type="application/pdf"
    )
    response["Content-Disposition"] = 'attachment; filename="document.pdf"'
    return response


@routes.get("/{order_code}/html")
def get_inbound_order_html(request: HttpRequest, order_code: str):
    response = HttpResponse(
        inbound_orders_service.get_html(order_code), content_type="text/html"
    )
    # response['Content-Disposition'] = 'attachment; filename="document.pdf"'
    return response


@routes.post(
    "/{order_code}/items", response={200: CreateInboundOrderItemResponse}, auth=None
)
def add_item_to_inbound_order(
    request: HttpRequest, order_code: str, item: InboundOrderItemCreateSchema
):
    """
    Retrieve a single incoming order by code.
    """
    new_item = inbound_orders_service.add_item(order_code, item)
    return CreateInboundOrderItemResponse(data=new_item)


@routes.put(
    "/{order_code}/items/{item_index}",
    response={200: CreateInboundOrderItemResponse},
    auth=None,
)
def update_item_in_inbound_order(
    request: HttpRequest,
    order_code: str,
    item_index: int,
    item: InboundOrderItemCreateSchema,
):
    updated_item = inbound_orders_service.update_item(order_code, item_index, item)
    return CreateInboundOrderItemResponse(data=updated_item)


@routes.post("/{order_code}/origin-country", response={200: GetInboundOrderResponse})
def set_inbound_order_origin_country(
    request: HttpRequest, order_code: str, body: OriginCountryBulkSchema
):
    """Bulk: set (or clear) the origin country on all items of the order."""
    return GetInboundOrderResponse(
        data=inbound_orders_service.set_items_origin_country(
            order_code, body.country, RequestContext.from_django_request(request)
        )
    )


@routes.post(
    "/{order_code}/items/{item_index}/certification",
    response={200: CreateInboundOrderItemResponse},
)
def set_inbound_order_item_certification(
    request: HttpRequest,
    order_code: str,
    item_index: int,
    body: Form[CertificationAttachSchema],
    attachment: File[UploadedFile] | None = None,
):
    """Create (or pick an existing) certification for a certified order row."""
    resolved_file = attachment or cast(
        DjangoUploadedFile | None, request.FILES.get("attachment")
    )
    return CreateInboundOrderItemResponse(
        data=inbound_orders_service.set_item_certification(
            order_code, item_index, body, resolved_file
        )
    )


@routes.delete(
    "/{order_code}/items/{item_index}/certification",
    response={200: CreateInboundOrderItemResponse},
)
def remove_inbound_order_item_certification(
    request: HttpRequest, order_code: str, item_index: int
):
    return CreateInboundOrderItemResponse(
        data=inbound_orders_service.remove_item_certification(order_code, item_index)
    )


@routes.get("/{order_code}/export")
def export_inbound_order(request: HttpRequest, order_code: str):
    response = HttpResponse(
        order_import_export_service.export_inbound_order(order_code),
        content_type="application/json",
    )
    response["Content-Disposition"] = f'attachment; filename="{order_code}.json"'
    return response


@routes.post("/{order_code}/duplicate", response={200: GetInboundOrderResponse})
def duplicate_inbound_order(request: HttpRequest, order_code: str):
    return GetInboundOrderResponse(
        data=inbound_orders_service.duplicate_inbound_order(
            order_code,
            context=RequestContext.from_django_request(request),
        )
    )


@routes.post("/{order_code}/transition", response={200: GetInboundOrderResponse})
def transition_inbound_order(
    request: HttpRequest, order_code: str, body: InboundOrderTransitionSchema
):
    """
    Transition an inbound order.
    """
    new_item = inbound_orders_service.transition_order(
        order_code,
        context=RequestContext.from_django_request(request),
        action=body.action,
    )
    return GetInboundOrderResponse(data=new_item)


@routes.put(
    "/{order_code}/items/{item_index}/reorder",
    response={200: GetInboundOrderResponse},
    auth=None,
)
def reorder_item_in_inbound_order(
    request: HttpRequest, order_code: str, item_index: int, payload: ReorderItemSchema
):
    updated_order = inbound_orders_service.reorder_item(
        order_code, item_index, payload.new_index
    )
    return GetInboundOrderResponse(data=updated_order)


@routes.delete(
    "/{order_code}/items/{item_index}", response={200: GetInboundOrderResponse}
)
def remove_items_from_inbound_order(
    request: HttpRequest, order_code: str, item_index: int
):
    result = inbound_orders_service.remove_item(order_code, item_index)
    return GetInboundOrderResponse(data=result)
