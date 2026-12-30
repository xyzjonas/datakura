from __future__ import annotations

from ninja import Schema
from pydantic import Field

from apps.warehouse.core.schemas.base import Response
from apps.warehouse.core.schemas.email import EmailSendResultSchema
from apps.warehouse.models.settings import EmailGate


class EmailTemplateSchema(Schema):
    gate: EmailGate
    label: str
    # what happens at the gate, in words (shown next to the template)
    trigger: str
    # automatic gates (part of a confirmation) can be switched off
    switchable: bool
    enabled: bool
    subject: str
    # always HTML (legacy plain text templates are converted)
    body: str
    # blank = the default account
    account_id: int | None
    # `{name}` -> what it stands for
    placeholders: dict[str, str]


class EmailTemplateUpdateSchema(Schema):
    # None = keep the current value
    enabled: bool | None = None
    subject: str | None = Field(default=None, max_length=255)
    # HTML from the rich text editor (sanitised on save)
    body: str | None = Field(default=None, max_length=50_000)
    # None: keep the current value, unless sent explicitly (null = the default account)
    account_id: int | None = None


class EmailAttachmentInfoSchema(Schema):
    filename: str
    label: str


class EmailDraftSchema(Schema):
    gate: EmailGate
    record_code: str
    label: str
    # the gate applies to this record: shows the dialog / sends the mail. False =
    # the caller carries on with its plain action (`reason` says why not)
    applies: bool
    reason: str | None = None
    # the gate applies also without a user decision (auto send / auto-open dialog),
    # False = only the manual button is offered (e.g. delivery note, no pickup)
    automatic: bool = True
    # the e-mail is sent as part of confirming the record (vs. just mailing it)
    confirms: bool
    smtp_configured: bool
    to: list[str]
    subject: str
    # HTML; `{logo}` is left in, it is filled in when the mail goes out
    body: str
    # the account to send with: the one of the template, else the default one
    account_id: int | None
    attachment: EmailAttachmentInfoSchema


class EmailGateSendSchema(Schema):
    # False = only do the confirmation, send nothing (confirming gates only)
    send_email: bool = True
    to: list[str] = Field(default_factory=list, max_length=20)
    subject: str = Field(default="", max_length=255)
    body: str = Field(default="", max_length=50_000)
    # True = `body` is HTML (the dialog), False = plain text
    body_is_html: bool = False
    # blank = the account of the template, else the default one
    account_id: int | None = None


class EmailGateDispatchSchema(Schema):
    # the record has been moved forward (OV / OP confirmation)
    confirmed: bool
    # None = no e-mail was requested
    email: EmailSendResultSchema | None = None


class GetEmailTemplatesResponse(Response[list[EmailTemplateSchema]]): ...


class GetEmailTemplateResponse(Response[EmailTemplateSchema]): ...


class GetEmailDraftResponse(Response[EmailDraftSchema]): ...


class EmailGateDispatchResponse(Response[EmailGateDispatchSchema]): ...
