from __future__ import annotations

from typing import Literal

from ninja import Schema
from pydantic import Field

from apps.warehouse.core.schemas.base import BaseSchema, Response
from apps.warehouse.models.settings import EmailSecurity

# where the sending runs: Celery worker (default) or right in the web process
EmailExecution = Literal["queue", "in_process"]


class EmailAccountSchema(BaseSchema):
    id: int
    name: str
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
    is_default: bool
    is_configured: bool


class EmailAccountOptionSchema(Schema):
    """What a dropdown needs (no server details), for every signed in user"""

    id: int
    name: str
    from_email: str
    from_name: str
    is_default: bool
    is_configured: bool


class EmailAccountCreateSchema(Schema):
    name: str = Field(min_length=1, max_length=255)
    host: str = Field(default="", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = Field(default="", max_length=255)
    password: str = Field(default="", max_length=255)
    security: EmailSecurity = EmailSecurity.STARTTLS
    timeout: int = Field(default=30, ge=1, le=300)
    from_email: str = Field(default="", max_length=254)
    from_name: str = Field(default="", max_length=255)
    reply_to: str = Field(default="", max_length=254)
    # the very first account is always the default
    is_default: bool = False


class EmailAccountUpdateSchema(Schema):
    # every field is optional - None = keep the current value
    name: str | None = Field(default=None, min_length=1, max_length=255)
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=255)  # "" = remove it
    security: EmailSecurity | None = None
    timeout: int | None = Field(default=None, ge=1, le=300)
    from_email: str | None = Field(default=None, max_length=254)
    from_name: str | None = Field(default=None, max_length=255)
    reply_to: str | None = Field(default=None, max_length=254)
    # True = make it the default, False is refused (pick another one as default)
    is_default: bool | None = None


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


class GetEmailAccountResponse(Response[EmailAccountSchema]): ...


class GetEmailAccountsResponse(Response[list[EmailAccountSchema]]): ...


class GetEmailAccountOptionsResponse(Response[list[EmailAccountOptionSchema]]): ...


class EmailSendResponse(Response[EmailSendResultSchema]): ...


class EmailJobStatusResponse(Response[EmailJobStatusSchema]): ...
