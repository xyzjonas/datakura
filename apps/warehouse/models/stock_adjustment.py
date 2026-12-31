from django.conf import settings
from django.db import models

from .base import BaseModel
from .product import StockProduct
from .warehouse import Batch, WarehouseItem, WarehouseLocation, WarehouseMovement


class StockAdjustmentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    CONFIRMED = "confirmed", "Confirmed"
    REJECTED = "rejected", "Rejected"


class StockAdjustmentReason(models.TextChoices):
    INVENTORY_CORRECTION = "inventory_correction", "Inventory correction"


class StockAdjustmentSnapshot(BaseModel):
    """Period summary of the confirmed stock adjustments (e.g. yearly, for tax purposes)"""

    period_from = models.DateField()
    period_to = models.DateField()
    # per product: {"product_id", "code", "name", "increase", "decrease", "net", "value"}
    summary = models.JSONField(default=list)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    objects: models.Manager["StockAdjustmentSnapshot"] = models.Manager()

    class Meta(BaseModel.Meta):
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"StockAdjustmentSnapshot {self.period_from} - {self.period_to}"


class StockAdjustment(BaseModel):
    """
    Signed correction of the stocked amount of one item. The `delta` is stored (never
    the target amount) so that it stays valid when the stock changes before approval.
    """

    item = models.ForeignKey(
        WarehouseItem, on_delete=models.PROTECT, related_name="stock_adjustments"
    )
    stock_product = models.ForeignKey(
        StockProduct, on_delete=models.PROTECT, related_name="stock_adjustments"
    )
    # snapshot of the place at the time of the request
    location = models.ForeignKey(
        WarehouseLocation,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    batch = models.ForeignKey(
        Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    delta = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="Signed amount change in stock product UOM",
    )
    reason = models.CharField(
        max_length=32,
        choices=StockAdjustmentReason.choices,
        default=StockAdjustmentReason.INVENTORY_CORRECTION,
    )
    note = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=16,
        choices=StockAdjustmentStatus.choices,
        default=StockAdjustmentStatus.PENDING,
        db_index=True,
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, default="")
    movement = models.OneToOneField(
        WarehouseMovement,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stock_adjustment",
    )
    snapshot = models.ForeignKey(
        StockAdjustmentSnapshot,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="adjustments",
    )
    # purchase price of the product, frozen at confirmation
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )

    objects: models.Manager["StockAdjustment"] = models.Manager()

    class Meta(BaseModel.Meta):
        ordering = ["-id"]
        permissions = [
            (
                "confirm_stock_adjustment",
                "Can confirm (approve/reject) stock adjustments",
            )
        ]

    def __str__(self) -> str:
        return f"StockAdjustment #{self.pk} ({self.status}, {self.delta})"
