from __future__ import annotations

from django.http import HttpRequest
from ninja import File, Form, Router
from ninja.files import UploadedFile

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.email import (
    EmailExecution,
    EmailJobStatusResponse,
    EmailSendResponse,
    EmailSettingsUpdateSchema,
    GetEmailSettingsResponse,
)
from apps.warehouse.core.services.email import EmailAttachment, email_service
from apps.warehouse.core.transformation import email_settings_orm_to_schema

# server credentials + the ability to mail anybody - superusers only
routes = Router(tags=["email-settings"], auth=superuser_auth)


@routes.get("", response={200: GetEmailSettingsResponse})
def get_email_settings(request: HttpRequest):
    return GetEmailSettingsResponse(
        data=email_settings_orm_to_schema(email_service.get_settings())
    )


@routes.put("", response={200: GetEmailSettingsResponse})
def update_email_settings(request: HttpRequest, body: EmailSettingsUpdateSchema):
    return GetEmailSettingsResponse(
        data=email_settings_orm_to_schema(email_service.update_settings(body))
    )


@routes.post("/test-connection", response={200: EmptyResponse})
def test_email_connection(request: HttpRequest):
    """Connects + logs in to the saved server, sends nothing"""
    email_service.test_connection()
    return EmptyResponse()


@routes.post("/test-send", response={200: EmailSendResponse})
def test_email_send(
    request: HttpRequest,
    to: list[str] = Form(...),
    subject: str = Form(...),
    body: str = Form(""),
    execution: EmailExecution = Form("queue"),
    files: list[UploadedFile] = File([]),
):
    """
    Sends an arbitrary e-mail using the saved configuration. `queue` goes through
    Celery (poll `/jobs/{job_id}`), `in_process` sends right in this request.
    """
    return EmailSendResponse(
        data=email_service.send(
            to=to,
            subject=subject,
            body=body,
            attachments=[
                EmailAttachment(
                    filename=file.name or "attachment",
                    content=file.read(),
                    mimetype=file.content_type,
                )
                for file in files
            ],
            execution=execution,
        )
    )


@routes.get("/jobs/{job_id}", response={200: EmailJobStatusResponse})
def get_email_job(request: HttpRequest, job_id: str):
    return EmailJobStatusResponse(data=email_service.get_job_status(job_id))
