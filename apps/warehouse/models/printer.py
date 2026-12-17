from __future__ import annotations

from django.conf import settings
from django.db import models

from .base import BaseModel


def avatar_upload_to(instance: UserAppSettings, filename: str) -> str:
    return f"avatars/{instance.user_id}/{filename}"


class PrinterType(models.TextChoices):
    ZEBRA = "zebra", "Zebra (ZPL over TCP)"
    DOCUMENT = "document", "Document printer (PDF over TCP)"


class DocumentProtocol(models.TextChoices):
    RAW = "raw", "Raw socket (JetDirect, 9100)"
    IPP = "ipp", "IPP (CUPS, 631)"


class PrinterStatus(models.TextChoices):
    UNKNOWN = "unknown", "Unknown"
    ONLINE = "online", "Online"
    OFFLINE = "offline", "Offline"


class Printer(BaseModel):
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)
    ip = models.CharField(max_length=255, null=True, blank=True)
    port = models.PositiveIntegerField(default=9100)
    dpi = models.PositiveIntegerField(null=True, blank=True)
    printer_type = models.CharField(
        max_length=10, choices=PrinterType.choices, default=PrinterType.ZEBRA
    )
    # Document printers only: how the PDF gets there. `queue` is the IPP resource path,
    # e.g. "printers/office" for a CUPS queue.
    protocol = models.CharField(
        max_length=10, choices=DocumentProtocol.choices, default=DocumentProtocol.RAW
    )
    queue = models.CharField(max_length=255, blank=True, default="")
    # Pre-configured printing options (see PrintOptionsSchema), a job may override them
    defaults = models.JSONField(default=dict, blank=True)
    # Maintained by the periodic availability check / manual ping
    status = models.CharField(
        max_length=10, choices=PrinterStatus.choices, default=PrinterStatus.UNKNOWN
    )
    status_checked_at = models.DateTimeField(null=True, blank=True)
    status_error = models.CharField(max_length=255, blank=True, default="")

    def __str__(self) -> str:
        return self.code


class UserAppSettings(BaseModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="warehouse_app_settings",
    )
    # One default per kind of print: labels / codes and regular documents
    default_barcode_printer = models.ForeignKey(
        Printer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="default_barcode_for_users",
    )
    default_document_printer = models.ForeignKey(
        Printer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="default_document_for_users",
    )
    avatar = models.ImageField(upload_to=avatar_upload_to, null=True, blank=True)
    # Home page grid: list of {key, x, y, w, h}; null = default layout
    dashboard_layout = models.JSONField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user} settings"
