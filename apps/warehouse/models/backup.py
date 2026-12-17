from django.db import models

from .base import BaseModel


class BackupTrigger(models.TextChoices):
    MANUAL = "manual", "Manual"
    SCHEDULED = "scheduled", "Scheduled"
    PRE_RESTORE = "pre_restore", "Before restore"


class BackupStatus(models.TextChoices):
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


class FileBackup(BaseModel):
    """Common part of the file based backups stored on the media storage"""

    # relative to the kind's storage directory, generated server-side
    filename = models.CharField(max_length=255, blank=True, default="")
    size = models.PositiveBigIntegerField(default=0)
    trigger = models.CharField(
        max_length=20, choices=BackupTrigger.choices, default=BackupTrigger.MANUAL
    )
    status = models.CharField(
        max_length=20, choices=BackupStatus.choices, default=BackupStatus.RUNNING
    )
    error = models.TextField(blank=True, default="")
    # id of the Celery task doing the work (polled for the progress)
    task_id = models.CharField(max_length=64, blank=True, default="")

    class Meta(BaseModel.Meta):
        abstract = True
        ordering = ["-created", "-id"]


class ProductBackup(FileBackup):
    """A full product catalog export (.xlsx) stored on the media storage"""

    count = models.PositiveIntegerField(default=0)

    objects: models.Manager["ProductBackup"] = models.Manager()

    class Meta(FileBackup.Meta):
        abstract = False

    def __str__(self) -> str:
        return f"ProductBackup #{self.pk} ({self.status})"


class SettingsBackup(FileBackup):
    """A settings bundle (.json, see `SettingsBackupService`) stored on the media storage"""

    objects: models.Manager["SettingsBackup"] = models.Manager()

    class Meta(FileBackup.Meta):
        abstract = False

    def __str__(self) -> str:
        return f"SettingsBackup #{self.pk} ({self.status})"
