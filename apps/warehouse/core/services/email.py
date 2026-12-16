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
from dataclasses import dataclass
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
    EmailAccountCreateSchema,
    EmailAccountUpdateSchema,
    EmailExecution,
    EmailJobStatusSchema,
    EmailSendResultSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.settings import EmailAccount, EmailTemplate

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
    # ------------------------------------------------------------------ accounts

    _FIELDS = (
        "name",
        "host",
        "port",
        "username",
        "password",
        "security",
        "timeout",
        "from_email",
        "from_name",
        "reply_to",
    )

    @staticmethod
    def list_accounts() -> list[EmailAccount]:
        return list(EmailAccount.objects.all())

    @staticmethod
    def get_account(account_id: int) -> EmailAccount:
        account = EmailAccount.objects.filter(pk=account_id).first()
        if account is None:
            raise NotFoundException(f"E-mail account {account_id} not found")
        return account

    @staticmethod
    def get_default_account() -> EmailAccount | None:
        return EmailAccount.objects.filter(is_default=True).first()

    @classmethod
    def resolve_account(cls, account_id: int | None = None) -> EmailAccount:
        """The account to send with: the given one, blank = the global default"""
        if account_id is None:
            account = cls.get_default_account()
            if account is None:
                raise EmailNotConfiguredError("No e-mail account is set up yet.")
            return account
        account = EmailAccount.objects.filter(pk=account_id).first()
        if account is None:
            raise WarehouseItemBadRequestError(
                f"E-mail account {account_id} does not exist (anymore)."
            )
        return account

    @staticmethod
    def any_configured() -> bool:
        """At least one account is usable (the default one counts for templates)"""
        return any(account.is_configured for account in EmailAccount.objects.all())

    @classmethod
    def _apply(cls, account: EmailAccount, params: dict) -> None:
        for field in cls._FIELDS:
            value = params.get(field)
            if value is None:
                continue
            setattr(account, field, value.strip() if isinstance(value, str) else value)
        for field in ("from_email", "reply_to"):
            cls.assert_valid_address(getattr(account, field), blank_ok=True)
        if not account.name:
            raise WarehouseItemBadRequestError("The account needs a name.")
        duplicate = EmailAccount.objects.filter(name=account.name).exclude(
            pk=account.pk
        )
        if duplicate.exists():
            raise WarehouseItemBadRequestError(
                f"E-mail account '{account.name}' already exists."
            )

    @classmethod
    @transaction.atomic
    def create_account(cls, params: EmailAccountCreateSchema) -> EmailAccount:
        account = EmailAccount()
        cls._apply(account, params.model_dump())
        # the very first account is the default, there always is one
        account.is_default = params.is_default or not EmailAccount.objects.exists()
        if account.is_default:
            EmailAccount.objects.filter(is_default=True).update(is_default=False)
        account.save()
        return account

    @classmethod
    @transaction.atomic
    def update_account(
        cls, account_id: int, params: EmailAccountUpdateSchema
    ) -> EmailAccount:
        account = cls.get_account(account_id)
        cls._apply(account, params.model_dump())
        if params.is_default is False and account.is_default:
            raise WarehouseItemBadRequestError(
                "Pick another account as the default instead."
            )
        if params.is_default and not account.is_default:
            EmailAccount.objects.filter(is_default=True).update(is_default=False)
            account.is_default = True
        account.save()
        return account

    @classmethod
    @transaction.atomic
    def delete_account(cls, account_id: int) -> None:
        """
        Templates using the account fall back to the default one. The default
        account stays while another account or a template still relies on it.
        """
        account = cls.get_account(account_id)
        if account.is_default:
            if EmailAccount.objects.exclude(pk=account.pk).exists():
                raise WarehouseItemBadRequestError(
                    "The default account cannot be deleted - pick another default first."
                )
            if EmailTemplate.objects.filter(account=account).exists():
                raise WarehouseItemBadRequestError(
                    "The account is used by e-mail templates - change them first."
                )
        account.delete()

    # ------------------------------------------------------------------- sending

    def send(
        self,
        to: Sequence[str],
        subject: str,
        body: str = "",
        attachments: Sequence[EmailAttachment] = (),
        execution: EmailExecution = "queue",
        audit: dict | None = None,
        account_id: int | None = None,
        html: bool = False,
    ) -> EmailSendResultSchema:
        """
        Sends the mail (plain text, or an HTML `body` with an auto generated text
        alternative when `html`; plus optional attachments) with an e-mail account
        (blank = the default one).

        queue: returns once the task is queued (`job_id` to poll), errors of the
        delivery surface in the job. in_process: delivers right away and raises
        `EmailSendError` when the server refuses.

        `audit` (see `AuditService.encode_ref`) puts the sent mail (which documents,
        to whom) on the trail of a record once the server accepted it.

        """
        recipients = self.assert_can_send(to, attachments, account_id)
        account = self.resolve_account(account_id)

        if execution == "in_process":
            try:
                self._deliver(
                    recipients, subject, body, list(attachments), account, html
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
                        "account_id": account.pk,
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
        account_id: int | None = None,
    ) -> list[str]:
        """
        Everything `send` checks up front - lets callers fail before they change
        anything else. Returns the cleaned recipients.
        """
        recipients = self._clean_recipients(to)
        if sum(len(a.content) for a in attachments) > MAX_ATTACHMENTS_BYTES:
            raise WarehouseItemBadRequestError(
                f"Attachments exceed {MAX_ATTACHMENTS_BYTES // (1024 * 1024)} MB."
            )
        # fail fast instead of a failed job nobody watches
        self._assert_configured(self.resolve_account(account_id))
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
            self._deliver(
                payload["to"],
                payload["subject"],
                payload["body"],
                attachments,
                self._queued_account(payload.get("account_id")),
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

    def test_connection(self, account_id: int) -> None:
        """Opens (and closes) a connection - login included. Raises on any failure"""
        account = self.get_account(account_id)
        self._assert_configured(account)
        connection = self._connection(account)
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
        account: EmailAccount,
        html: bool = False,
    ) -> None:
        self._assert_configured(account)
        options: dict[str, Any] = {
            "subject": subject,
            "from_email": formataddr((account.from_name, account.from_email)),
            "to": list(to),
            "reply_to": [account.reply_to] if account.reply_to else None,
            "connection": self._connection(account),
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

    def _queued_account(self, account_id: int | None) -> EmailAccount:
        """The account of a queued job - it may be gone by the time the job runs"""
        try:
            return self.resolve_account(account_id)
        except WarehouseItemBadRequestError as exc:
            raise EmailSendError(str(exc)) from exc

    @staticmethod
    def _connection(settings: EmailAccount) -> BaseEmailBackend:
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
    def _assert_configured(account: EmailAccount) -> None:
        if not account.is_configured:
            raise EmailNotConfiguredError(
                f"Set the SMTP server and the sender address of '{account.name}' first."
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
