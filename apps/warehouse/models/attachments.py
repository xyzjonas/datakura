from __future__ import annotations

from django.db import models
from django.db.models import Q

from .base import BaseModel
from .manufacturing import ManufacturingOrder
from .orders import InboundOrder, OutboundOrder

ORDER_FK_FIELDS = ("inbound_order", "outbound_order", "manufacturing_order")


def order_attachment_upload_to(instance: OrderAttachment, filename: str) -> str:
    return f"orders/{instance.kind}/{instance.order.code}/{filename}"


class OrderAttachmentType(models.TextChoices):
    OTHER = "other", "Other"
    INVOICE = "invoice", "Invoice"


class OrderAttachment(BaseModel):
    """A file of any type attached to exactly one order (OP, OV or manufacturing)."""

    file = models.FileField(upload_to=order_attachment_upload_to, max_length=255)
    name = models.CharField(max_length=255)
    type = models.CharField(
        max_length=20,
        choices=OrderAttachmentType.choices,
        default=OrderAttachmentType.OTHER,
    )
    size = models.PositiveBigIntegerField(default=0)

    inbound_order = models.ForeignKey(
        InboundOrder,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    outbound_order = models.ForeignKey(
        OutboundOrder,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    manufacturing_order = models.ForeignKey(
        ManufacturingOrder,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="attachments",
    )

    inbound_order_id: int | None
    outbound_order_id: int | None
    objects: models.Manager[OrderAttachment] = models.Manager()

    class Meta(BaseModel.Meta):
        ordering = ["created", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        inbound_order__isnull=False,
                        outbound_order__isnull=True,
                        manufacturing_order__isnull=True,
                    )
                    | Q(
                        inbound_order__isnull=True,
                        outbound_order__isnull=False,
                        manufacturing_order__isnull=True,
                    )
                    | Q(
                        inbound_order__isnull=True,
                        outbound_order__isnull=True,
                        manufacturing_order__isnull=False,
                    )
                ),
                name="order_attachment_exactly_one_order",
            )
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def order(self) -> InboundOrder | OutboundOrder | ManufacturingOrder:
        return self.inbound_order or self.outbound_order or self.manufacturing_order  # type: ignore[return-value]

    @property
    def kind(self) -> str:
        if self.inbound_order_id:
            return "inbound"
        if self.outbound_order_id:
            return "outbound"
        return "manufacturing"
