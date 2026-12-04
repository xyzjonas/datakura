from __future__ import annotations

import base64
from typing import Any

from celery.result import AsyncResult
from django.contrib.auth.models import User
from django.utils import timezone
from pydantic import ValidationError

from apps.warehouse.core.audit_messages import AuditMessages, LocalizedAuditMessage
from apps.warehouse.core.exceptions import ApiBaseException, NotFoundException
from apps.warehouse.core.schemas.printer import (
    PrintJobResultSchema,
    PrintJobStatusSchema,
    PrintOptionsSchema,
)
from apps.warehouse.core.services.printing.backends import (
    JOB_PRINTER_TYPE,
    BarcodeJob,
    DocumentJob,
    PrintJob,
    ZplJob,
    get_backend,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.printing.test_page import build_test_pdf
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.printer import (
    Printer,
    PrinterStatus,
    PrinterType,
    UserAppSettings,
)

DEFAULT_FIELD = {
    PrinterType.ZEBRA: "default_barcode_printer",
    PrinterType.DOCUMENT: "default_document_printer",
}
TYPE_LABEL = {PrinterType.ZEBRA: "barcode", PrinterType.DOCUMENT: "document"}

_JOB_STATES = {
    "PENDING": "pending",
    "RECEIVED": "pending",
    "STARTED": "started",
    "RETRY": "started",
    "SUCCESS": "success",
    "FAILURE": "failure",
    "REVOKED": "failure",
}


PRINT_MAX_RETRIES = 3
PRINT_RETRY_DELAY = 30  # seconds, multiplied by the attempt number
# worth another go - bad input (ValueError) would fail the same way again
RETRYABLE_ERRORS = (ConnectionError, TimeoutError)


def log_print_event(
    audit: dict[str, Any] | None,
    message: LocalizedAuditMessage,
    printer_code: str,
    job: PrintJob,
    attempt: int = 1,
    error: str = "",
) -> None:
    """Audit trail entry of a print of a record (`audit` None => not audited)"""
    if not audit:
        return
    params = {
        "document": job.barcode if isinstance(job, BarcodeJob) else job.name,
        "printer": printer_code,
        "attempt": attempt,
        "error": error,
    }
    audit_service.add_entry_for_ref(
        audit,
        AuditAction.ERROR
        if message is AuditMessages.PRINT_FAILED
        else AuditAction.OTHER,
        changes={k: v for k, v in params.items() if v not in ("", None)},
        reason=message.CS.format(**params),
    )


def run_print_task(
    task: Any,
    printer_code: str,
    job: dict[str, Any],
    options: dict[str, Any],
    audit: dict[str, Any] | None = None,
) -> None:
    """Body of the Celery print task: delivery + audit trail + retry of transient errors"""
    decoded = decode_job(job)
    attempt = task.request.retries + 1
    try:
        execute_job(printer_code, decoded, options)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, RETRYABLE_ERRORS) and attempt <= task.max_retries:
            log_print_event(
                audit,
                AuditMessages.PRINT_RETRIED,
                printer_code,
                decoded,
                attempt,
                error,
            )
            raise task.retry(exc=exc, countdown=PRINT_RETRY_DELAY * attempt)
        log_print_event(
            audit, AuditMessages.PRINT_FAILED, printer_code, decoded, attempt, error
        )
        raise
    log_print_event(audit, AuditMessages.PRINT_SENT, printer_code, decoded, attempt)


def encode_job(job: PrintJob) -> dict[str, Any]:
    """JSON friendly form of a job (it travels through the Celery broker)"""
    if isinstance(job, BarcodeJob):
        return {"type": "barcode", "barcode": job.barcode, "text": job.text}
    if isinstance(job, ZplJob):
        return {"type": "zpl", "zpl": job.zpl, "name": job.name}
    return {
        "type": "document",
        "name": job.name,
        "content": base64.b64encode(job.content).decode("ascii"),
    }


def decode_job(data: dict[str, Any]) -> PrintJob:
    if data["type"] == "barcode":
        return BarcodeJob(barcode=data["barcode"], text=data.get("text", ""))
    if data["type"] == "zpl":
        return ZplJob(zpl=data["zpl"], name=data.get("name", "label"))
    return DocumentJob(
        content=base64.b64decode(data["content"]), name=data.get("name", "document")
    )


def resolve_options(
    printer: Printer, overrides: PrintOptionsSchema | None = None
) -> dict[str, Any]:
    """Built-in defaults < printer defaults < per-job options, validated for the type"""
    model = get_backend(printer.printer_type).options_model
    merged = {**(printer.defaults or {})}
    if overrides:
        merged.update(overrides.model_dump(exclude_none=True))
    relevant = {k: v for k, v in merged.items() if k in model.model_fields}
    try:
        return model.model_validate(relevant).model_dump()
    except ValidationError as exc:
        first = exc.errors()[0]
        raise ApiBaseException(
            f"Invalid print option '{first['loc'][0]}': {first['msg']}",
            http_status=400,
        ) from exc


def execute_job(printer_code: str, job: PrintJob, options: dict[str, Any]) -> None:
    """
    Delivers the job to the printer, in this very process (the Celery task body, and
    the synchronous path used by tests). Raises ValueError / ConnectionError /
    TimeoutError.
    """
    printer = Printer.objects.get(code=printer_code)
    backend = get_backend(printer.printer_type)
    backend.send(printer, job, backend.options_model.model_validate(options))


class PrintingService:
    @staticmethod
    def resolve_printer(
        user: User, printer_type: str, printer_code: str | None
    ) -> Printer:
        if printer_code:
            try:
                printer = Printer.objects.get(code=printer_code)
            except Printer.DoesNotExist:
                raise NotFoundException(f"Printer '{printer_code}' not found")
            if printer.printer_type != printer_type:
                raise ApiBaseException(
                    f"Printer '{printer.code}' cannot print "
                    f"{TYPE_LABEL[PrinterType(printer_type)]} jobs",
                    http_status=400,
                )
            return printer

        field = DEFAULT_FIELD[PrinterType(printer_type)]
        settings_obj = (
            UserAppSettings.objects.select_related(field).filter(user=user).first()
        )
        default: Printer | None = (
            getattr(settings_obj, field, None) if settings_obj else None
        )
        if default is None:
            raise ApiBaseException(
                "No printer specified and no default "
                f"{TYPE_LABEL[PrinterType(printer_type)]} printer set for user",
                http_status=400,
            )
        return default

    def submit(
        self,
        printer: Printer,
        job: PrintJob,
        overrides: PrintOptionsSchema | None = None,
        *,
        run_async: bool = True,
        audit: dict[str, Any] | None = None,
    ) -> PrintJobResultSchema:
        """
        Sends the job to the printer. Asynchronous (Celery task) by default,
        `run_async=False` prints in-process and reports failures as API errors.
        `audit` (see `AuditService.encode_ref`) puts the print on a record's trail.
        """
        if printer.printer_type != JOB_PRINTER_TYPE[type(job)]:
            raise ApiBaseException(
                f"Printer '{printer.code}' cannot print this kind of job",
                http_status=400,
            )
        if not printer.ip:
            raise ApiBaseException(
                f"Printer '{printer.code}' has no IP address configured",
                http_status=400,
            )
        options = resolve_options(printer, overrides)
        result = PrintJobResultSchema(
            printer_code=printer.code, copies=options["copies"]
        )

        if run_async:
            from apps.warehouse.tasks import print_job

            task = print_job.delay(printer.code, encode_job(job), options, audit)
            result.queued = True
            result.job_id = task.id
            return result

        try:
            execute_job(printer.code, job, options)
        except ValueError as exc:
            log_print_event(
                audit, AuditMessages.PRINT_FAILED, printer.code, job, error=str(exc)
            )
            raise ApiBaseException(str(exc), http_status=400)
        except (ConnectionError, TimeoutError) as exc:
            log_print_event(
                audit, AuditMessages.PRINT_FAILED, printer.code, job, error=str(exc)
            )
            raise ApiBaseException(str(exc), http_status=502)
        log_print_event(audit, AuditMessages.PRINT_SENT, printer.code, job)
        return result

    def print_barcode(
        self,
        user: User,
        barcode: str,
        text: str = "",
        printer_code: str | None = None,
        options: PrintOptionsSchema | None = None,
        *,
        run_async: bool = True,
        gate: str | None = None,
        record_code: str | None = None,
        item_id: int | None = None,
    ) -> PrintJobResultSchema:
        if gate is not None or record_code is not None or item_id is not None:
            # imported here: the label service itself prints through this module
            from apps.warehouse.core.services.label_templates import (
                label_template_service,
            )

            return label_template_service.print_at_gate(
                user,
                gate,
                record_code,
                item_id,
                printer_code=printer_code,
                options=options,
                run_async=run_async,
            )
        if not barcode:
            raise ApiBaseException("Barcode cannot be empty", http_status=400)
        printer = self.resolve_printer(user, PrinterType.ZEBRA, printer_code)
        return self.submit(
            printer, BarcodeJob(barcode, text), options, run_async=run_async
        )

    def print_document(
        self,
        user: User,
        content: bytes,
        name: str = "document",
        printer_code: str | None = None,
        options: PrintOptionsSchema | None = None,
        *,
        run_async: bool = True,
    ) -> PrintJobResultSchema:
        if not content:
            raise ApiBaseException("Document cannot be empty", http_status=400)
        printer = self.resolve_printer(user, PrinterType.DOCUMENT, printer_code)
        return self.submit(
            printer, DocumentJob(content, name), options, run_async=run_async
        )

    def print_record(
        self,
        user: User,
        target: str,
        record_code: str,
        printer_code: str | None = None,
        options: PrintOptionsSchema | None = None,
        *,
        run_async: bool = True,
    ) -> PrintJobResultSchema:
        """Renders a record (order, invoice...) with its configured template and prints it"""
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        # resolve first - no point in rendering when there is nowhere to print
        printer = self.resolve_printer(user, PrinterType.DOCUMENT, printer_code)
        document_target = DocumentTarget(target)
        record = document_template_service.get_record(document_target, record_code)
        pdf = document_template_service.render_record_pdf(document_target, record_code)
        return self.submit(
            printer,
            DocumentJob(pdf, name=record_code),
            options,
            run_async=run_async,
            audit=audit_service.encode_ref(record, user),
        )

    def print_test_page(
        self, printer_code: str, *, run_async: bool = False
    ) -> PrintJobResultSchema:
        """Debug print with the printer's own defaults (sync by default - the user waits)"""
        try:
            printer = Printer.objects.get(code=printer_code)
        except Printer.DoesNotExist:
            raise NotFoundException(f"Printer '{printer_code}' not found")
        job: PrintJob
        if printer.printer_type == PrinterType.ZEBRA:
            job = BarcodeJob(barcode="DATAKURA-TEST", text=f"Test: {printer.code}")
        else:
            job = DocumentJob(
                build_test_pdf(
                    [
                        "Datakura - test page",
                        f"Printer: {printer.code}",
                        printer.ip or "",
                    ]
                ),
                name="test-page",
            )
        return self.submit(printer, job, run_async=run_async)

    @staticmethod
    def job_status(job_id: str) -> PrintJobStatusSchema:
        res = AsyncResult(job_id)
        state = _JOB_STATES.get(res.state, "pending")
        error = str(res.result) if state == "failure" and res.result else None
        return PrintJobStatusSchema(job_id=job_id, state=state, error=error)  # type: ignore[arg-type]

    @staticmethod
    def ping(printer: Printer) -> Printer:
        """Connectivity check, the outcome is stored on the printer"""
        backend = get_backend(printer.printer_type)
        error = ""
        try:
            backend.ping(printer)
        except (ConnectionError, TimeoutError) as exc:
            error = str(exc)[:255]
        printer.status = PrinterStatus.OFFLINE if error else PrinterStatus.ONLINE
        printer.status_error = error
        printer.status_checked_at = timezone.now()
        printer.save(update_fields=["status", "status_error", "status_checked_at"])
        return printer

    def check_all(self) -> dict[str, int]:
        """The periodic availability scan of every configured printer"""
        online = offline = 0
        for printer in Printer.objects.all():
            if self.ping(printer).status == PrinterStatus.ONLINE:
                online += 1
            else:
                offline += 1
        return {"online": online, "offline": offline}


printing_service = PrintingService()
