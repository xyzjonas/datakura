from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from ninja import Router

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.gate_emails import (
    EmailGateDispatchResponse,
    EmailGateSendSchema,
    EmailTemplateUpdateSchema,
    GetEmailDraftResponse,
    GetEmailTemplateResponse,
    GetEmailTemplatesResponse,
)
from apps.warehouse.core.services.gate_emails import gate_email_service
from apps.warehouse.models.settings import EmailGate

# the dialogs are for everybody who may confirm / send, the templates (defaults of
# the dialogs) are company settings - superusers only
routes = Router(tags=["gate-emails"])


@routes.get(
    "/templates", response={200: GetEmailTemplatesResponse}, auth=superuser_auth
)
def get_email_templates(request: HttpRequest):
    return GetEmailTemplatesResponse(data=gate_email_service.list_templates())


@routes.put(
    "/templates/{gate}", response={200: GetEmailTemplateResponse}, auth=superuser_auth
)
def update_email_template(
    request: HttpRequest, gate: EmailGate, body: EmailTemplateUpdateSchema
):
    return GetEmailTemplateResponse(data=gate_email_service.update_template(gate, body))


@routes.delete(
    "/templates/{gate}", response={200: GetEmailTemplateResponse}, auth=superuser_auth
)
def reset_email_template(request: HttpRequest, gate: EmailGate):
    """Drops the saved template - the built-in defaults are used again"""
    return GetEmailTemplateResponse(data=gate_email_service.reset_template(gate))


@routes.get("/{gate}/{record_code}/draft", response={200: GetEmailDraftResponse})
def get_email_draft(request: HttpRequest, gate: EmailGate, record_code: str):
    """The e-mail of the gate prefilled from its template for the record"""
    return GetEmailDraftResponse(
        data=gate_email_service.prepare(
            gate, record_code, RequestContext.from_django_request(request)
        )
    )


@routes.get("/{gate}/{record_code}/document")
def get_email_document(request: HttpRequest, gate: EmailGate, record_code: str):
    """PDF attached to the e-mail (preview link of the dialog)"""
    response = HttpResponse(
        gate_email_service.get_document(gate, record_code),
        content_type="application/pdf",
    )
    response["Content-Disposition"] = f'inline; filename="{record_code}.pdf"'
    return response


@routes.post("/{gate}/{record_code}/send", response={200: EmailGateDispatchResponse})
def send_gate_email(
    request: HttpRequest,
    gate: EmailGate,
    record_code: str,
    body: EmailGateSendSchema,
):
    """Confirms the record (OV / OP gates) and e-mails its PDF in the background"""
    return EmailGateDispatchResponse(
        data=gate_email_service.dispatch(
            gate,
            record_code,
            body,
            context=RequestContext.from_django_request(request),
        )
    )
