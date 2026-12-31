"""PDF rendering outside of the request: a Celery task writes the file to the media
folder, the API only starts the job and reports its state (cf. `norm_backfill_jobs`)"""

import time
import uuid
from pathlib import Path
from typing import Any

from celery.exceptions import SoftTimeLimitExceeded
from celery.result import AsyncResult
from django.conf import settings
from loguru import logger

from django.contrib.auth.models import User

from apps.warehouse.core.exceptions import (
    ForbiddenException,
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.schemas.pdf_jobs import (
    PdfJobKind,
    PdfJobStartedSchema,
    PdfJobStartSchema,
    PdfJobStatusSchema,
)
from apps.warehouse.models.document_template import DocumentTarget

PDF_DIR = "rendered-pdfs"
PDF_MAX_AGE_SECONDS = 24 * 60 * 60
PDF_SOFT_TIME_LIMIT = 120
PDF_TIME_LIMIT = 150
_RUNNING_STATES = {"STARTED", "RETRY"}


def _require(value: Any, name: str, kind: PdfJobKind):
    if value is None:
        raise WarehouseItemBadRequestError(f"'{name}' is required for '{kind}' jobs")
    return value


class PdfJobService:
    # ------------------------------------------------------------ rendering (worker)

    @staticmethod
    def _credit_note_target(direction) -> DocumentTarget:
        from apps.warehouse.core.services.credit_notes import _kind

        return _kind(direction).target

    def validate(self, params: PdfJobStartSchema) -> None:
        """Fail fast (404 / 400) in the request, before anything is queued"""
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        kind = params.kind
        if kind == PdfJobKind.DOCUMENT_TEMPLATE:
            target = _require(params.target, "target", kind)
            document_template_service.get_record(target, params.record_code)
        elif kind == PdfJobKind.INVOICE:
            document_template_service.get_record(
                DocumentTarget.OUTBOUND_INVOICE, params.record_code
            )
        elif kind == PdfJobKind.CREDIT_NOTE:
            direction = _require(params.direction, "direction", kind)
            document_template_service.get_record(
                self._credit_note_target(direction), params.record_code
            )
        elif kind == PdfJobKind.GATE_EMAIL:
            from apps.warehouse.core.services.gate_emails import gate_email_service

            gate_email_service.check_document(
                _require(params.gate, "gate", kind), params.record_code
            )
        elif kind == PdfJobKind.INBOUND_ORDER:
            from apps.warehouse.models.orders import InboundOrder

            if not InboundOrder.objects.filter(code=params.record_code).exists():
                raise NotFoundException(f"Order '{params.record_code}' not found")

    def render(self, params: PdfJobStartSchema) -> bytes:
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        code = params.record_code
        match params.kind:
            case PdfJobKind.DOCUMENT_TEMPLATE:
                return document_template_service.render_record_pdf(
                    _require(params.target, "target", params.kind),
                    code,
                    params.layout,
                )
            case PdfJobKind.INVOICE:
                return document_template_service.render_record_pdf(
                    DocumentTarget.OUTBOUND_INVOICE, code
                )
            case PdfJobKind.CREDIT_NOTE:
                direction = _require(params.direction, "direction", params.kind)
                return document_template_service.render_record_pdf(
                    self._credit_note_target(direction), code
                )
            case PdfJobKind.GATE_EMAIL:
                from apps.warehouse.core.services.gate_emails import gate_email_service

                return gate_email_service.get_document(
                    _require(params.gate, "gate", params.kind), code
                )
            case PdfJobKind.INBOUND_ORDER:
                from apps.warehouse.core.services.orders import OrdersService

                return OrdersService.get_pdf(code)
        raise WarehouseItemBadRequestError(f"Unknown PDF job kind '{params.kind}'")

    def render_to_file(self, params: dict[str, Any]) -> str:
        """Task body: renders and stores the PDF, returns its path relative to MEDIA_ROOT"""
        job = PdfJobStartSchema(**params)
        label = f"{job.kind} {job.record_code}"
        try:
            pdf = self.render(job)
        except SoftTimeLimitExceeded:
            logger.error("PDF job '{}' exceeded the time limit", label)
            raise
        directory = Path(settings.MEDIA_ROOT) / PDF_DIR
        directory.mkdir(parents=True, exist_ok=True)
        relative = f"{PDF_DIR}/{uuid.uuid4()}.pdf"
        (Path(settings.MEDIA_ROOT) / relative).write_bytes(pdf)
        return relative

    # -------------------------------------------------------------- API facing part

    def start(self, params: PdfJobStartSchema, user: User) -> PdfJobStartedSchema:
        from apps.warehouse.tasks import render_pdf

        # same audience as the former binary endpoints: only the e-mail attachment
        # preview was open to regular users
        if params.kind != PdfJobKind.GATE_EMAIL and not (
            user.is_superuser or user.is_staff
        ):
            raise ForbiddenException("Admin permissions required")
        self.validate(params)
        self.cleanup()  # cheap, keeps the folder small even without the beat task
        job_id = str(uuid.uuid4())
        payload = params.model_dump(mode="json")
        render_pdf.apply_async(args=[payload], task_id=job_id)
        logger.info(
            "PDF job {} ({} {}) queued", job_id, params.kind, params.record_code
        )
        return PdfJobStartedSchema(job_id=job_id)

    def get_status(self, job_id: str) -> PdfJobStatusSchema:
        try:
            job_id = str(uuid.UUID(job_id))
        except ValueError:
            raise NotFoundException(f"PDF job '{job_id}' not found") from None

        task = AsyncResult(job_id)
        state = task.state
        if state in _RUNNING_STATES:
            return PdfJobStatusSchema(job_id=job_id, state="running")
        if state == "SUCCESS":
            path = str(task.result)
            return PdfJobStatusSchema(
                job_id=job_id,
                state="succeeded",
                url=f"{settings.MEDIA_URL}{path}",
                filename=Path(path).name,
            )
        if state in ("FAILURE", "REVOKED"):
            logger.error("PDF job {} failed: {!r}", job_id, task.result)
            return PdfJobStatusSchema(
                job_id=job_id, state="failed", error=self._error_message(task.result)
            )
        # Celery reports unknown ids as PENDING, too
        return PdfJobStatusSchema(job_id=job_id, state="pending")

    @staticmethod
    def _error_message(result: Any) -> str:
        if isinstance(result, SoftTimeLimitExceeded):
            return "PDF rendering took too long and was stopped."
        return f"PDF rendering failed: {result}"

    # ------------------------------------------------------------------ in-process

    def render_and_wait(self, params: PdfJobStartSchema, timeout: int = PDF_TIME_LIMIT):
        """Renders in a worker, blocks for the bytes - for the flows (e-mail sending)
        that need the PDF itself. A stuck render is killed by the task limits."""
        from apps.warehouse.tasks import render_pdf

        result = render_pdf.apply_async(args=[params.model_dump(mode="json")])
        relative = result.get(timeout=timeout)
        path = Path(settings.MEDIA_ROOT) / relative
        try:
            return path.read_bytes()
        finally:
            path.unlink(missing_ok=True)

    # --------------------------------------------------------------------- cleanup

    def cleanup(self, max_age: int = PDF_MAX_AGE_SECONDS) -> int:
        """Deletes rendered PDFs older than `max_age` seconds, returns their count"""
        directory = Path(settings.MEDIA_ROOT) / PDF_DIR
        if not directory.is_dir():
            return 0
        limit = time.time() - max_age
        removed = 0
        for file in directory.glob("*.pdf"):
            try:
                if file.stat().st_mtime < limit:
                    file.unlink()
                    removed += 1
            except FileNotFoundError:
                continue
        if removed:
            logger.info("Removed {} stale rendered PDFs", removed)
        return removed


pdf_job_service = PdfJobService()
