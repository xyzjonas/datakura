from __future__ import annotations

from typing import Any, Literal

from ninja import Schema

from .base import Response


class BackupJobStartedSchema(Schema):
    job_id: str


class BackupJobStatusSchema(Schema):
    """State and progress of any backup task (create / restore, products / settings)"""

    job_id: str
    state: Literal["pending", "running", "succeeded", "failed"]
    # e.g. `pre_restore_backup` / `restore`, see the task
    stage: str | None = None
    phase: str | None = None
    stage_done: int = 0
    stage_total: int = 0
    percent: float = 0
    # outcome of a restore (import summary), kind specific
    result: dict[str, Any] | None = None
    error: str | None = None


class BackupJobStatusResponse(Response[BackupJobStatusSchema]): ...
