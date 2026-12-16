"""Printing + e-mail leave a trail on the record they were done for"""

from unittest.mock import patch

import pytest
from django.core import mail

from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.exceptions import EmailSendError
from apps.warehouse.core.services.email import EmailAttachment, email_service
from apps.warehouse.core.services.printing.backends import DocumentJob
from apps.warehouse.core.services.printing.service import (
    PRINT_MAX_RETRIES,
    encode_job,
    printing_service,
)
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.tasks import print_job
from apps.warehouse.tests.factories.order import InvoiceFactory
from apps.warehouse.tests.factories.printer import DocumentPrinterFactory
from apps.warehouse.tests.factories.settings import EmailAccountFactory

RAW_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"
RENDER = (
    "apps.warehouse.core.services.document_templates."
    "document_template_service.render_record_pdf"
)
OPTIONS = {"copies": 1, "duplex": False, "pjl": False}


@pytest.fixture
def invoice(db):
    return InvoiceFactory()


@pytest.fixture
def printer(db):
    return DocumentPrinterFactory()


def trail(record) -> list[AuditLog]:
    return list(AuditLog.objects.for_object(record).order_by("pk"))


def run_task(printer, audit, **kwargs):
    return print_job(
        printer.code, encode_job(DocumentJob(b"%PDF", name="INV-1")), OPTIONS, audit
    )


# ---------------------------------------------------------------------- printing


def test_print_sent_is_audited(invoice, printer, user):
    audit = audit_service.encode_ref(invoice, user)
    with patch(RAW_SEND):
        run_task(printer, audit)

    (entry,) = trail(invoice)
    assert entry.action == AuditAction.OTHER
    assert entry.user == user
    assert entry.changes == {"document": "INV-1", "printer": printer.code, "attempt": 1}
    assert "odeslán" in (entry.reason or "")


def test_print_without_audit_ref_writes_nothing(invoice, printer):
    with patch(RAW_SEND):
        run_task(printer, None)
    assert AuditLog.objects.count() == 0


@pytest.mark.parametrize("error", [ConnectionError, TimeoutError])
def test_transient_error_is_retried_and_audited(invoice, printer, error):
    audit = audit_service.encode_ref(invoice)
    with (
        patch(RAW_SEND, side_effect=error("down")),
        patch.object(
            print_job, "retry", side_effect=RuntimeError("retry-called")
        ) as retry,
    ):
        with pytest.raises(RuntimeError, match="retry-called"):
            run_task(printer, audit)

    retry.assert_called_once()
    assert retry.call_args.kwargs["countdown"] > 0
    (entry,) = trail(invoice)
    assert entry.action == AuditAction.OTHER  # not final yet
    assert "opakován" in (entry.reason or "")
    assert entry.changes["attempt"] == 1
    assert entry.changes["error"].startswith(error.__name__)
    assert entry.user is None


def test_retries_exhausted_is_failed(invoice, printer):
    audit = audit_service.encode_ref(invoice)
    with patch(RAW_SEND, side_effect=ConnectionError("down")):
        task = print_job
        task.push_request(retries=PRINT_MAX_RETRIES)
        try:
            with pytest.raises(ConnectionError):
                run_task(printer, audit)
        finally:
            task.pop_request()

    (entry,) = trail(invoice)
    assert entry.action == AuditAction.ERROR
    assert "selhal" in (entry.reason or "")
    assert entry.changes["attempt"] == PRINT_MAX_RETRIES + 1


def test_permanent_error_fails_without_retry(invoice, printer):
    audit = audit_service.encode_ref(invoice)
    with (
        patch(RAW_SEND, side_effect=ValueError("bad input")),
        patch.object(print_job, "retry") as retry,
    ):
        with pytest.raises(ValueError):
            run_task(printer, audit)

    retry.assert_not_called()
    (entry,) = trail(invoice)
    assert entry.action == AuditAction.ERROR
    assert "selhal" in (entry.reason or "")


def test_in_process_print_is_audited(invoice, printer, user):
    audit = audit_service.encode_ref(invoice, user)
    with patch(RAW_SEND):
        printing_service.submit(
            printer, DocumentJob(b"%PDF", "INV-1"), run_async=False, audit=audit
        )
    with patch(RAW_SEND, side_effect=ConnectionError("down")), pytest.raises(Exception):
        printing_service.submit(
            printer, DocumentJob(b"%PDF", "INV-1"), run_async=False, audit=audit
        )

    sent, failed = trail(invoice)
    assert sent.action == AuditAction.OTHER
    assert "odeslán" in (sent.reason or "")
    assert failed.action == AuditAction.ERROR
    assert "selhal" in (failed.reason or "")


@pytest.mark.parametrize("error", [ValueError, ConnectionError, TimeoutError])
def test_in_process_print_failure_is_error(invoice, printer, error):
    with patch(RAW_SEND, side_effect=error("nope")), pytest.raises(Exception):
        printing_service.submit(
            printer,
            DocumentJob(b"%PDF", "INV-1"),
            run_async=False,
            audit=audit_service.encode_ref(invoice),
        )

    (entry,) = trail(invoice)
    assert entry.action == AuditAction.ERROR
    assert entry.changes["error"] == "nope"


def test_print_record_queues_with_audit_ref(invoice, printer, user):
    with (
        patch(RENDER, return_value=b"%PDF"),
        patch("apps.warehouse.tasks.print_job.delay") as delay,
    ):
        delay.return_value.id = "j"
        printing_service.print_record(
            user, "outbound_invoice", invoice.code, printer_code=printer.code
        )

    audit = delay.call_args.args[3]
    assert audit == audit_service.encode_ref(invoice, user)


def test_test_page_is_not_audited(printer):
    with patch(RAW_SEND):
        printing_service.print_test_page(printer.code)
    assert AuditLog.objects.count() == 0


def test_print_audit_of_deleted_record_does_not_break_print(invoice, printer):
    audit = audit_service.encode_ref(invoice)
    invoice.delete()
    with patch(RAW_SEND) as send:
        run_task(printer, audit)
    send.assert_called_once()
    assert AuditLog.objects.count() == 0


# ------------------------------------------------------------------------- email


@pytest.fixture
def mail_settings(db):
    return EmailAccountFactory(default=True)


PDF = EmailAttachment("INV-1.pdf", b"%PDF")


@pytest.mark.parametrize("execution", ["in_process", "queue"])
def test_email_sent_is_audited(invoice, mail_settings, user, execution, celery_inline):
    email_service.send(
        ["a@example.com", "b@example.com"],
        "Invoice",
        attachments=[PDF],
        execution=execution,
        audit=audit_service.encode_ref(invoice, user),
    )

    assert len(mail.outbox) == 1
    (entry,) = trail(invoice)
    assert entry.user == user
    assert entry.changes == {
        "document": "INV-1.pdf",
        "to": ["a@example.com", "b@example.com"],
        "subject": "Invoice",
    }
    assert "a@example.com, b@example.com" in (entry.reason or "")


def test_email_without_attachment_names_subject(invoice, mail_settings, celery_inline):
    email_service.send(
        ["a@example.com"],
        "Hello",
        execution="in_process",
        audit=audit_service.encode_ref(invoice),
    )
    assert trail(invoice)[0].changes["document"] == "Hello"


def test_email_without_audit_ref_writes_nothing(mail_settings, celery_inline):
    email_service.send(["a@example.com"], "Test", attachments=[PDF])
    assert AuditLog.objects.count() == 0


def test_failed_email_is_not_audited_as_sent(
    invoice, mail_settings, celery_inline, monkeypatch
):
    def boom(self, *args, **kwargs):
        raise OSError("smtp down")

    monkeypatch.setattr("django.core.mail.message.EmailMessage.send", boom)
    result = email_service.send(
        ["a@example.com"],
        "Invoice",
        attachments=[PDF],
        audit=audit_service.encode_ref(invoice),
    )

    assert email_service.get_job_status(result.job_id or "").state == "failed"
    (entry,) = trail(invoice)
    assert entry.action == AuditAction.ERROR  # a failure, not a "sent" entry
    assert "selhalo" in (entry.reason or "")


@pytest.fixture
def smtp_down(monkeypatch):
    def boom(self, *args, **kwargs):
        raise OSError("smtp down")

    monkeypatch.setattr("django.core.mail.message.EmailMessage.send", boom)


@pytest.mark.parametrize("execution", ["in_process", "queue"])
def test_email_failure_is_audited_as_error(
    invoice, mail_settings, user, smtp_down, execution, celery_inline
):
    audit = audit_service.encode_ref(invoice, user)
    kwargs = dict(attachments=[PDF], execution=execution, audit=audit)
    if execution == "in_process":
        with pytest.raises(EmailSendError):
            email_service.send(["a@example.com", "b@example.com"], "Invoice", **kwargs)
    else:
        email_service.send(["a@example.com", "b@example.com"], "Invoice", **kwargs)

    (entry,) = trail(invoice)
    assert entry.action == AuditAction.ERROR
    assert entry.user == user
    assert entry.changes == {
        "document": "INV-1.pdf",
        "to": ["a@example.com", "b@example.com"],
        "subject": "Invoice",
        "error": "OSError: smtp down",
    }
    assert "a@example.com, b@example.com" in (entry.reason or "")
    assert "smtp down" in (entry.reason or "")


@pytest.mark.parametrize("execution", ["in_process", "queue"])
def test_email_failure_without_audit_ref_writes_nothing(
    mail_settings, smtp_down, execution, celery_inline
):
    if execution == "in_process":
        with pytest.raises(EmailSendError):
            email_service.send(["a@example.com"], "T", execution=execution)
    else:
        email_service.send(["a@example.com"], "T", execution=execution)
    assert AuditLog.objects.count() == 0


def test_email_failure_on_deleted_record_does_not_crash(
    invoice, mail_settings, smtp_down, celery_inline
):
    audit = audit_service.encode_ref(invoice)
    invoice.delete()
    result = email_service.send(["a@example.com"], "T", audit=audit)
    assert email_service.get_job_status(result.job_id or "").state == "failed"
    assert AuditLog.objects.count() == 0
