from django.conf import settings
from django.db import models

from .base import BaseModel
from .product import StockProduct


class ValueCorrectionStatus(models.TextChoices):
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


class WarehouseValueCorrection(BaseModel):
    """
    Audit record of one hard correction of the total warehouse value (uniform rescaling
    of the purchase prices of the stocked products, see `WarehouseValueCorrectionService`)
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    currency = models.CharField(max_length=3)
    target_value = models.DecimalField(max_digits=18, decimal_places=2)
    value_before = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True
    )
    value_after = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True
    )
    factor = models.DecimalField(
        max_digits=24, decimal_places=12, null=True, blank=True
    )
    residual = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True
    )
    status = models.CharField(
        max_length=20,
        choices=ValueCorrectionStatus.choices,
        default=ValueCorrectionStatus.RUNNING,
    )
    error = models.TextField(blank=True, default="")
    # id of the Celery task doing the work
    task_id = models.CharField(max_length=64, blank=True, default="")

    objects: models.Manager["WarehouseValueCorrection"] = models.Manager()

    class Meta(BaseModel.Meta):
        ordering = ["-created", "-id"]

    def __str__(self) -> str:
        return f"WarehouseValueCorrection #{self.pk} ({self.status})"


class WarehouseValueCorrectionLine(BaseModel):
    """One product touched (or skipped) by a correction"""

    correction = models.ForeignKey(
        WarehouseValueCorrection, on_delete=models.CASCADE, related_name="lines"
    )
    product = models.ForeignKey(
        StockProduct, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    product_code = models.CharField(max_length=255)
    product_name = models.CharField(max_length=255)
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=18, decimal_places=4)
    old_price = models.DecimalField(max_digits=10, decimal_places=2)
    new_price = models.DecimalField(max_digits=10, decimal_places=2)
    # filled when the price was left untouched
    skipped_reason = models.CharField(max_length=255, blank=True, default="")

    objects: models.Manager["WarehouseValueCorrectionLine"] = models.Manager()

    class Meta(BaseModel.Meta):
        ordering = ["product_code", "id"]
