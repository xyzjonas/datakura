from __future__ import annotations

from typing import cast

from django.contrib.auth.models import User
from django.http import HttpRequest
from ninja import Query, Router

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.label_templates import (
    GetLabelGatesResponse,
    GetLabelItemsResponse,
    GetLabelPreviewResponse,
    GetLabelRecordsResponse,
    GetLabelTargetsResponse,
    GetLabelTemplateResponse,
    GetLabelTemplatesResponse,
    LabelRenderSchema,
    LabelTemplateCreateSchema,
    LabelTemplateUpdateSchema,
)
from apps.warehouse.core.schemas.printer import PrintBarcodeResponse
from apps.warehouse.core.services.label_templates import label_template_service
from apps.warehouse.models.label_template import LabelTarget

# layout of the printed labels - superusers only
routes = Router(tags=["label-templates"], auth=superuser_auth)


@routes.get("", response={200: GetLabelTemplatesResponse})
def get_label_templates(request: HttpRequest):
    return GetLabelTemplatesResponse(data=label_template_service.list_templates())


@routes.post("", response={200: GetLabelTemplateResponse})
def create_label_template(request: HttpRequest, body: LabelTemplateCreateSchema):
    return GetLabelTemplateResponse(
        data=label_template_service.create_template(
            body.name, body.target, body.gate, body.printer_code, body.layout
        )
    )


@routes.get("/targets", response={200: GetLabelTargetsResponse})
def get_label_targets(request: HttpRequest):
    return GetLabelTargetsResponse(data=label_template_service.list_targets())


@routes.get("/gates", response={200: GetLabelGatesResponse})
def get_label_gates(request: HttpRequest):
    return GetLabelGatesResponse(data=label_template_service.list_gates())


@routes.get("/{int:label_id}", response={200: GetLabelTemplateResponse})
def get_label_template(request: HttpRequest, label_id: int):
    return GetLabelTemplateResponse(data=label_template_service.get_template(label_id))


@routes.put("/{int:label_id}", response={200: GetLabelTemplateResponse})
def update_label_template(
    request: HttpRequest, label_id: int, body: LabelTemplateUpdateSchema
):
    return GetLabelTemplateResponse(
        data=label_template_service.update_template(
            label_id, body.name, body.gate, body.printer_code, body.layout
        )
    )


@routes.delete("/{int:label_id}", response={200: EmptyResponse})
def delete_label_template(request: HttpRequest, label_id: int):
    """The gate of the label prints the built-in default layout again."""
    label_template_service.delete_template(label_id)
    return EmptyResponse(success=True)


@routes.get("/{target}/records", response={200: GetLabelRecordsResponse})
def get_label_records(
    request: HttpRequest, target: LabelTarget, q: Query[str | None] = None
):
    return GetLabelRecordsResponse(data=label_template_service.list_records(target, q))


@routes.get(
    "/{target}/records/{record_code}/items", response={200: GetLabelItemsResponse}
)
def get_label_items(request: HttpRequest, target: LabelTarget, record_code: str):
    return GetLabelItemsResponse(
        data=label_template_service.list_items(target, record_code)
    )


@routes.post("/{target}/preview", response={200: GetLabelPreviewResponse})
def preview_label(request: HttpRequest, target: LabelTarget, body: LabelRenderSchema):
    """SVG + ZPL of a (draft) layout over an item of a real record."""
    return GetLabelPreviewResponse(
        data=label_template_service.render_preview(
            target, body.record_code, body.item_index, body.layout
        )
    )


@routes.post("/{target}/test-print", response={200: PrintBarcodeResponse})
def test_print_label(
    request: HttpRequest,
    target: LabelTarget,
    body: LabelRenderSchema,
    printer_code: str | None = None,
):
    """Prints the (draft) layout over an item of a real record on a label printer."""
    return PrintBarcodeResponse(
        data=label_template_service.test_print(
            cast(User, request.user),
            target,
            body.record_code,
            body.item_index,
            body.layout,
            printer_code,
        )
    )
