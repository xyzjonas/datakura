from __future__ import annotations

from enum import StrEnum
from typing import Literal

from ninja import Schema

from apps.warehouse.core.schemas.base import Response
from apps.warehouse.core.schemas.base_orders import CreditNoteDirection
from apps.warehouse.core.schemas.document_templates import DocumentLayoutSchema
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.settings import EmailGate


class PdfJobKind(StrEnum):
    DOCUMENT_TEMPLATE = "document_template"  # `target` + (draft) `layout`
    GATE_EMAIL = "gate_email"  # `gate`: the PDF attached to the e-mail
    INVOICE = "invoice"
    CREDIT_NOTE = "credit_note"  # `direction`
    INBOUND_ORDER = "inbound_order"


class PdfJobStartSchema(Schema):
    kind: PdfJobKind
    record_code: str
    target: DocumentTarget | None = None
    gate: EmailGate | None = None
    direction: CreditNoteDirection | None = None
    layout: DocumentLayoutSchema | None = None  # None => the saved layout


class PdfJobStartedSchema(Schema):
    job_id: str


class PdfJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    url: str | None = None  # media link of the rendered PDF
    filename: str | None = None
    error: str | None = None


class PdfJobStartedResponse(Response[PdfJobStartedSchema]): ...


class PdfJobStatusResponse(Response[PdfJobStatusSchema]): ...
