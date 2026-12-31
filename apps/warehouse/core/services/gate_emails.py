"""
E-mails sent at the milestones ("gates") of the order flow: the confirmation of an
inbound order (OV), an offer, the confirmation of a sales order (OP), the delivery
note of a picked up OP and an invoice.

Every gate has a template (subject, body, account - see `EmailTemplate`), the user sees
it prefilled in a dialog (`prepare`), may edit it and confirms (`dispatch`): the record
is confirmed first (OV / OP) and the mail with the PDF of the record goes out via
Celery. The e-mail lands on the audit trail of the record (see `EmailService`).
"""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from django.contrib.auth.models import User
from django.db import models, transaction
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.email_html import plain_to_html, sanitize_html
from apps.warehouse.core.exceptions import (
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.gate_emails import (
    EmailAttachmentInfoSchema,
    EmailDraftSchema,
    EmailGateDispatchSchema,
    EmailGateSendSchema,
    EmailTemplateSchema,
    EmailTemplateUpdateSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.services.email import (
    EmailAttachment,
    email_service,
)
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderState,
    Invoice,
    OutboundCalculation,
    OutboundOrder,
    OutboundOrderState,
)
from apps.warehouse.models.settings import EmailGate, EmailTemplate

_COMMON_PLACEHOLDERS = {
    "code": "Číslo dokumentu",
    "external_code": "Externí (zákaznické) číslo dokumentu",
    "customer": "Název odběratele / dodavatele",
    "contact": "Kontaktní osoba",
    "company": "Název naší firmy",
    "full_name": "Celé jméno odesílatele (přihlášeného uživatele)",
    "logo": "Logo firmy (vloží se při odeslání)",
}


@dataclass(frozen=True)
class GateSpec:
    gate: EmailGate
    model: type[models.Model]
    # trigger: description of the moment, in the UI language
    trigger: str
    default_subject: str
    default_body: str
    # None = not a document template (the inbound order has its own print)
    target: DocumentTarget | None
    # the mail is part of a confirmation (the dialog replaces the confirm dialog)
    confirms: bool = False
    default_enabled: bool = True
    placeholders: dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return EmailGate(self.gate).label


_SIGNATURE = "\n\nS pozdravem\n{full_name}\n{company}"

GATES: dict[EmailGate, GateSpec] = {
    EmailGate.INBOUND_ORDER: GateSpec(
        gate=EmailGate.INBOUND_ORDER,
        model=InboundOrder,
        trigger=(
            "Při finálním potvrzení vydané objednávky (OV) - jen u dodavatelů, "
            "kteří mají v zákaznické kartě zapnuté zasílání potvrzení objednávky."
        ),
        default_subject="Objednávka {code}",
        default_body="Dobrý den,\n\nv příloze zasíláme naši objednávku {code}."
        + _SIGNATURE,
        target=None,
        confirms=True,
        default_enabled=False,
    ),
    EmailGate.OFFER: GateSpec(
        gate=EmailGate.OFFER,
        model=OutboundCalculation,
        trigger="Tlačítkem „Odeslat e-mailem“ v hlavičce stránky nabídky.",
        default_subject="Nabídka {code}",
        default_body="Dobrý den,\n\nv příloze zasíláme cenovou nabídku {code}."
        + _SIGNATURE,
        target=DocumentTarget.OFFER,
    ),
    EmailGate.OUTBOUND_ORDER: GateSpec(
        gate=EmailGate.OUTBOUND_ORDER,
        model=OutboundOrder,
        trigger=("Při potvrzení přijaté objednávky (OP) - zároveň se vytvoří výdejka."),
        default_subject="Potvrzení objednávky {code}",
        default_body="Dobrý den,\n\npotvrzujeme přijetí Vaší objednávky {code}."
        " Potvrzení najdete v příloze." + _SIGNATURE,
        target=DocumentTarget.OUTBOUND_ORDER,
        confirms=True,
    ),
    EmailGate.DELIVERY_NOTE: GateSpec(
        gate=EmailGate.DELIVERY_NOTE,
        model=OutboundOrder,
        trigger=(
            "Po dokončení výdejky přijaté objednávky (OP) - automaticky jen když si "
            "zákazník zboží vyzvedává osobně (druh dopravy s příznakem „osobní "
            "odběr“). Tlačítkem „Odeslat e-mailem“ na výdejce lze dodací list "
            "poslat při jakémkoli druhu dopravy."
        ),
        default_subject="Dodací list {code}",
        default_body="Dobrý den,\n\nv příloze zasíláme dodací list k objednávce {code}."
        + _SIGNATURE,
        target=DocumentTarget.DELIVERY_NOTE,
    ),
    EmailGate.INVOICE: GateSpec(
        gate=EmailGate.INVOICE,
        model=Invoice,
        trigger="Tlačítkem „Odeslat e-mailem“ na stránce faktury.",
        default_subject="Faktura {code}",
        default_body="Dobrý den,\n\nv příloze zasíláme fakturu {code}." + _SIGNATURE,
        target=DocumentTarget.OUTBOUND_INVOICE,
    ),
}
for _spec in GATES.values():
    _spec.placeholders.update(_COMMON_PLACEHOLDERS)


_LOGO_CID = "logo"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def fill_placeholders(text: str, values: dict[str, str], escape: bool = False) -> str:
    """
    Replaces the known `{placeholder}`s - anything else (typos, braces) stays as typed.
    `escape`: the text is HTML, so the values (names typed by users) are escaped.
    """
    return _PLACEHOLDER.sub(
        lambda m: (
            (html.escape(values[m.group(1)]) if escape else values[m.group(1)])
            if m.group(1) in values
            else m.group(0)
        ),
        text,
    )


@dataclass
class _Context:
    """What a gate knows about the record it is run for"""

    record: Any
    code: str
    customer: Customer | None
    contact_name: str
    # candidate addresses, the first one is the default recipient
    emails: list[str]


class GateEmailService:
    # ------------------------------------------------------------------ templates

    @staticmethod
    def _spec(gate: EmailGate | str) -> GateSpec:
        try:
            return GATES[EmailGate(gate)]
        except KeyError, ValueError:
            raise NotFoundException(f"Unknown e-mail gate '{gate}'") from None

    @classmethod
    def _effective(cls, spec: GateSpec) -> EmailTemplate:
        """The saved template, or an unsaved one holding the built-in defaults"""
        saved = EmailTemplate.objects.filter(gate=spec.gate).first()
        return saved or EmailTemplate(
            gate=spec.gate,
            enabled=spec.default_enabled,
            subject=spec.default_subject,
            body=spec.default_body,
        )

    @staticmethod
    def _html_body(template: EmailTemplate) -> str:
        """The body for the editor - legacy plain text is converted"""
        return template.body if template.body_is_html else plain_to_html(template.body)

    @classmethod
    def _template_schema(cls, spec: GateSpec) -> EmailTemplateSchema:
        template = cls._effective(spec)
        return EmailTemplateSchema(
            gate=spec.gate,
            label=spec.label,
            trigger=spec.trigger,
            switchable=spec.confirms,
            enabled=template.enabled,
            subject=template.subject,
            body=cls._html_body(template),
            account_id=template.account_id,
            placeholders=spec.placeholders,
        )

    @classmethod
    def list_templates(cls) -> list[EmailTemplateSchema]:
        return [cls._template_schema(spec) for spec in GATES.values()]

    @classmethod
    def get_template(cls, gate: EmailGate) -> EmailTemplateSchema:
        return cls._template_schema(cls._spec(gate))

    @classmethod
    @transaction.atomic
    def update_template(
        cls, gate: EmailGate, params: EmailTemplateUpdateSchema
    ) -> EmailTemplateSchema:
        spec = cls._spec(gate)
        template = EmailTemplate.objects.filter(gate=gate).first()
        if template is None:
            current = cls._effective(spec)
            template = EmailTemplate(
                gate=gate,
                enabled=current.enabled,
                subject=current.subject,
                body=current.body,
                account=current.account,
                body_is_html=current.body_is_html,
            )
        if "account_id" in params.model_fields_set:
            # existence check - blank (null) = the default account
            template.account = (
                email_service.get_account(params.account_id)
                if params.account_id is not None
                else None
            )
        for name in ("enabled", "subject", "body"):
            value = getattr(params, name)
            if value is None:
                continue
            if name == "body":
                # the editor sends HTML
                value = sanitize_html(value)
                template.body_is_html = True
            setattr(
                template,
                name,
                value.strip() if isinstance(value, str) and name != "body" else value,
            )
        template.save()
        return cls._template_schema(spec)

    @classmethod
    @transaction.atomic
    def reset_template(cls, gate: EmailGate) -> EmailTemplateSchema:
        EmailTemplate.objects.filter(gate=gate).delete()
        return cls._template_schema(cls._spec(gate))

    # ------------------------------------------------------------------- records

    @staticmethod
    def _first_emails(*candidates: str | None) -> list[str]:
        seen: list[str] = []
        for candidate in candidates:
            address = (candidate or "").strip()
            if address and address not in seen:
                seen.append(address)
        return seen

    @classmethod
    def _context(cls, spec: GateSpec, code: str) -> _Context:
        record: Any = spec.model._default_manager.filter(code=code).first()
        if record is None:
            raise NotFoundException(f"{spec.label}: record '{code}' not found")

        contact = getattr(record, "contact", None)
        contact_name = contact.get_full_name() if contact else ""
        contact_email = contact.email if contact else ""

        if spec.gate == EmailGate.INBOUND_ORDER:
            customer = record.supplier
            emails = cls._first_emails(customer.email)
        elif spec.gate == EmailGate.INVOICE:
            customer = record.customer
            emails = cls._first_emails(
                *(customer.invoice_emails.split(",") if customer else ()),
            ) or cls._first_emails(customer.email if customer else None)
        else:
            customer = record.customer
            shipping = getattr(record, "shipping", None)
            pickup_email = (
                shipping.email
                if spec.gate == EmailGate.DELIVERY_NOTE and shipping
                else None
            )
            emails = cls._first_emails(pickup_email, contact_email, customer.email)
        return _Context(record, code, customer, contact_name, emails)

    @staticmethod
    def _placeholder_values(
        context: _Context, request: RequestContext | None
    ) -> dict[str, str]:
        company = Customer.objects.filter(is_self=True, is_deleted=False).first()
        user = (
            User.objects.filter(pk=request.user_id).first()
            if request and request.user_id is not None
            else None
        )
        return {
            "full_name": (user.get_full_name().strip() or user.get_username())
            if user
            else "",
            "code": context.code,
            "external_code": getattr(context.record, "external_code", None) or "",
            "customer": context.customer.name if context.customer else "",
            "contact": context.contact_name,
            "company": company.name if company else "",
        }

    @classmethod
    def _applies(
        cls, spec: GateSpec, context: _Context, manual: bool = False
    ) -> str | None:
        """None = the gate applies, otherwise why it does not (UI language)

        `manual`: the user presses the button - the automatic-only restrictions
        (personal pickup of the delivery note) are lifted"""
        record = context.record
        if spec.gate == EmailGate.INBOUND_ORDER:
            if record.state != InboundOrderState.DRAFT:
                return "Objednávka už byla potvrzena."
            if not context.customer or not context.customer.requires_order_email:
                return "Dodavatel nemá zapnuté zasílání potvrzení objednávky."
        if spec.gate == EmailGate.OUTBOUND_ORDER:
            if record.state != OutboundOrderState.SUBMITTED:
                return "Objednávka už byla potvrzena."
        if spec.gate == EmailGate.DELIVERY_NOTE and not manual:
            shipping = getattr(record, "shipping", None)
            if not (shipping and shipping.shipping_type.is_personal_pickup):
                return "Zákazník si zboží nevyzvedává osobně."
        if spec.confirms and not cls._effective(spec).enabled:
            return "Odesílání je v nastavení e-mailových šablon vypnuté."
        if spec.confirms and not email_service.any_configured():
            return "E-mailový server není nastaven."
        return None

    # ----------------------------------------------------------------- documents

    @classmethod
    def _render_pdf(cls, spec: GateSpec, code: str) -> bytes:
        if spec.target is None:
            from apps.warehouse.core.services.orders import OrdersService

            return OrdersService.get_pdf(code)
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        return document_template_service.render_record_pdf(spec.target, code)

    @classmethod
    def check_document(cls, gate: EmailGate, code: str) -> None:
        """404 for an unknown gate / record"""
        cls._context(cls._spec(gate), code)

    @classmethod
    def get_document(cls, gate: EmailGate, code: str) -> bytes:
        """PDF that goes out with the e-mail (rendered by the PDF job worker)"""
        spec = cls._spec(gate)
        cls._context(spec, code)  # 404 for an unknown record
        return cls._render_pdf(spec, code)

    @classmethod
    def _render_pdf_in_worker(cls, gate: EmailGate, code: str) -> bytes:
        """The request never runs WeasyPrint itself - a worker does, with time limits"""
        from apps.warehouse.core.schemas.pdf_jobs import PdfJobKind, PdfJobStartSchema
        from apps.warehouse.core.services.pdf_jobs import pdf_job_service

        return pdf_job_service.render_and_wait(
            PdfJobStartSchema(kind=PdfJobKind.GATE_EMAIL, record_code=code, gate=gate)
        )

    # ------------------------------------------------------------------- dialogs

    @staticmethod
    def _default_account_id(template: EmailTemplate) -> int | None:
        if template.account_id is not None:
            return template.account_id
        default = email_service.get_default_account()
        return default.pk if default else None

    @classmethod
    def prepare(
        cls, gate: EmailGate, code: str, request: RequestContext | None = None
    ) -> EmailDraftSchema:
        """What the dialog starts with: the template filled in for the record"""
        spec = cls._spec(gate)
        context = cls._context(spec, code)
        template = cls._effective(spec)
        values = cls._placeholder_values(context, request)
        reason = cls._applies(spec, context, manual=True)
        return EmailDraftSchema(
            gate=spec.gate,
            record_code=code,
            label=spec.label,
            applies=reason is None,
            reason=reason,
            # applies to the automatic flow too, not just to the manual button
            automatic=cls._applies(spec, context) is None,
            confirms=spec.confirms,
            smtp_configured=email_service.any_configured(),
            # invoices go to all billing addresses, the rest to the main one only
            to=context.emails if spec.gate == EmailGate.INVOICE else context.emails[:1],
            subject=fill_placeholders(template.subject, values),
            body=fill_placeholders(cls._html_body(template), values, escape=True),
            account_id=cls._default_account_id(template),
            attachment=EmailAttachmentInfoSchema(
                filename=f"{code}.pdf", label=f"{spec.label} ({code}.pdf)"
            ),
        )

    @classmethod
    def dispatch(
        cls,
        gate: EmailGate,
        code: str,
        params: EmailGateSendSchema,
        context: RequestContext,
    ) -> EmailGateDispatchSchema:
        """
        Confirms the record (OV / OP) and mails its PDF. Everything that may fail is
        checked / rendered first, so a refused mail never leaves a half done action.
        """
        spec = cls._spec(gate)
        record_context = cls._context(spec, code)

        if not spec.confirms and not params.send_email:
            raise WarehouseItemBadRequestError("Nothing to do - no e-mail requested.")

        attachments: list[EmailAttachment] = []
        account_id = params.account_id or cls._effective(spec).account_id
        body = params.body
        if params.send_email:
            attachments = [
                EmailAttachment(
                    filename=f"{code}.pdf",
                    content=cls._render_pdf_in_worker(gate, code),
                    mimetype="application/pdf",
                )
            ]
            body = params.body
            if params.body_is_html:
                body, logo = cls._with_logo(sanitize_html(body))
                attachments += logo
            email_service.assert_can_send(params.to, attachments, account_id)

        confirmed = False
        if spec.confirms:
            cls._confirm(spec, code, context)
            confirmed = True

        result = None
        if params.send_email:
            user = (
                User.objects.filter(pk=context.user_id).first()
                if context.user_id is not None
                else None
            )
            result = email_service.send(
                to=params.to,
                subject=params.subject,
                body=body,
                attachments=attachments,
                audit=audit_service.encode_ref(record_context.record, user),
                account_id=account_id,
                html=params.body_is_html,
            )
            logger.info("Gate e-mail '{}' of '{}' queued", spec.gate, code)
        return EmailGateDispatchSchema(confirmed=confirmed, email=result)

    @classmethod
    def auto_send(
        cls,
        gate: EmailGate,
        code: str,
        context: RequestContext,
        also_audit: Sequence[models.Model] = (),
    ) -> bool:
        """
        Mails the record's document with the saved template and no prompt (a quick
        sell's delivery note). Best effort: no recipient / no SMTP server is skipped
        and a failure is only logged, nothing is raised. The outcome lands on the
        record's audit trail (and `also_audit`, e.g. the výdejka). True = queued.
        """
        record: models.Model | None = None
        try:
            spec = cls._spec(gate)
            record_context = cls._context(spec, code)
            record = record_context.record
            targets = [record, *also_audit]

            def audit(message: str, **changes: Any) -> None:
                for target in targets:
                    audit_service.add_entry(
                        target,
                        action=AuditAction.OTHER,
                        user=context.user_id,
                        reason=message,
                        changes=changes or None,
                    )

            skip = cls._applies(spec, record_context)
            if skip is None and not record_context.emails:
                skip = "příjemce nemá zadanou e-mailovou adresu."
            if skip is None and not email_service.any_configured():
                skip = "E-mailový server není nastaven."
            if skip is not None:
                audit(AuditMessages.DELIVERY_NOTE_AUTO_SKIPPED.CS.format(reason=skip))
                logger.info("Automatic '{}' mail of '{}' skipped: {}", gate, code, skip)
                return False

            template = cls._effective(spec)
            values = cls._placeholder_values(record_context, context)
            body, logo = cls._with_logo(
                sanitize_html(
                    fill_placeholders(cls._html_body(template), values, escape=True)
                )
            )
            attachments = [
                EmailAttachment(
                    filename=f"{code}.pdf",
                    content=cls._render_pdf_in_worker(gate, code),
                    mimetype="application/pdf",
                ),
                *logo,
            ]
            recipient = record_context.emails[0]
            user = (
                User.objects.filter(pk=context.user_id).first()
                if context.user_id is not None
                else None
            )
            email_service.send(
                to=[recipient],
                subject=fill_placeholders(template.subject, values),
                body=body,
                attachments=attachments,
                audit=audit_service.encode_ref(record, user),
                account_id=template.account_id,
                html=True,
            )
            audit(
                AuditMessages.DELIVERY_NOTE_AUTO_QUEUED.CS.format(recipients=recipient),
                recipient=recipient,
            )
            return True
        except Exception as exc:
            logger.exception("Automatic '{}' mail of '{}' failed", gate, code)
            try:
                for target in [record, *also_audit] if record else also_audit:
                    audit_service.add_entry(
                        target,
                        action=AuditAction.ERROR,
                        user=context.user_id,
                        reason=AuditMessages.DELIVERY_NOTE_AUTO_FAILED.CS.format(
                            error=exc
                        ),
                    )
            except Exception:
                logger.exception("Audit of the failed automatic mail failed too")
            return False

    @staticmethod
    def _with_logo(body: str) -> tuple[str, list[EmailAttachment]]:
        """Fills `{logo}` with the inline company logo (empty without a logo)"""
        if "{logo}" not in body:
            return body, []
        logo = settings_service.get_logo_file()
        if logo is None:
            return body.replace("{logo}", ""), []
        content, mimetype = logo
        company = Customer.objects.filter(is_self=True, is_deleted=False).first()
        alt = html.escape(company.name if company else "", quote=True)
        image = (
            f'<img src="cid:{_LOGO_CID}" alt="{alt}" height="80" '
            'style="height:80px; width:auto;">'
        )
        return body.replace("{logo}", image), [
            EmailAttachment(
                filename=f"logo.{mimetype.split('/')[-1]}",
                content=content,
                mimetype=mimetype,
                content_id=_LOGO_CID,
            )
        ]

    @staticmethod
    def _confirm(spec: GateSpec, code: str, context: RequestContext) -> None:
        # imported here: the order services pull in a lot (and would loop back)
        if spec.gate == EmailGate.INBOUND_ORDER:
            from apps.warehouse.core.services.orders import OrdersService

            OrdersService.transition_order(code, context=context, action="next")
        elif spec.gate == EmailGate.OUTBOUND_ORDER:
            from apps.warehouse.core.services.outbound_orders import (
                outbound_orders_service,
            )

            outbound_orders_service.transition_order(
                code, context=context, action="next"
            )


gate_email_service = GateEmailService()
