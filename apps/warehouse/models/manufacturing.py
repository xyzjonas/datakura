from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import models
from django.db.models import QuerySet

from .base import BaseModel
from .customer import Customer
from .product import StockProduct

if TYPE_CHECKING:
    from .warehouse import InboundWarehouseOrder, OutboundWarehouseOrder


class ManufacturingOrderState(models.IntegerChoices):
    DRAFT = 1, "Draft"
    CONFIRMED = 2, "Confirmed"
    IN_PROGRESS = 3, "In Progress"
    COMPLETED = 4, "Completed"
    CANCELLED = 5, "Cancelled"

    @classmethod
    def get_label(cls, value):
        member = value if isinstance(value, cls) else cls(value)
        api_values = {
            cls.DRAFT: "draft",
            cls.CONFIRMED: "confirmed",
            cls.IN_PROGRESS: "in_progress",
            cls.COMPLETED: "completed",
            cls.CANCELLED: "cancelled",
        }
        return api_values.get(member, str(value))


class ManufacturingOrder(BaseModel):
    """Manufacturing / production order - items dispatched to a workplace and returned refined.

    ``customer`` is the requester (zadavatel); ``supplier`` is the workplace (dodavatel / výrobce)
    where the work is carried out. Internal orders have our own company in both roles.
    """

    code = models.CharField(max_length=50, unique=True, null=False)
    description = models.TextField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    state = models.PositiveIntegerField(
        choices=ManufacturingOrderState.choices,
        default=ManufacturingOrderState.DRAFT,
    )
    is_external = models.BooleanField(
        default=False,
        help_text="Whether the work is done by an external contractor",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="manufacturing_orders_as_customer",
        help_text="Requester (zadavatel) of the manufacturing order",
        default=Customer.get_ghost_customer,
    )
    supplier = models.ForeignKey(
        Customer,
        on_delete=models.SET_DEFAULT,
        related_name="manufacturing_orders_as_supplier",
        help_text="Workplace (supplier / manufacturer) where the work is carried out",
        default=Customer.get_ghost_customer,
    )
    outbound_order = models.ForeignKey(
        "warehouse.OutboundOrder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="manufacturing_orders",
        help_text="Customer order (OP) this manufacturing order was made for",
    )
    cancelled_date = models.DateTimeField(null=True, blank=True)
    completed_date = models.DateTimeField(null=True, blank=True)

    items: QuerySet["ManufacturingOrderItem"]
    outbound_warehouse_orders: "QuerySet[OutboundWarehouseOrder]"
    inbound_warehouse_orders: "QuerySet[InboundWarehouseOrder]"

    class Meta(BaseModel.Meta):
        ordering = ["-created"]

    def __str__(self) -> str:
        return self.code


class ManufacturingOrderItem(BaseModel):
    """A single IN→OUT pair: an input product is consumed and output product is produced."""

    order = models.ForeignKey(
        ManufacturingOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    in_product = models.ForeignKey(
        StockProduct,
        on_delete=models.PROTECT,
        related_name="mfg_order_in_items",
        help_text="Product sent to the customer (consumed)",
    )
    in_amount = models.DecimalField(max_digits=10, decimal_places=4)
    out_product = models.ForeignKey(
        StockProduct,
        on_delete=models.PROTECT,
        related_name="mfg_order_out_items",
        help_text="Product returned from the customer (produced)",
    )
    out_amount = models.DecimalField(max_digits=10, decimal_places=4)
    index = models.PositiveIntegerField(default=0)
    # Requirements on the INPUT material - same semantics as on outbound order items.
    desired_package_type = models.ForeignKey(
        "warehouse.PackageType",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="mfg_order_items",
    )
    desired_batch = models.ForeignKey(
        "warehouse.Batch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="mfg_order_items",
    )
    # ISO 3166-1 alpha-2 - informative only (not enforced when picking)
    required_origin_country = models.CharField(max_length=2, null=True, blank=True)
    # Free-form descriptive texts (printed on the guarantee document) - no logic attached
    part_number = models.CharField(max_length=255, null=True, blank=True)
    material = models.CharField(max_length=255, null=True, blank=True)
    surface = models.CharField(max_length=255, null=True, blank=True)
    tested_amount = models.CharField(max_length=255, null=True, blank=True)
    series_amount = models.CharField(max_length=255, null=True, blank=True)
    order_number = models.CharField(max_length=255, null=True, blank=True)
    # Optional override of the unit price the produced goods are received at (ZP).
    # None = value-neutral (valued at the frozen cost of the consumed input).
    out_unit_price = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True
    )
    # External orders only: total surcharge of the row (what the contractor charges
    # for the process, in CZK). Required (0 allowed) before the ZP can be confirmed.
    added_price = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )

    class Meta(BaseModel.Meta):
        ordering = ["index", "created"]

    def __str__(self) -> str:
        return (
            f"{self.in_amount}× {self.in_product.name}"
            f" → {self.out_amount}× {self.out_product.name}"
        )


class ManufacturingOrderItemInspection(BaseModel):
    """Free-form quality inspection table of a manufacturing order item.

    `columns` are verbatim column names, `rows` hold decimal strings (2 places) or None
    for an empty cell; every row has exactly `len(columns)` cells. Rows are only numbered.
    """

    item = models.OneToOneField(
        ManufacturingOrderItem,
        on_delete=models.CASCADE,
        related_name="inspection",
    )
    columns = models.JSONField(default=list)
    rows = models.JSONField(default=list)

    def __str__(self) -> str:
        return f"Inspection of item {self.item_id}"
