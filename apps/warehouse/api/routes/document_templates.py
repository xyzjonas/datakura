from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from ninja import File, Query, Router
from ninja.files import UploadedFile

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.document_templates import (
    ApplyPageSettingsResponse,
    DocumentPageSettingsSchema,
    DocumentRenderSchema,
    DocumentTemplateUpdateSchema,
    GetDocumentPreviewResponse,
    GetDocumentRecordsResponse,
    GetDocumentTargetsResponse,
    GetDocumentTemplateResponse,
    ImportDocumentTemplatesResponse,
    PreviewDocumentTemplatesImportResponse,
)
from apps.warehouse.core.services.document_templates import document_template_service
from apps.warehouse.models.document_template import DocumentTarget

# layout of the company's documents - superusers only
routes = Router(tags=["document-templates"], auth=superuser_auth)


@routes.get("", response={200: GetDocumentTargetsResponse})
def get_document_targets(request: HttpRequest):
    return GetDocumentTargetsResponse(data=document_template_service.list_targets())


@routes.post("/apply-page", response={200: ApplyPageSettingsResponse})
def apply_page_settings(request: HttpRequest, body: DocumentPageSettingsSchema):
    """Copies font, margins, logo and page numbering to the layouts of all documents."""
    return ApplyPageSettingsResponse(
        data=document_template_service.apply_page_settings_to_all(body)
    )


@routes.get("/export")
def export_document_templates(request: HttpRequest):
    """Zip of all customised layouts, to be moved to another instance."""
    response = HttpResponse(
        document_template_service.export_archive(), content_type="application/zip"
    )
    response["Content-Disposition"] = 'attachment; filename="document-templates.zip"'
    return response


@routes.post("/import/preview", response={200: PreviewDocumentTemplatesImportResponse})
def preview_document_templates_import(
    request: HttpRequest, file: UploadedFile = File(...)
):
    """Validates an exported zip and lists the documents it would replace - stores nothing."""
    return PreviewDocumentTemplatesImportResponse(
        data=document_template_service.preview_archive(file.read())
    )


@routes.post("/import", response={200: ImportDocumentTemplatesResponse})
def import_document_templates(request: HttpRequest, file: UploadedFile = File(...)):
    """Replaces the layouts present in an exported zip (all or nothing)."""
    return ImportDocumentTemplatesResponse(
        data=document_template_service.import_archive(file.read())
    )


@routes.get("/{target}", response={200: GetDocumentTemplateResponse})
def get_document_template(request: HttpRequest, target: DocumentTarget):
    return GetDocumentTemplateResponse(
        data=document_template_service.get_template(target)
    )


@routes.put("/{target}", response={200: GetDocumentTemplateResponse})
def update_document_template(
    request: HttpRequest, target: DocumentTarget, body: DocumentTemplateUpdateSchema
):
    return GetDocumentTemplateResponse(
        data=document_template_service.save_template(target, body.layout)
    )


@routes.delete("/{target}", response={200: GetDocumentTemplateResponse})
def reset_document_template(request: HttpRequest, target: DocumentTarget):
    """Drops the customised layout - the built-in default is used again."""
    return GetDocumentTemplateResponse(
        data=document_template_service.reset_template(target)
    )


@routes.get("/{target}/records", response={200: GetDocumentRecordsResponse})
def get_document_records(
    request: HttpRequest, target: DocumentTarget, q: Query[str | None] = None
):
    return GetDocumentRecordsResponse(
        data=document_template_service.list_records(target, q)
    )


@routes.post("/{target}/preview", response={200: GetDocumentPreviewResponse})
def preview_document(
    request: HttpRequest, target: DocumentTarget, body: DocumentRenderSchema
):
    """HTML of a (draft) layout over a real record."""
    return GetDocumentPreviewResponse(
        data=document_template_service.render_record_html(
            target, body.record_code, body.layout
        )
    )


@routes.post("/{target}/pdf")
def export_document_pdf(
    request: HttpRequest, target: DocumentTarget, body: DocumentRenderSchema
):
    pdf = document_template_service.render_record_pdf(
        target, body.record_code, body.layout
    )
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{body.record_code}.pdf"'
    return response
