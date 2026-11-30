from __future__ import annotations

from typing import Literal

from ninja import Schema
from pydantic import Field

from apps.warehouse.core.schemas.base import BaseSchema, Response
from apps.warehouse.models.settings import EmailSecurity

# where the sending runs: Celery worker (default) or right in the web process
EmailExecution = Literal["queue", "in_process"]


class EmailSettingsSchema(BaseSchema):
    host: str
    port: int
    username: str
    # the password itself never leaves the server
    has_password: bool
    security: EmailSecurity
    timeout: int
    from_email: str
    from_name: str
    reply_to: str
    is_configured: bool


class EmailSettingsUpdateSchema(Schema):
    # every field is optional - None = keep the current value
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=255)  # "" = remove it
    security: EmailSecurity | None = None
    timeout: int | None = Field(default=None, ge=1, le=300)
    from_email: str | None = Field(default=None, max_length=254)
    from_name: str | None = Field(default=None, max_length=255)
    reply_to: str | None = Field(default=None, max_length=254)


class EmailTestSendSchema(Schema):
    to: list[str] = Field(min_length=1, max_length=20)
    subject: str = Field(max_length=255)
    body: str = ""
    execution: EmailExecution = "queue"


class EmailSendResultSchema(Schema):
    execution: EmailExecution
    # queue: poll the job; in-process: None (the mail has been handed to the server)
    job_id: str | None = None


class EmailJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    error: str | None = None


class GetEmailSettingsResponse(Response[EmailSettingsSchema]): ...


class EmailSendResponse(Response[EmailSendResultSchema]): ...


class EmailJobStatusResponse(Response[EmailJobStatusSchema]): ...
