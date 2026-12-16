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


class ProductBackup(BaseModel):
    """A full product catalog export (.xlsx) stored on the media storage."""

    # relative to the storage root's `backups/products/` directory, generated server-side
    filename = models.CharField(max_length=255, blank=True, default="")
    count = models.PositiveIntegerField(default=0)
    size = models.PositiveBigIntegerField(default=0)
    trigger = models.CharField(
        max_length=20, choices=BackupTrigger.choices, default=BackupTrigger.MANUAL
    )
    status = models.CharField(
        max_length=20, choices=BackupStatus.choices, default=BackupStatus.RUNNING
    )
    error = models.TextField(blank=True, default="")

    objects: models.Manager["ProductBackup"] = models.Manager()

    class Meta(BaseModel.Meta):
        ordering = ["-created", "-id"]

    def __str__(self) -> str:
        return f"ProductBackup #{self.pk} ({self.status})"
