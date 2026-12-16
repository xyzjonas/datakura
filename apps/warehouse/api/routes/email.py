from __future__ import annotations

from django.http import HttpRequest
from ninja import File, Form, Router
from ninja.security import django_auth
from ninja.files import UploadedFile

from apps.warehouse.core.auth import superuser_auth
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.email import (
    EmailAccountCreateSchema,
    EmailAccountUpdateSchema,
    EmailExecution,
    EmailJobStatusResponse,
    EmailSendResponse,
    GetEmailAccountOptionsResponse,
    GetEmailAccountResponse,
    GetEmailAccountsResponse,
)
from apps.warehouse.core.services.email import EmailAttachment, email_service
from apps.warehouse.core.transformation import (
    email_account_orm_to_option,
    email_account_orm_to_schema,
)

# server credentials + the ability to mail anybody - superusers only
routes = Router(tags=["email-accounts"], auth=superuser_auth)


@routes.get("", response={200: GetEmailAccountsResponse})
def get_email_accounts(request: HttpRequest):
    return GetEmailAccountsResponse(
        data=[email_account_orm_to_schema(a) for a in email_service.list_accounts()]
    )


# for the dropdowns of the send dialogs - no secrets, any signed in user
@routes.get(
    "/options",
    response={200: GetEmailAccountOptionsResponse},
    auth=django_auth,
)
def get_email_account_options(request: HttpRequest):
    return GetEmailAccountOptionsResponse(
        data=[email_account_orm_to_option(a) for a in email_service.list_accounts()]
    )


@routes.post("", response={200: GetEmailAccountResponse})
def create_email_account(request: HttpRequest, body: EmailAccountCreateSchema):
    return GetEmailAccountResponse(
        data=email_account_orm_to_schema(email_service.create_account(body))
    )


@routes.put("/{int:account_id}", response={200: GetEmailAccountResponse})
def update_email_account(
    request: HttpRequest, account_id: int, body: EmailAccountUpdateSchema
):
    return GetEmailAccountResponse(
        data=email_account_orm_to_schema(email_service.update_account(account_id, body))
    )


@routes.delete("/{int:account_id}", response={200: EmptyResponse})
def delete_email_account(request: HttpRequest, account_id: int):
    email_service.delete_account(account_id)
    return EmptyResponse()


@routes.post("/{int:account_id}/test-connection", response={200: EmptyResponse})
def test_email_connection(request: HttpRequest, account_id: int):
    """Connects + logs in to the saved server of the account, sends nothing"""
    email_service.test_connection(account_id)
    return EmptyResponse()


@routes.post("/test-send", response={200: EmailSendResponse})
def test_email_send(
    request: HttpRequest,
    to: list[str] = Form(...),
    subject: str = Form(...),
    body: str = Form(""),
    execution: EmailExecution = Form("queue"),
    account_id: int | None = Form(None),
    files: list[UploadedFile] = File([]),
):
    """
    Sends an arbitrary e-mail with the given account (blank = the default). `queue` goes through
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
            account_id=account_id,
        )
    )


@routes.get("/jobs/{job_id}", response={200: EmailJobStatusResponse})
def get_email_job(request: HttpRequest, job_id: str):
    return EmailJobStatusResponse(data=email_service.get_job_status(job_id))
