from django.http import HttpRequest
from ninja import File, Router, UploadedFile

from apps.warehouse.core.schemas.attachments import (
    GetOrderAttachmentResponse,
    GetOrderAttachmentsResponse,
)
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.order_attachments import (
    OrderKind,
    order_attachments_service,
)


def register_attachment_routes(router: Router, kind: OrderKind) -> None:
    """Add GET/POST `/{order_code}/attachments` + DELETE `.../{attachment_id}`."""

    @router.get(
        "/{order_code}/attachments",
        response={200: GetOrderAttachmentsResponse},
        operation_id=f"list_{kind}_order_attachments",
    )
    def list_attachments(request: HttpRequest, order_code: str):
        return GetOrderAttachmentsResponse(
            data=order_attachments_service.list_attachments(kind, order_code)
        )

    @router.post(
        "/{order_code}/attachments",
        response={200: GetOrderAttachmentResponse},
        operation_id=f"add_{kind}_order_attachment",
    )
    def add_attachment(
        request: HttpRequest,
        order_code: str,
        file: File[UploadedFile],
    ):
        return GetOrderAttachmentResponse(
            data=order_attachments_service.add_attachment(
                kind,
                order_code,
                file,
                context=RequestContext.from_django_request(request),
            )
        )

    @router.delete(
        "/{order_code}/attachments/{attachment_id}",
        response={200: EmptyResponse},
        operation_id=f"delete_{kind}_order_attachment",
    )
    def delete_attachment(request: HttpRequest, order_code: str, attachment_id: int):
        order_attachments_service.delete_attachment(
            kind,
            order_code,
            attachment_id,
            context=RequestContext.from_django_request(request),
        )
        return EmptyResponse()
