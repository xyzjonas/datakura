from __future__ import annotations

from django.http import HttpRequest
from ninja import Router

from apps.warehouse.core.schemas.pdf_jobs import (
    PdfJobStartedResponse,
    PdfJobStartSchema,
    PdfJobStatusResponse,
)
from apps.warehouse.core.services.pdf_jobs import pdf_job_service

routes = Router(tags=["pdf-jobs"])


@routes.post("", response={202: PdfJobStartedResponse})
def start_pdf_job(request: HttpRequest, body: PdfJobStartSchema):
    """
    Queues the rendering of a document to a PDF. Poll `GET /{job_id}` - on success it
    holds the (media) `url` of the file.
    """
    return 202, PdfJobStartedResponse(
        data=pdf_job_service.start(body, request.user)  # type: ignore[arg-type]
    )


@routes.get("/{job_id}", response={200: PdfJobStatusResponse})
def get_pdf_job(request: HttpRequest, job_id: str):
    return PdfJobStatusResponse(data=pdf_job_service.get_status(job_id))
