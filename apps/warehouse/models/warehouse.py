"""Models related to the warehouse and its sections / partitioning"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, cast

from django.contrib.auth.models import User
from django.db import models
from django.db.models import QuerySet, Sum
from django.utils import timezone
from django.utils.functional import cached_property

from .barcode import BarcodeMixin, BarcodeQuerySet
from .base import BaseModel
from .currency import CURRENCY_CHOICES
from .manufacturing import ManufacturingOrder, ManufacturingOrderItem
from .orders import InboundOrder, OutboundOrder
from .packaging import PackageType
from .product import StockProduct, UnitOfMeasure


class Warehouse(BaseModel):
    """A Warehouse - location / building"""

    name = models.CharField(max_length=50, null=False, unique=True)
    description = models.TextField(null=True, blank=True)
    priority = models.PositiveIntegerField(
        default=100,
        help_text="Picking priority: stock from warehouses with a lower number is suggested first.",
    )
    locations: QuerySet["WarehouseLocation"]

    def __str__(self) -> str:
        return self.name


class WarehouseLocation(BaseModel):
    """A single location inside a warehouse"""

    code = models.CharField(max_length=50, null=False, unique=True)
    warehouse = models.ForeignKey(
        Warehouse, null=False, on_delete=models.CASCADE, related_name="locations"
    )
    items: QuerySet["WarehouseItem"]
    is_putaway = models.BooleanField(default=False)
    code_alias = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text=(
            "Alternative codes (comma or space separated) this location can be "
            "found by, e.g. legacy label codes."
        ),
    )

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "code_alias"],
                condition=~models.Q(code_alias=""),
                name="unique_warehouse_location_code_alias",
            )
        ]

    def __str__(self) -> str:
        return f"{self.warehouse.name} - {self.code}"

    @staticmethod
    def default_alias(warehouse_name: str, code: str) -> str:
        """`<first capital letter of warehouse name>-<code>`, e.g. `C-AA-00-01`."""
        name = warehouse_name.strip()
        return f"{name[0].upper()}-{code}" if name else ""

    def save(self, *args, **kwargs) -> None:
        if self._state.adding and not self.code_alias:
            self.code_alias = self.default_alias(self.warehouse.name, self.code)
        super().save(*args, **kwargs)


class TrackingLevel(models.TextChoices):
    SERIALIZED_PIECE = "SERIALIZED_PIECE", "Individual Pieces"
    SERIALIZED_PACKAGE = "SERIALIZED_PACKAGE", "Individual Packages"
    BATCH = "BATCH", "Batch Tracked"
    FUNGIBLE = "FUNGIBLE", "Fully Fungible"


def certification_attachment_upload_to(instance: "Certification", filename: str) -> str:
    return f"certifications/{filename}"


class Certification(BaseModel):
    """
    A material/quality certificate with an attached document.

    Standalone - `code` is intentionally NOT unique (one supplier certificate
    number may show up on several deliveries). Linked to one or more batches
    which makes the certified goods traceable in the warehouse.
    """

    code = models.CharField(max_length=100, db_index=True)
    description = models.TextField(null=True, blank=True)
    attachment = models.FileField(
        upload_to=certification_attachment_upload_to,
        null=True,
        blank=True,
    )

    batches: QuerySet["Batch"]

    class Meta(BaseModel.Meta):
        ordering = ["-created"]

    def __str__(self) -> str:
        return self.code


class Batch(BaseModel, BarcodeMixin):
    description = models.CharField(max_length=300, null=True, blank=True)
    certification = models.ForeignKey(
        Certification,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="batches",
    )


# picked for an outbound order and (not yet) taken back by a return receipt
LIVE_OUTBOUND_ASSIGNMENT = models.Q(
    outbound_assignments__isnull=False, outbound_assignments__returned_at__isnull=True
)


def live_reservations(queryset: Any) -> Any:
    """Reservations that still block stock: not picked, V not cancelled."""
    return queryset.filter(warehouse_item__isnull=True, reserved_amount__gt=0).exclude(
        warehouse_order__state=OutboundWarehouseOrderState.CANCELLED
    )


class AvailableWarehouseItemQuerySet(models.QuerySet["WarehouseItem"]):
    def total_amount(self, product_code: str | None = None) -> Decimal:
        queryset = self
        if product_code is not None:
            queryset = queryset.filter(stock_product__code=product_code)

        return queryset.aggregate(total_amount=Sum("amount")).get(
            "total_amount"
        ) or Decimal("0")


class _WarehouseItemManagerBase(
    models.Manager.from_queryset(AvailableWarehouseItemQuerySet)  # type: ignore
):
    def filter(self, *args: Any, **kwargs: Any) -> AvailableWarehouseItemQuerySet:
        return cast(AvailableWarehouseItemQuerySet, super().filter(*args, **kwargs))

    def total_amount(self, product_code: str | None = None) -> Decimal:
        return self.get_queryset().total_amount(product_code=product_code)


class AvailableWarehouseItemManager(_WarehouseItemManagerBase):
    """
    Items that are available for picking: confirmed inbound, not yet assigned.

    Goods are available as soon as the inbound warehouse order is confirmed -
    even while they still sit in the receiving (put-away) location.
    """

    def get_queryset(self) -> AvailableWarehouseItemQuerySet:
        return cast(
            AvailableWarehouseItemQuerySet,
            super()
            .get_queryset()
            .exclude(
                order_in__state__in=(
                    InboundWarehouseOrderState.DRAFT,
                    InboundWarehouseOrderState.IN_TRANSIT,
                )
            )
            .exclude(LIVE_OUTBOUND_ASSIGNMENT),
        )


class PhysicalWarehouseItemManager(_WarehouseItemManagerBase):
    """Items physically present in the warehouse (not yet picked for outbound)."""

    def get_queryset(self) -> AvailableWarehouseItemQuerySet:
        return cast(
            AvailableWarehouseItemQuerySet,
            super().get_queryset().exclude(LIVE_OUTBOUND_ASSIGNMENT),
        )


class WarehouseItem(BaseModel, BarcodeMixin):
    """Atomic unit of the inventory - uniquely identifiable and trackable item in a warehouse"""

    # declared first: the default manager must stay the unfiltered one, and an own
    # manager takes precedence over the mixin's (hence redeclared, with barcodes support)
    objects = BarcodeQuerySet.as_manager()  # type: ignore[misc]
    available = AvailableWarehouseItemManager()
    physical_stock = PhysicalWarehouseItemManager()

    stock_product = models.ForeignKey(
        StockProduct,
        null=False,
        on_delete=models.PROTECT,
        help_text="Product information",
    )
    tracking_level = models.CharField(
        max_length=20,
        choices=TrackingLevel.choices,
        default=TrackingLevel.FUNGIBLE,
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="Amount of the stock product in stock product UOM",
    )
    location = models.ForeignKey(
        WarehouseLocation,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="items",
        help_text="Location where the physical item is stored in the warehouse",
    )
    order_in = models.ForeignKey(
        "InboundWarehouseOrder",
        on_delete=models.SET_NULL,
        related_name="items",
        help_text="Order item which brought the item into the warehouse",
        null=True,
        blank=True,
    )
    source_order_item = models.ForeignKey(
        "InboundWarehouseOrderItem",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="warehouse_items",
        help_text="Frozen snapshot line that produced this item (set at confirmation, never changed)",
    )
    # Optional fields - populated based on tracking_level
    batch = models.ForeignKey(
        "Batch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="inventory",
        help_text="Required for BATCH and SERIALIZED_* levels",
    )
    package_type = models.ForeignKey(
        PackageType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="items",
        help_text="Packaging information - in case the item is packaged in some way (optional)",
    )
    unpacked_from = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="unpacked_items",
        help_text="Source package if created by unpacking",
    )

    @property
    def reserved_amount(self) -> Decimal:
        """Amount planned for not yet picked rows of live (not cancelled) V."""
        # python-side so a prefetched `outbound_reservations` is used (list views)
        return sum(
            (
                Decimal(str(row.reserved_amount))
                for row in self.outbound_reservations.all()
                if row.warehouse_item_id is None
                and row.warehouse_order.state != OutboundWarehouseOrderState.CANCELLED
            ),
            Decimal("0"),
        )

    @property
    def free_amount(self) -> Decimal:
        return max(Decimal(str(self.amount)) - self.reserved_amount, Decimal("0"))

    @property
    def live_outbound_assignment(self) -> "OutboundWarehouseOrderItem | None":
        """The pick this item left the warehouse with - unless it came back since."""
        # an item can be shipped and returned many times - at most one row is live
        for assignment in self.outbound_assignments.all():
            if assignment.returned_at is None:
                return assignment
        return None

    @property
    def origin_country(self) -> str | None:
        """Origin country (ISO), deduced via the frozen inbound warehouse order line.

        item -> source_order_item (inbound warehouse order line, snapshot of the
        purchase order line) -> origin_country. Null when unknown / not tracked.
        """
        source = self.source_order_item
        return source.origin_country if source else None

    @cached_property
    def unit_of_measure(self) -> UnitOfMeasure:
        return self.stock_product.unit_of_measure

    @cached_property
    def package_amount_in_product_uom(self) -> float | None:
        if not self.package_type:
            return None

        product_uom = self.stock_product.unit_of_measure
        package_uom = self.package_type.unit_of_measure
        if not package_uom:
            return None

        if product_uom.name == package_uom.name:
            return float(self.package_type.amount)

        if product_uom.base_uom and product_uom.base_uom.name == package_uom.name:
            if product_uom.amount_of_base_uom is not None:
                return float(self.package_type.amount / product_uom.amount_of_base_uom)

        if package_uom.base_uom and package_uom.base_uom.name == product_uom.name:
            if package_uom.amount_of_base_uom is not None:
                return float(self.package_type.amount * package_uom.amount_of_base_uom)

        return None


class WarehouseMovement(models.Model):
    """Traceability: Tracks the movement of a Load OR a single Item."""

    moved_at = models.DateTimeField(auto_now=True)
    # Movement endpoints remain the same
    location_from = models.ForeignKey(
        WarehouseLocation,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="movements_from",
    )
    location_to = models.ForeignKey(
        WarehouseLocation,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="movements_to",
    )
    inbound_order_code = models.ForeignKey(
        "InboundWarehouseOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="warehouse_movements",
    )
    outbound_order_code = models.ForeignKey(
        "OutboundWarehouseOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="warehouse_movements",
    )

    stock_product = models.ForeignKey(
        StockProduct, on_delete=models.PROTECT, related_name="warehouse_movements"
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="Amount of the stock product in stock product UOM",
    )
    item = models.ForeignKey(
        WarehouseItem,
        null=True,
        on_delete=models.SET_NULL,
        related_name="movements",
        help_text="Track item ID for non-fungible items",
    )
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True)
    worker = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)


###################################################################################
# ORDERS
###################################################################################


class InboundWarehouseOrderState(models.IntegerChoices):
    IN_TRANSIT = 1, "In Transit"
    DRAFT = 2, "Draft"
    PENDING = 3, "Pending"
    STARTED = 4, "Started"
    COMPLETED = 5, "Completed"
    CANCELLED = 6, "Cancelled"

    @classmethod
    def get_label(cls, value):
        """Return the API string for a given state value."""
        member = value if isinstance(value, cls) else cls(value)
        api_values = {
            cls.IN_TRANSIT: "in transit",
            cls.DRAFT: "draft",
            cls.PENDING: "pending",
            cls.STARTED: "started",
            cls.COMPLETED: "completed",
            cls.CANCELLED: "cancelled",
        }
        if member in api_values:
            return api_values[member]
        return str(value)


class OutboundWarehouseOrderState(models.IntegerChoices):
    DRAFT = 1, "Draft"
    PENDING = 2, "Pending"
    STARTED = 3, "Started"
    COMPLETED = 4, "Completed"
    CANCELLED = 5, "Cancelled"

    @classmethod
    def get_label(cls, value):
        """Return the API string for a given state value."""
        member = value if isinstance(value, cls) else cls(value)
        api_values = {
            cls.DRAFT: "draft",
            cls.PENDING: "pending",
            cls.STARTED: "started",
            cls.COMPLETED: "completed",
            cls.CANCELLED: "cancelled",
        }
        if member in api_values:
            return api_values[member]
        return str(value)


class OutboundWarehouseOrder(BaseModel):
    """Warehouse work item - order - move out of the warehouse"""

    code = models.CharField(max_length=50, unique=True, null=False)
    order = models.ForeignKey(
        OutboundOrder,
        on_delete=models.PROTECT,
        related_name="warehouse_orders",
        null=True,
        blank=True,
    )
    manufacturing_order = models.ForeignKey(
        ManufacturingOrder,
        on_delete=models.PROTECT,
        related_name="outbound_warehouse_orders",
        null=True,
        blank=True,
    )
    items: QuerySet["WarehouseItem"]
    order_items: QuerySet["OutboundWarehouseOrderItem"]
    derived_orders: QuerySet["OutboundWarehouseOrder"]
    warehouse_movements: QuerySet["WarehouseMovement"]
    state = models.PositiveIntegerField(
        choices=OutboundWarehouseOrderState,
        default=OutboundWarehouseOrderState.DRAFT,
    )
    primary_order = models.ForeignKey(
        "OutboundWarehouseOrder",
        on_delete=models.CASCADE,
        related_name="derived_orders",
        help_text="Primary order that this order is derived from",
        null=True,
        blank=True,
    )
    completed_date = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(order__isnull=False, manufacturing_order__isnull=True)
                    | models.Q(order__isnull=True, manufacturing_order__isnull=False)
                ),
                name="outbound_warehouse_order_one_parent",
            )
        ]

    @property
    def is_quick(self) -> bool:
        """V of a quick sale (rychlý prodej): stays open until closed manually."""
        return self.order is not None and self.order.is_quick

    def __str__(self) -> str:
        return self.code


class OutboundWarehouseOrderItem(BaseModel):
    """Frozen outbound picking requirement linked to exactly one warehouse item when picked."""

    warehouse_order = models.ForeignKey(
        OutboundWarehouseOrder,
        on_delete=models.CASCADE,
        related_name="order_items",
    )
    source_order_item = models.ForeignKey(
        "warehouse.OutboundOrderItem",
        on_delete=models.CASCADE,
        related_name="warehouse_order_items",
        null=True,
        blank=True,
    )
    source_manufacturing_item = models.ForeignKey(
        ManufacturingOrderItem,
        on_delete=models.CASCADE,
        related_name="warehouse_order_items",
        null=True,
        blank=True,
    )
    stock_product = models.ForeignKey(
        StockProduct,
        null=False,
        on_delete=models.PROTECT,
    )
    amount = models.DecimalField(max_digits=10, decimal_places=4)
    desired_package_type = models.ForeignKey(
        PackageType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_warehouse_order_items",
    )
    desired_batch = models.ForeignKey(
        Batch,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_warehouse_order_items",
    )
    # Copy of the order item's requirement - informative only, picking is not validated
    required_origin_country = models.CharField(max_length=2, null=True, blank=True)
    # FK (not 1:1): a returned item can be picked again, the old row stays as history
    warehouse_item = models.ForeignKey(
        WarehouseItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="outbound_assignments",
    )
    price_at_shipment = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Total cost at shipment time: amount × avg purchase price at the moment of picking. Frozen for tax/accounting.",
    )
    returned_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="The picked item came back with a return receipt (vratka) - it is in stock again",
    )
    # Picking plan: the item (and amount) the worker is expected to scan. Non-unique -
    # an item can serve many rows. Cleared when picked (then `warehouse_item` is set).
    reserved_item = models.ForeignKey(
        WarehouseItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="outbound_reservations",
    )
    reserved_amount = models.DecimalField(
        max_digits=10, decimal_places=4, default=Decimal("0")
    )
    unavailable = models.BooleanField(
        default=False,
        help_text="Stock could not cover this row when planned - nothing is reserved for it",
    )
    index = models.PositiveIntegerField(default=0)

    class Meta(BaseModel.Meta):
        ordering = ["index", "created"]
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse_item"],
                condition=models.Q(
                    warehouse_item__isnull=False, returned_at__isnull=True
                ),
                name="unique_live_outbound_assignment_per_item",
            )
        ]

    def __str__(self) -> str:
        return (
            f"{self.amount} × {self.stock_product.name} ({self.warehouse_order.code})"
        )


class InboundWarehouseOrder(BaseModel):
    """Warehouse work item - supply - move in the warehouse"""

    code = models.CharField(max_length=50, unique=True, null=False)
    order_id: int
    order = models.ForeignKey(
        InboundOrder,
        on_delete=models.PROTECT,
        related_name="warehouse_orders",
        null=True,
        blank=True,
    )
    manufacturing_order_id: int
    manufacturing_order = models.ForeignKey(
        ManufacturingOrder,
        on_delete=models.PROTECT,
        related_name="inbound_warehouse_orders",
        null=True,
        blank=True,
    )
    # "vratka": receipt of goods taken back from the customer of this sales order
    return_order_id: int | None
    return_order = models.ForeignKey(
        OutboundOrder,
        on_delete=models.PROTECT,
        related_name="return_warehouse_orders",
        null=True,
        blank=True,
    )
    items: QuerySet[WarehouseItem]
    order_items: QuerySet["InboundWarehouseOrderItem"]
    derived_orders: QuerySet["InboundWarehouseOrder"]
    warehouse_movements: QuerySet["WarehouseMovement"]
    state = models.PositiveIntegerField(
        choices=InboundWarehouseOrderState,
        default=InboundWarehouseOrderState.DRAFT,
    )
    primary_order = models.ForeignKey(
        "InboundWarehouseOrder",
        on_delete=models.CASCADE,
        related_name="derived_orders",
        help_text="Primary order that this order is derived from",
        null=True,
        blank=True,
    )
    pickup_location = models.ForeignKey(
        WarehouseLocation,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inbound_pickup_orders",
        help_text="Location where goods are staged upon arrival confirmation",
    )
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default="CZK",
        help_text="Valuation currency, frozen from the parent order at draft confirmation",
    )
    valued_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the item prices were frozen (draft confirmation); null = not valued yet",
    )
    completed_date = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        order__isnull=False,
                        manufacturing_order__isnull=True,
                        return_order__isnull=True,
                    )
                    | models.Q(
                        order__isnull=True,
                        manufacturing_order__isnull=False,
                        return_order__isnull=True,
                    )
                    | models.Q(
                        order__isnull=True,
                        manufacturing_order__isnull=True,
                        return_order__isnull=False,
                    )
                ),
                name="inbound_warehouse_order_one_parent",
            )
        ]

    def __str__(self) -> str:
        return self.code


class InboundWarehouseOrderItem(BaseModel):
    """
    Immutable snapshot of a single line item on an inbound warehouse order.

    Created when arrival is confirmed (IN_TRANSIT → DRAFT).  Editable
    (tracking level, packaging, amounts) only while the warehouse order is
    in DRAFT state.  Locked at confirmation (DRAFT → PENDING), at which
    point live WarehouseItem records are materialised from these rows.
    """

    warehouse_order = models.ForeignKey(
        InboundWarehouseOrder,
        on_delete=models.CASCADE,
        related_name="order_items",
    )
    stock_product = models.ForeignKey(
        StockProduct,
        null=False,
        on_delete=models.PROTECT,
    )
    amount = models.DecimalField(max_digits=10, decimal_places=4)
    tracking_level = models.CharField(
        max_length=20,
        choices=TrackingLevel.choices,
        default=TrackingLevel.FUNGIBLE,
    )
    package_type = models.ForeignKey(
        PackageType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    unit_price_at_receipt = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=0,
        help_text=(
            "Unit price from the parent order. Provisional until the warehouse order "
            "is confirmed (DRAFT → PENDING), then frozen for valuation."
        ),
    )
    source_order_item = models.ForeignKey(
        "warehouse.InboundOrderItem",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="warehouse_order_items",
        help_text="Parent order line this row is valued from (null for manufacturing / legacy rows)",
    )
    source_manufacturing_item = models.ForeignKey(
        ManufacturingOrderItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inbound_warehouse_order_items",
        help_text="Manufacturing row this row is valued from (manufacturing receipts only)",
    )
    index = models.PositiveIntegerField(default=0)
    # "vratka": the very item we shipped earlier comes back (matched by its barcode),
    # no new warehouse item is created for this row on confirmation
    returned_warehouse_item = models.ForeignKey(
        WarehouseItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="return_receipt_lines",
    )
    # Stores the batch barcode string during DRAFT so the actual Batch object
    # can be created when WarehouseItems are materialised on confirmation.
    batch_barcode = models.CharField(max_length=200, null=True, blank=True)
    # Snapshot of `InboundOrderItem.origin_country` (ISO 3166-1 alpha-2), null = unknown
    origin_country = models.CharField(max_length=2, null=True, blank=True)

    class Meta(BaseModel.Meta):
        ordering = ["index", "created"]

    def __str__(self) -> str:
        return (
            f"{self.amount} × {self.stock_product.name} ({self.warehouse_order.code})"
        )


class InventorySnapshotTriggerSource(models.TextChoices):
    MANUAL = "manual", "Manual"
    SCHEDULED = "scheduled", "Scheduled"


class InventorySnapshot(BaseModel):
    captured_at = models.DateTimeField(default=timezone.now, db_index=True)
    trigger_source = models.CharField(
        max_length=32,
        choices=InventorySnapshotTriggerSource.choices,
        default=InventorySnapshotTriggerSource.MANUAL,
    )
    cadence = models.CharField(max_length=32, null=True, blank=True)
    bucket_key = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    line_count = models.PositiveIntegerField(default=0)
    purchase_totals_by_currency = models.JSONField(default=dict, blank=True)
    receipt_totals_by_currency = models.JSONField(default=dict, blank=True)
    receipt_unpriced_line_count = models.PositiveIntegerField(default=0)
    # Start of the captured interval = captured_at of the previous snapshot
    # (null for the first one: everything up to captured_at).
    period_start = models.DateTimeField(null=True, blank=True)
    # Orders closed since the previous snapshot (frozen at capture time).
    expenditure_totals_by_currency = models.JSONField(default=dict, blank=True)
    gain_totals_by_currency = models.JSONField(default=dict, blank=True)

    class Meta(BaseModel.Meta):
        ordering = ["-captured_at", "-created"]
        constraints = [
            models.UniqueConstraint(
                fields=["trigger_source", "cadence", "bucket_key"],
                condition=models.Q(
                    trigger_source=InventorySnapshotTriggerSource.SCHEDULED,
                    cadence__isnull=False,
                    bucket_key__isnull=False,
                ),
                name="warehouse_inventorysnapshot_scheduled_bucket_unique",
            )
        ]

    def __str__(self) -> str:
        return f"Snapshot #{self.pk} @ {self.captured_at.isoformat()}"


class InventorySnapshotLine(BaseModel):
    snapshot = models.ForeignKey(
        InventorySnapshot,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    warehouse_item = models.ForeignKey(
        WarehouseItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_snapshot_lines",
    )
    warehouse_item_id_at_snapshot = models.PositiveBigIntegerField()
    stock_product = models.ForeignKey(
        StockProduct,
        on_delete=models.PROTECT,
        related_name="inventory_snapshot_lines",
    )
    product_code = models.CharField(max_length=255)
    product_name = models.CharField(max_length=255)
    location = models.ForeignKey(
        WarehouseLocation,
        on_delete=models.PROTECT,
        related_name="inventory_snapshot_lines",
    )
    location_code = models.CharField(max_length=50)
    source_order_item = models.ForeignKey(
        InboundWarehouseOrderItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_snapshot_lines",
    )
    quantity = models.DecimalField(max_digits=10, decimal_places=4)
    unit_of_measure = models.CharField(max_length=64)
    tracking_level = models.CharField(max_length=20, choices=TrackingLevel.choices)
    purchase_currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default="CZK",
    )
    purchase_unit_price = models.DecimalField(max_digits=10, decimal_places=4)
    purchase_line_value = models.DecimalField(max_digits=14, decimal_places=4)
    receipt_currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        null=True,
        blank=True,
    )
    receipt_unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
    )
    receipt_line_value = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
    )
    receipt_price_available = models.BooleanField(default=False)
    receipt_price_fallback_reason = models.CharField(
        max_length=64,
        null=True,
        blank=True,
    )

    class Meta(BaseModel.Meta):
        ordering = ["product_code", "location_code", "warehouse_item_id_at_snapshot"]

    def __str__(self) -> str:
        return f"Snapshot line #{self.pk} - {self.product_code} @ {self.location_code}"


class InventorySnapshotOrderKind(models.TextChoices):
    INBOUND = "inbound", "Inbound"
    OUTBOUND = "outbound", "Outbound"


class InventorySnapshotOrder(BaseModel):
    """
    Frozen skeleton of an order closed between the previous and this snapshot.

    Both directions come from *warehouse* orders only: INBOUND rows from
    inbound warehouse orders (value = frozen receipt value), OUTBOUND rows from
    outbound warehouse orders (value = total price at shipment).
    """

    snapshot = models.ForeignKey(
        InventorySnapshot,
        on_delete=models.CASCADE,
        related_name="orders",
    )
    kind = models.CharField(max_length=16, choices=InventorySnapshotOrderKind.choices)
    inbound_warehouse_order = models.ForeignKey(
        InboundWarehouseOrder,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_snapshot_orders",
    )
    outbound_warehouse_order = models.ForeignKey(
        OutboundWarehouseOrder,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_snapshot_orders",
    )
    code = models.CharField(max_length=50)
    base_order_code = models.CharField(max_length=50, null=True, blank=True)
    external_code = models.CharField(max_length=50, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    counterparty_name = models.CharField(max_length=255, blank=True, default="")
    closed_at = models.DateTimeField()
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="CZK")
    total_value = models.DecimalField(max_digits=16, decimal_places=4)

    class Meta(BaseModel.Meta):
        ordering = ["kind", "-closed_at", "code"]

    def __str__(self) -> str:
        return f"Snapshot #{self.snapshot_id} {self.kind} order {self.code}"
