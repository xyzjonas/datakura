"""
Outgoing mail. Sending runs in a Celery task by default (the SMTP server may be slow
or down, the request must not wait for it); `in_process` is for systems without a
queue and for tests.

Attachments are staged to the (worker shared) storage for the task, since the Celery
payload is JSON.
"""

from __future__ import annotations

import mimetypes
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from email.utils import formataddr
from typing import Any

from celery.result import AsyncResult
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.mail import EmailMessage, EmailMultiAlternatives, get_connection
from django.core.mail.backends.base import BaseEmailBackend
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import transaction
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.email_html import html_to_text, wrap_html_document
from apps.warehouse.core.exceptions import (
    EmailNotConfiguredError,
    EmailSendError,
    ApiBaseException,
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.schemas.email import (
    EmailExecution,
    EmailJobStatusSchema,
    EmailSendResultSchema,
    EmailSettingsUpdateSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.settings import EmailSettings

STAGING_DIR = "email"
MAX_ATTACHMENTS_BYTES = 25 * 1024 * 1024

STATUS_SENT = "sent"
STATUS_FAILED = "failed"

_RUNNING_STATES = {"STARTED", "RETRY"}


@dataclass(frozen=True)
class EmailAttachment:
    filename: str
    content: bytes
    mimetype: str | None = None
    # set = shown inline in the HTML body (`<img src="cid:...">`), not a download
    content_id: str | None = None

    @property
    def resolved_mimetype(self) -> str:
        return (
            self.mimetype
            or mimetypes.guess_type(self.filename)[0]
            or "application/octet-stream"
        )


@dataclass(frozen=True)
class EmailSender:
    """Per mail sender override, blank = what the SMTP settings say"""

    from_email: str = ""
    from_name: str = ""


class _HtmlEmail(EmailMultiAlternatives):
    """text + HTML alternative, the inline images are related to the HTML part"""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.inline_images: list[EmailAttachment] = []

    def _add_bodies(self, msg):
        msg = super()._add_bodies(msg)
        html_part = msg.get_body(("html",))
        for image in self.inline_images:
            maintype, subtype = image.resolved_mimetype.split("/", 1)
            html_part.add_related(
                image.content,
                maintype,
                subtype,
                cid=f"<{image.content_id}>",
                filename=image.filename,
                disposition="inline",
            )
        return msg


class EmailService:
    # ------------------------------------------------------------------ settings

    @staticmethod
    def get_settings() -> EmailSettings:
        return EmailSettings.load()

    @staticmethod
    @transaction.atomic
    def update_settings(params: EmailSettingsUpdateSchema) -> EmailSettings:
        settings = EmailSettings.load()
        for field in (
            "host",
            "port",
            "username",
            "password",
            "security",
            "timeout",
            "from_email",
            "from_name",
            "reply_to",
        ):
            value = getattr(params, field)
            if value is None:
                continue
            setattr(settings, field, value.strip() if isinstance(value, str) else value)
        for field in ("from_email", "reply_to"):
            EmailService.assert_valid_address(getattr(settings, field), blank_ok=True)
        settings.save()
        return settings

    # ------------------------------------------------------------------- sending

    def send(
        self,
        to: Sequence[str],
        subject: str,
        body: str = "",
        attachments: Sequence[EmailAttachment] = (),
        execution: EmailExecution = "queue",
        audit: dict | None = None,
        sender: EmailSender | None = None,
        html: bool = False,
    ) -> EmailSendResultSchema:
        """
        Sends the mail (plain text, or an HTML `body` with an auto generated text
        alternative when `html`; plus optional attachments) using the configured server.

        queue: returns once the task is queued (`job_id` to poll), errors of the
        delivery surface in the job. in_process: delivers right away and raises
        `EmailSendError` when the server refuses.

        `audit` (see `AuditService.encode_ref`) puts the sent mail (which documents,
        to whom) on the trail of a record once the server accepted it.

        `sender` overrides the configured sender (blank parts keep the defaults).
        """
        recipients = self.assert_can_send(to, attachments, sender)
        sender_payload = asdict(sender) if sender else None

        if execution == "in_process":
            try:
                self._deliver(
                    recipients, subject, body, list(attachments), sender, html
                )
            except EmailSendError as exc:
                self._log_failed(
                    audit,
                    recipients,
                    subject,
                    [a.filename for a in attachments],
                    str(exc),
                )
                raise
            self._log_sent(
                audit, recipients, subject, [a.filename for a in attachments]
            )
            return EmailSendResultSchema(execution=execution)

        job_id = str(uuid.uuid4())
        staged = self._stage(job_id, attachments)
        try:
            from apps.warehouse.tasks import send_email_task

            send_email_task.apply_async(
                args=[
                    {
                        "to": recipients,
                        "subject": subject,
                        "body": body,
                        "attachments": staged,
                        "audit": audit,
                        "sender": sender_payload,
                        "html": html,
                    }
                ],
                task_id=job_id,
            )
        except Exception:
            self._discard([item["path"] for item in staged])
            raise
        logger.info("Email job {} queued for {} recipient(s)", job_id, len(recipients))
        return EmailSendResultSchema(execution=execution, job_id=job_id)

    def assert_can_send(
        self,
        to: Sequence[str],
        attachments: Sequence[EmailAttachment] = (),
        sender: EmailSender | None = None,
    ) -> list[str]:
        """
        Everything `send` checks up front - lets callers fail before they change
        anything else. Returns the cleaned recipients.
        """
        recipients = self._clean_recipients(to)
        if sender and sender.from_email:
            self.assert_valid_address(sender.from_email)
        if sum(len(a.content) for a in attachments) > MAX_ATTACHMENTS_BYTES:
            raise WarehouseItemBadRequestError(
                f"Attachments exceed {MAX_ATTACHMENTS_BYTES // (1024 * 1024)} MB."
            )
        # fail fast instead of a failed job nobody watches
        self._assert_configured(EmailSettings.load())
        return recipients

    def run_queued(self, payload: dict) -> dict:
        """Body of the Celery task. Never raises for delivery problems - reports them"""
        staged = payload.get("attachments", [])
        filenames = [item.get("filename", "") for item in staged]
        try:
            attachments = [
                EmailAttachment(
                    filename=item["filename"],
                    content=self._read_staged(item["path"]),
                    mimetype=item.get("mimetype"),
                    content_id=item.get("content_id"),
                )
                for item in staged
            ]
            sender = payload.get("sender")
            self._deliver(
                payload["to"],
                payload["subject"],
                payload["body"],
                attachments,
                EmailSender(**sender) if sender else None,
                payload.get("html", False),
            )
            self._log_sent(
                payload.get("audit"),
                payload["to"],
                payload["subject"],
                [a.filename for a in attachments],
            )
            return {"status": STATUS_SENT, "error": None}
        except ApiBaseException as exc:
            logger.warning("Email job failed: {}", exc)
            self._log_failed(
                payload.get("audit"),
                payload.get("to", []),
                payload.get("subject", ""),
                filenames,
                str(exc),
            )
            return {"status": STATUS_FAILED, "error": str(exc)}
        except Exception as exc:  # staged file gone, ... - still a result, not a crash
            logger.exception("Email job crashed")
            self._log_failed(
                payload.get("audit"),
                payload.get("to", []),
                payload.get("subject", ""),
                filenames,
                f"{type(exc).__name__}: {exc}",
            )
            return {"status": STATUS_FAILED, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            self._discard([item["path"] for item in staged])

    def get_job_status(self, job_id: str) -> EmailJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"Email job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            return EmailJobStatusSchema(job_id=job_id, state="running")
        if state == "SUCCESS":
            envelope = task.result
            if envelope.get("status") == STATUS_SENT:
                return EmailJobStatusSchema(job_id=job_id, state="succeeded")
            return EmailJobStatusSchema(
                job_id=job_id, state="failed", error=envelope.get("error")
            )
        if state in ("FAILURE", "REVOKED"):
            return EmailJobStatusSchema(
                job_id=job_id, state="failed", error=f"Interrupted: {task.result}"
            )
        # Celery reports unknown ids as PENDING, too
        return EmailJobStatusSchema(job_id=job_id, state="pending")

    # ---------------------------------------------------------------- connection

    def test_connection(self) -> None:
        """Opens (and closes) a connection - login included. Raises on any failure"""
        settings = EmailSettings.load()
        self._assert_configured(settings)
        connection = self._connection(settings)
        try:
            connection.open()
        except Exception as exc:
            raise EmailSendError(self._describe(exc)) from exc
        finally:
            connection.close()

    # ------------------------------------------------------------------ internal

    def _deliver(
        self,
        to: Sequence[str],
        subject: str,
        body: str,
        attachments: Sequence[EmailAttachment],
        sender: EmailSender | None = None,
        html: bool = False,
    ) -> None:
        settings = EmailSettings.load()
        self._assert_configured(settings)
        from_email = (sender.from_email if sender else "") or settings.from_email
        from_name = (sender.from_name if sender else "") or settings.from_name
        options: dict[str, Any] = {
            "subject": subject,
            "from_email": formataddr((from_name, from_email)),
            "to": list(to),
            "reply_to": [settings.reply_to] if settings.reply_to else None,
            "connection": self._connection(settings),
        }
        message: EmailMessage
        if html:
            message = _HtmlEmail(body=html_to_text(body), **options)
            message.attach_alternative(wrap_html_document(body, subject), "text/html")
        else:
            message = EmailMessage(body=body, **options)
        for attachment in attachments:
            if attachment.content_id and isinstance(message, _HtmlEmail):
                message.inline_images.append(attachment)
            else:
                message.attach(
                    attachment.filename,
                    attachment.content,
                    attachment.resolved_mimetype,
                )
        try:
            message.send(fail_silently=False)
        except Exception as exc:
            raise EmailSendError(self._describe(exc)) from exc
        logger.info("Email '{}' sent to {} recipient(s)", subject, len(to))

    @staticmethod
    def _record_invoice_status(audit: dict | None, status: str) -> None:
        """Flags the delivery outcome on the invoice (no-op for other records)"""
        from apps.warehouse.core.services.invoices import invoice_service
        from apps.warehouse.models.orders import InvoiceEmailStatus

        try:
            invoice_service.record_email_status(audit, InvoiceEmailStatus(status))
        except Exception:  # never break the mail job over a status flag
            logger.exception("Could not record the e-mail status for {}", audit)

    @staticmethod
    def _log_sent(
        audit: dict | None, to: Sequence[str], subject: str, filenames: list[str]
    ) -> None:
        EmailService._record_invoice_status(audit, "sent")
        document = ", ".join(filenames) or subject
        recipients = ", ".join(to)
        audit_service.add_entry_for_ref(
            audit,
            AuditAction.OTHER,
            changes={"document": document, "to": list(to), "subject": subject},
            reason=AuditMessages.EMAIL_SENT.CS.format(
                document=document, recipients=recipients
            ),
        )

    @staticmethod
    def _log_failed(
        audit: dict | None,
        to: Sequence[str],
        subject: str,
        filenames: list[str],
        error: str,
    ) -> None:
        """A failed delivery leaves an error entry on the record's trail"""
        if not audit:
            return
        EmailService._record_invoice_status(audit, "failed")
        document = ", ".join(filenames) or subject
        recipients = ", ".join(to)
        audit_service.add_entry_for_ref(
            audit,
            AuditAction.ERROR,
            changes={
                "document": document,
                "to": list(to),
                "subject": subject,
                "error": error,
            },
            reason=AuditMessages.EMAIL_FAILED.CS.format(
                document=document, recipients=recipients, error=error
            ),
        )

    @staticmethod
    def _connection(settings: EmailSettings) -> BaseEmailBackend:
        # backend comes from the Django `EMAIL_BACKEND` (SMTP; in-memory in tests)
        return get_connection(
            host=settings.host,
            port=settings.port,
            username=settings.username,
            password=settings.password,
            use_tls=settings.security == "starttls",
            use_ssl=settings.security == "ssl",
            timeout=settings.timeout,
        )

    @staticmethod
    def _describe(exc: Exception) -> str:
        return f"{type(exc).__name__}: {exc}"

    @staticmethod
    def _assert_configured(settings: EmailSettings) -> None:
        if not settings.is_configured:
            raise EmailNotConfiguredError(
                "Set the SMTP server and the sender address first."
            )

    @staticmethod
    def assert_valid_address(address: str, blank_ok: bool = False) -> None:
        if not address and blank_ok:
            return
        try:
            validate_email(address)
        except ValidationError:
            raise WarehouseItemBadRequestError(
                f"'{address}' is not a valid e-mail address."
            ) from None

    @classmethod
    def _clean_recipients(cls, to: Sequence[str]) -> list[str]:
        recipients = [address.strip() for address in to if address.strip()]
        if not recipients:
            raise WarehouseItemBadRequestError("No recipient given.")
        for address in recipients:
            cls.assert_valid_address(address)
        return recipients

    @staticmethod
    def _stage(job_id: str, attachments: Sequence[EmailAttachment]) -> list[dict]:
        staged: list[dict] = []
        try:
            for index, attachment in enumerate(attachments):
                path = default_storage.save(
                    f"{STAGING_DIR}/{job_id}/{index}.bin",
                    ContentFile(attachment.content),
                )
                staged.append(
                    {
                        "path": path,
                        "filename": attachment.filename,
                        "mimetype": attachment.resolved_mimetype,
                        "content_id": attachment.content_id,
                    }
                )
        except Exception:
            EmailService._discard([item["path"] for item in staged])
            raise
        return staged

    @staticmethod
    def _read_staged(path: str) -> bytes:
        with default_storage.open(path, "rb") as staged:
            return staged.read()

    @staticmethod
    def _discard(paths: list[str]) -> None:
        for path in paths:
            try:
                default_storage.delete(path)
            except OSError as exc:
                logger.warning("Could not delete staged file '{}': {}", path, exc)


email_service = EmailService()
