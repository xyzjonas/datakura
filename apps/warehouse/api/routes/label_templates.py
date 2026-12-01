from __future__ import annotations

from django.http import HttpRequest
from ninja import Query, Router

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.label_templates import (
    GetLabelItemsResponse,
    GetLabelPreviewResponse,
    GetLabelRecordsResponse,
    GetLabelTargetsResponse,
    GetLabelTemplateResponse,
    LabelRenderSchema,
    LabelTemplateUpdateSchema,
)
from apps.warehouse.core.services.label_templates import label_template_service
from apps.warehouse.models.label_template import LabelTarget

# layout of the printed labels - superusers only
routes = Router(tags=["label-templates"], auth=superuser_auth)


@routes.get("", response={200: GetLabelTargetsResponse})
def get_label_targets(request: HttpRequest):
    return GetLabelTargetsResponse(data=label_template_service.list_targets())


@routes.get("/{target}", response={200: GetLabelTemplateResponse})
def get_label_template(request: HttpRequest, target: LabelTarget):
    return GetLabelTemplateResponse(data=label_template_service.get_template(target))


@routes.put("/{target}", response={200: GetLabelTemplateResponse})
def update_label_template(
    request: HttpRequest, target: LabelTarget, body: LabelTemplateUpdateSchema
):
    return GetLabelTemplateResponse(
        data=label_template_service.save_template(target, body.layout)
    )


@routes.delete("/{target}", response={200: GetLabelTemplateResponse})
def reset_label_template(request: HttpRequest, target: LabelTarget):
    """Drops the customised layout - the built-in default is used again."""
    return GetLabelTemplateResponse(data=label_template_service.reset_template(target))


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
