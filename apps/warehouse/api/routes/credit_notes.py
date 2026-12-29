from django.http import HttpRequest, HttpResponse
from ninja import Query
from apps.warehouse.core.auth import admin_auth
from ninja.pagination import paginate
from ninja.router import Router

from apps.warehouse.api.pagination import CreditNotesPagination
from apps.warehouse.core.schemas.audit import GetAuditTimelineResponse
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.base_orders import CreditNoteDirection
from apps.warehouse.core.schemas.credit_notes import (
    CreditNoteFilterSchema,
    CreditNoteItemsUpdateSchema,
    CreditNoteSchema,
    CreditNoteTransitionSchema,
    CreditNoteUpdateSchema,
    GetCreditNoteResponse,
)
from apps.warehouse.core.services.accounting_export.service import (
    AccountingSystem,
    accounting_export_service,
)
from apps.warehouse.core.services.credit_notes import credit_notes_service

routes = Router(tags=["credit_note"], auth=admin_auth)


@routes.get("/{direction}", response={200: list[CreditNoteSchema]})
@paginate(CreditNotesPagination)
def get_credit_notes(
    request: HttpRequest,
    direction: CreditNoteDirection,
    filters: Query[CreditNoteFilterSchema],
):
    """Credit notes issued to customers (`issued`) or received from suppliers (`received`)."""
    return credit_notes_service.get_credit_notes(direction, filters)


@routes.get("/{direction}/{code}", response={200: GetCreditNoteResponse})
def get_credit_note(request: HttpRequest, direction: CreditNoteDirection, code: str):
    return GetCreditNoteResponse(
        data=credit_notes_service.get_credit_note(direction, code)
    )


@routes.get("/{direction}/{code}/audits", response={200: GetAuditTimelineResponse})
def get_credit_note_audits(
    request: HttpRequest, direction: CreditNoteDirection, code: str
):
    return GetAuditTimelineResponse(
        data=credit_notes_service.get_audits(direction, code)
    )


@routes.put("/{direction}/{code}", response={200: GetCreditNoteResponse})
def update_credit_note(
    request: HttpRequest,
    direction: CreditNoteDirection,
    code: str,
    body: CreditNoteUpdateSchema,
):
    return GetCreditNoteResponse(
        data=credit_notes_service.update_credit_note(
            direction, code, body, RequestContext.from_django_request(request)
        )
    )


@routes.put("/{direction}/{code}/items", response={200: GetCreditNoteResponse})
def update_credit_note_items(
    request: HttpRequest,
    direction: CreditNoteDirection,
    code: str,
    body: CreditNoteItemsUpdateSchema,
):
    return GetCreditNoteResponse(
        data=credit_notes_service.update_items(
            direction, code, body, RequestContext.from_django_request(request)
        )
    )


@routes.post("/{direction}/{code}/transition", response={200: GetCreditNoteResponse})
def transition_credit_note(
    request: HttpRequest,
    direction: CreditNoteDirection,
    code: str,
    body: CreditNoteTransitionSchema,
):
    return GetCreditNoteResponse(
        data=credit_notes_service.transition(
            direction, code, body, RequestContext.from_django_request(request)
        )
    )


@routes.get("/{direction}/{code}/pdf")
def get_credit_note_pdf(
    request: HttpRequest, direction: CreditNoteDirection, code: str
):
    response = HttpResponse(
        credit_notes_service.get_pdf(direction, code), content_type="application/pdf"
    )
    response["Content-Disposition"] = f'attachment; filename="{code}.pdf"'
    return response


@routes.get("/{direction}/{code}/html")
def get_credit_note_html(
    request: HttpRequest, direction: CreditNoteDirection, code: str
):
    return HttpResponse(
        credit_notes_service.get_html(direction, code), content_type="text/html"
    )


@routes.get("/{direction}/{code}/export")
def export_credit_note(
    request: HttpRequest,
    direction: CreditNoteDirection,
    code: str,
    system: AccountingSystem = AccountingSystem.ABRA_FLEXI,
):
    """Accounting-system import file of a confirmed credit note (default: ABRA Flexi XML)."""
    file = accounting_export_service.export_credit_note(direction, code, system)
    response = HttpResponse(file.content, content_type=file.content_type)
    response["Content-Disposition"] = f'attachment; filename="{file.filename}"'
    return response
