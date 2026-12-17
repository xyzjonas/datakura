from __future__ import annotations
from decimal import Decimal
from typing import TYPE_CHECKING

from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import QuerySet
from django.db.models.fields.related import ForeignKey

from .base import BaseModel
from .currency import CURRENCY_CHOICES
from .customer import ContactPerson, Customer
from .packaging import PackageType
from .product import DEFAULT_TAX_RATE, StockProduct

if TYPE_CHECKING:
    from .warehouse import InboundWarehouseOrder  # noqa: F401
    from .warehouse import OutboundWarehouseOrder  # noqa: F401


def invoice_document_upload_to(instance: Invoice, filename: str) -> str:
    return f"invoices/{instance.code}/{filename}"


class InboundOrderState(models.IntegerChoices):
    DRAFT = 1, "Draft"
    SUBMITTED = 2, "Submitted"
    RECEIVING = 3, "Receiving"
    PUTAWAY = 4, "Put Away"
    COMPLETED = 5, "Completed"
    CANCELLED = 6, "Cancelled"

    @classmethod
    def get_label(cls, value):
        """Return the API string for a given state value."""
        if isinstance(value, str):
            try:
                value = int(value)
            except ValueError, TypeError:
                pass
        member = value if isinstance(value, cls) else cls(value)
        api_values = {
            cls.DRAFT: "draft",
            cls.SUBMITTED: "submitted",
            cls.RECEIVING: "receiving",
            cls.PUTAWAY: "putaway",
            cls.COMPLETED: "completed",
            cls.CANCELLED: "cancelled",
        }
        if member in api_values:
            return api_values[member]
        return str(value)


class OutboundOrderState(models.IntegerChoices):
    # value 1 (the former "Calculation" draft) is retired: calculations live in
    # their own tables, an order starts as SUBMITTED ("Potvrzeno")
    SUBMITTED = 2, "Submitted"
    PICKING = 3, "Picking"
    PACKING = 4, "Packing"
    SHIPPING = 5, "Shipping"
    COMPLETED = 6, "Completed"
    CANCELLED = 7, "Cancelled"
    SENT = 8, "Sent"
    INVOICED = 9, "Invoiced"
    WAITING_FOR_PAYMENT = 10, "Waiting for payment"
    COMPLETED_PAID = 11, "Completed paid"

    @classmethod
    def get_label(cls, value):
        """Return the API string for a given state value."""
        member = value if isinstance(value, cls) else cls(value)
        api_values = {
            cls.SUBMITTED: "submitted",
            cls.PICKING: "picking",
            cls.PACKING: "packing",
            cls.SHIPPING: "shipping",
            cls.COMPLETED: "completed",
            cls.CANCELLED: "cancelled",
            cls.SENT: "sent",
            cls.INVOICED: "invoiced",
            cls.WAITING_FOR_PAYMENT: "waiting_for_payment",
            cls.COMPLETED_PAID: "completed_paid",
        }
        if member in api_values:
            return api_values[member]
        return str(value)


class OutboundCalculationState(models.IntegerChoices):
    OPEN = 1, "Open"
    CLOSED = 2, "Closed"

    @classmethod
    def get_label(cls, value):
        """Return the API string for a given state value."""
        return {cls.OPEN: "open", cls.CLOSED: "closed"}[cls(value)]


class CreditNoteState(models.IntegerChoices):
    # value 1 used to be "draft" - every old draft is now waiting for confirmation
    WAITING = 1, "Waiting for confirmation"
    CONFIRMED = 2, "Confirmed"
    REJECTED = 3, "Rejected"

    @classmethod
    def get_label(cls, value):
        """Return the API string for a given state value."""
        member = value if isinstance(value, cls) else cls(value)
        api_values = {
            cls.WAITING: "waiting_for_confirmation",
            cls.CONFIRMED: "confirmed",
            cls.REJECTED: "rejected",
        }
        if member in api_values:
            return api_values[member]
        return str(value)


class BankAccount(BaseModel):
    """Own bank account the customers pay to, linked to payment methods / invoices."""

    name = models.CharField(max_length=100, unique=True)
    account_number = models.CharField(max_length=34, blank=True, default="")
    iban = models.CharField(max_length=34, blank=True, default="")
    bank_code = models.CharField(max_length=10, blank=True, default="")
    bank_name = models.CharField(max_length=100, blank=True, default="")
    swift = models.CharField(max_length=11, blank=True, default="")
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="CZK")
    note = models.TextField(blank=True, default="")

    class Meta(BaseModel.Meta):
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class InvoicePaymentMethod(BaseModel):
    name = models.CharField(max_length=100, unique=True)
    bank_account = models.ForeignKey(
        BankAccount,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payment_methods",
    )

    class Meta(BaseModel.Meta):
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def resolve(cls, name: str | None) -> "InvoicePaymentMethod | None":
        """Get or create a payment method by name; blank name means none."""
        normalized_name = (name or "").strip()
        if not normalized_name:
            return None
        return cls.objects.get_or_create(name=normalized_name)[0]


class InvoiceEmailStatus(models.TextChoices):
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"


class Invoice(BaseModel):
    customer = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="customer_invoices",
    )
    supplier = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="supplier_invoices",
    )
    code = models.CharField(max_length=50, null=False, unique=True)
    issued_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    payment_method = models.ForeignKey(
        InvoicePaymentMethod,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invoices",
    )
    # overrides the account of the payment method
    bank_account = models.ForeignKey(
        BankAccount,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="invoices",
    )
    external_code = models.CharField(max_length=50, null=True, blank=True)
    taxable_supply_date = models.DateField(null=True, blank=True)
    paid_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="CZK")
    note = models.TextField(null=True, blank=True)
    # free-text list of the invoiced order codes, printed on the invoice
    codes = models.TextField(null=True, blank=True)
    document = models.FileField(
        upload_to=invoice_document_upload_to,
        null=True,
        blank=True,
        validators=[FileExtensionValidator(allowed_extensions=["pdf"])],
    )
    # the item rows were corrected by hand, i.e. they may differ from the orders
    is_manually_edited = models.BooleanField(default=False)
    # outcome of the last e-mail delivery, null = never attempted
    email_status = models.CharField(
        max_length=10, choices=InvoiceEmailStatus.choices, null=True, blank=True
    )

    class Meta(BaseModel.Meta):
        ordering = ["-issued_date", "-created"]

    def __str__(self) -> str:
        return self.code

    @property
    def status(self) -> str:
        """Derived lifecycle: paid > confirmed (DUZP set) > awaiting confirmation."""
        if self.paid_date is not None:
            return "paid"
        if self.taxable_supply_date is not None:
            return "confirmed"
        return "awaiting_confirmation"

    @property
    def effective_bank_account(self) -> "BankAccount | None":
        """Invoice override, else the account of the payment method."""
        if self.bank_account_id:
            return self.bank_account
        return self.payment_method.bank_account if self.payment_method else None


class InvoiceItem(BaseModel):
    """
    Item row of an outbound invoice. A frozen copy of the order row taken when the
    invoice is created: the invoice goes to the customer, so from then on it is fully
    detached from the order and the product (both may change, the invoice must not).
    Prices are exact to 2 decimal places and `total_price` is the authority of the row.
    """

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    index = models.PositiveIntegerField(default=0)
    # provenance only - nothing is ever re-derived from these
    order_code = models.CharField(max_length=50, null=True, blank=True)
    source_item = models.ForeignKey(
        "warehouse.OutboundOrderItem",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="invoice_items",
    )
    product_code = models.CharField(max_length=255)
    product_name = models.CharField(max_length=255)
    unit = models.CharField(max_length=50, null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=4)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    total_price = models.DecimalField(max_digits=16, decimal_places=2)
    # goods taken back from the customer: subtracted from the invoice total
    is_returned = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        ordering = ["index", "created", "pk"]

    def __str__(self) -> str:
        return f"{self.invoice_id}/{self.product_code}"


class InboundOrder(BaseModel):
    """
    PURCHASE order: WE buy goods FROM a supplier (CZ UI: "Vydané objednávky" -
    orders *issued* by us). Goods come IN to our warehouse, hence "inbound":
    receiving/put-away happens via `InboundWarehouseOrder` (příjemka).

    - `supplier` is the party we buy from (`customer` is us, the ghost/self customer).
    - Not to be confused with `OutboundOrder`, the sales order a client places with us.
    - Single table, no calculation (draft) concept: drafts are listed together
      with the other states.
    """

    code = models.CharField(max_length=50, null=False, unique=True)
    external_code = models.CharField(
        max_length=50, null=True, blank=True
    )  # todo: add unique constraint
    description = models.TextField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inbound_orders",
    )
    customer = models.ForeignKey(
        Customer,
        null=False,
        on_delete=models.SET_DEFAULT,
        related_name="inbound_orders_as_customer",
        default=Customer.get_self_or_ghost_customer,
    )
    supplier = models.ForeignKey(
        Customer,
        null=False,
        on_delete=models.SET_DEFAULT,
        related_name="inbound_orders_as_supplier",
        default=Customer.get_ghost_customer,
    )
    items: QuerySet["InboundOrderItem"]

    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="CZK")
    state = models.PositiveIntegerField(
        choices=InboundOrderState.choices,
        default=InboundOrderState.DRAFT,
    )

    warehouse_orders: "QuerySet[InboundWarehouseOrder]"
    credit_notes: "QuerySet[CreditNoteToSupplier]"

    requested_delivery_date = models.DateTimeField(null=True, blank=True)
    cancelled_date = models.DateTimeField(null=True, blank=True)
    received_date = models.DateTimeField(null=True, blank=True)
    completed_date = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta(BaseModel.Meta):
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"{self.code} | {self.supplier.name}"

    @property
    def warehouse_order_code(self) -> str | None:
        warehouse_order = getattr(self, "warehouse_order", None)
        if warehouse_order:
            return warehouse_order.code
        return None


class InboundOrderItem(BaseModel):
    """Incoming order"""

    stock_product = models.ForeignKey(
        StockProduct, null=False, on_delete=models.PROTECT
    )
    amount = models.DecimalField(max_digits=10, decimal_places=4, null=False)
    order = models.ForeignKey(
        InboundOrder,
        null=False,
        blank=False,
        on_delete=models.CASCADE,
        related_name="items",
    )
    index = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=4, default=Decimal("0")
    )
    total_price = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    # ISO 3166-1 alpha-2, null = unknown. Defaults to the supplier country in the UI.
    origin_country = models.CharField(max_length=2, null=True, blank=True)
    # Certified goods: a certification (with its batch) has to be supplied
    # before the order can be submitted.
    requires_certification = models.BooleanField(default=False)
    certification = models.ForeignKey(
        "warehouse.Certification",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inbound_order_items",
    )
    # Batch created along with the certification, pre-filled on goods receipt.
    batch = models.ForeignKey(
        "warehouse.Batch",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inbound_order_items",
    )

    class Meta(BaseModel.Meta):
        ordering = ["index", "created"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "index"], name="unique_inbound_order_item_order_index"
            )
        ]

    def __str__(self):
        return f"{self.amount} × {self.stock_product.name}"


class OutboundOrder(BaseModel):
    """
    SALES order: a CLIENT buys goods FROM us (CZ UI: "Přijaté objednávky" -
    orders *received* by us). Goods go OUT of our warehouse, hence "outbound":
    picking/shipping happens via `OutboundWarehouseOrder` (výdejka).

    - `customer` is the buyer (`supplier` is us, the ghost/self customer).
    - Not to be confused with `InboundOrder`, the purchase order we place with a supplier.
    - Starts as SUBMITTED, either created directly or mirrored 1:1 from an
      `OutboundCalculation` (`OutboundCalculation.order`). Confirming it
      (transition to PICKING) creates the warehouse order.
    """

    code = models.CharField(max_length=50, null=False, unique=True)
    external_code = models.CharField(
        max_length=50, null=True, blank=True
    )  # todo: add unique constraint
    description = models.TextField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="outbound_orders",
    )

    supplier = models.ForeignKey(
        Customer,
        null=False,
        on_delete=models.SET_DEFAULT,
        related_name="outbound_orders_as_customer",
        default=Customer.get_self_or_ghost_customer,
    )
    customer = models.ForeignKey(
        Customer,
        null=False,
        on_delete=models.SET_DEFAULT,
        related_name="outbound_orders_as_supplier",
        default=Customer.get_ghost_customer,
    )
    # Where to ship / whom to invoice within `customer` (e.g. one of many shops).
    # Always a contact of `customer`; null = not specified.
    contact = models.ForeignKey(
        ContactPerson,
        null=True,
        blank=True,
        default=None,
        on_delete=models.SET_NULL,
        related_name="outbound_orders",
    )
    items: QuerySet["OutboundOrderItem"]

    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="CZK")
    # `currency` above is always the BASE currency (what everything is calculated
    # in). The document currency is what the customer sees / is invoiced in; the
    # exchange rate (base per 1 document currency) is frozen when it is set.
    document_currency = models.CharField(
        max_length=3, choices=CURRENCY_CHOICES, default="CZK"
    )
    exchange_rate = models.DecimalField(
        max_digits=18, decimal_places=8, default=Decimal("1")
    )
    state = models.PositiveIntegerField(
        choices=OutboundOrderState.choices,
        default=OutboundOrderState.SUBMITTED,
    )

    warehouse_orders: "QuerySet[OutboundWarehouseOrder]"
    # receipts of goods taken back from the customer ("vratka")
    return_warehouse_orders: "QuerySet[InboundWarehouseOrder]"
    credit_notes: "QuerySet[CreditNoteToCustomer]"
    calculation: "OutboundCalculation | None"

    requested_delivery_date = models.DateTimeField(null=True, blank=True)
    cancelled_date = models.DateTimeField(null=True, blank=True)
    fulfilled_date = models.DateTimeField(null=True, blank=True)
    # walk-in sale ("rychlý prodej"): created + confirmed at once, picked while
    # items are added, closed manually
    is_quick = models.BooleanField(default=False)
    # When the order should leave the warehouse (delivery date minus the carrier's lead
    # time in working days). Derived, kept in sync by `ExpeditionDateService`; stored
    # so that lists can be sorted by it.
    planned_expedition_date = models.DateField(null=True, blank=True, db_index=True)

    class Meta(BaseModel.Meta):
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"{self.code} | {self.customer.name}"


class OutboundOrderItem(BaseModel):
    """Outgoing order item"""

    stock_product = models.ForeignKey(
        StockProduct, null=False, on_delete=models.PROTECT
    )
    amount = models.DecimalField(max_digits=10, decimal_places=4, null=False)
    order = models.ForeignKey(
        OutboundOrder,
        null=False,
        blank=False,
        on_delete=models.CASCADE,
        related_name="items",
    )
    index = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=4, default=Decimal("0")
    )
    total_price = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    # Exact amounts in the order's document currency (as entered by the sales person),
    # frozen - never re-derived from the rate. Null = order is in the base currency.
    document_unit_price = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    document_total_price = models.DecimalField(
        max_digits=16, decimal_places=4, null=True, blank=True
    )
    desired_package_type = models.ForeignKey(
        PackageType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_order_items",
    )
    desired_batch = models.ForeignKey(
        "warehouse.Batch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_order_items",
    )
    note = models.TextField(null=True, blank=True)
    # ISO 3166-1 alpha-2 - the buyer wants goods from this country (not enforced when picking)
    required_origin_country = models.CharField(max_length=2, null=True, blank=True)
    # "vratka": the goods of this row were taken back from the customer. Such a row
    # is never picked, it is subtracted from the order totals and margin.
    is_returned = models.BooleanField(default=False)
    returned_from = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="returned_items",
        help_text="Sold row this returned row takes goods back from",
    )
    return_receipt = models.ForeignKey(
        "warehouse.InboundWarehouseOrder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="returned_order_items",
        help_text="Receipt (příjemka) the returned goods are received with",
    )

    class Meta(BaseModel.Meta):
        ordering = ["index", "created"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "index"], name="unique_outbound_order_item_order_index"
            )
        ]

    def __str__(self):
        return f"{self.amount} × {self.stock_product.name}"


class OutboundCalculationQuerySet(models.QuerySet["OutboundCalculation"]):
    def active(self) -> "OutboundCalculationQuerySet":
        """Calculations that were not (soft) deleted."""
        return self.filter(is_deleted=False)


class OutboundCalculation(BaseModel):
    """
    Offer for a client (the pre-stage of an `OutboundOrder`, i.e. a sales order).

    Mirrors the header of `OutboundOrder` but has its own tables and only two
    states (open/closed) and no warehouse/invoice side. Once the buyer confirms the
    deal it is flipped over to an order (`order`), which is an independent 1:1 copy:
    the calculation stays untouched (just closed).

    Deleting is soft (`is_deleted`), so calculations are never lost.
    """

    code = models.CharField(max_length=50, null=False, unique=True)
    external_code = models.CharField(max_length=50, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)

    supplier = models.ForeignKey(
        Customer,
        null=False,
        on_delete=models.SET_DEFAULT,
        related_name="outbound_calculations_as_customer",
        default=Customer.get_self_or_ghost_customer,
    )
    customer = models.ForeignKey(
        Customer,
        null=False,
        on_delete=models.SET_DEFAULT,
        related_name="outbound_calculations_as_supplier",
        default=Customer.get_ghost_customer,
    )
    contact = models.ForeignKey(
        ContactPerson,
        null=True,
        blank=True,
        default=None,
        on_delete=models.SET_NULL,
        related_name="outbound_calculations",
    )
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="CZK")
    # `currency` above is always the BASE currency (what everything is calculated
    # in). The document currency is what the customer sees / is invoiced in; the
    # exchange rate (base per 1 document currency) is frozen when it is set.
    document_currency = models.CharField(
        max_length=3, choices=CURRENCY_CHOICES, default="CZK"
    )
    exchange_rate = models.DecimalField(
        max_digits=18, decimal_places=8, default=Decimal("1")
    )
    state = models.PositiveIntegerField(
        choices=OutboundCalculationState.choices,
        default=OutboundCalculationState.OPEN,
    )
    requested_delivery_date = models.DateTimeField(null=True, blank=True)

    # the order created from this calculation (null = not flipped over yet)
    order = models.OneToOneField(
        OutboundOrder,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calculation",
    )
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_date = models.DateTimeField(null=True, blank=True)

    items: QuerySet["OutboundCalculationItem"]
    objects = OutboundCalculationQuerySet.as_manager()

    class Meta(BaseModel.Meta):
        ordering = ["-created"]

    def __str__(self) -> str:
        return f"{self.code} | {self.customer.name}"


class OutboundCalculationItem(BaseModel):
    """Calculation item, field-for-field the same as `OutboundOrderItem`."""

    stock_product = models.ForeignKey(
        StockProduct, null=False, on_delete=models.PROTECT
    )
    amount = models.DecimalField(max_digits=10, decimal_places=4, null=False)
    calculation = models.ForeignKey(
        OutboundCalculation,
        null=False,
        blank=False,
        on_delete=models.CASCADE,
        related_name="items",
    )
    index = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=4, default=Decimal("0")
    )
    total_price = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    # Exact amounts in the order's document currency (as entered by the sales person),
    # frozen - never re-derived from the rate. Null = order is in the base currency.
    document_unit_price = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    document_total_price = models.DecimalField(
        max_digits=16, decimal_places=4, null=True, blank=True
    )
    desired_package_type = models.ForeignKey(
        PackageType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_calculation_items",
    )
    desired_batch = models.ForeignKey(
        "warehouse.Batch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outbound_calculation_items",
    )
    note = models.TextField(null=True, blank=True)
    # ISO 3166-1 alpha-2 - the buyer wants goods from this country (not enforced when picking)
    required_origin_country = models.CharField(max_length=2, null=True, blank=True)

    class Meta(BaseModel.Meta):
        ordering = ["index", "created"]
        constraints = [
            models.UniqueConstraint(
                fields=["calculation", "index"],
                name="unique_outbound_calculation_item_index",
            )
        ]

    def __str__(self):
        return f"{self.amount} × {self.stock_product.name}"


class BaseCreditNote(BaseModel):
    """Tax document (dobropis), detached from the warehouse documents it refers to."""

    code = models.CharField(max_length=50, null=False, unique=True)
    reason = models.TextField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    state = models.PositiveIntegerField(
        choices=CreditNoteState.choices,
        default=CreditNoteState.WAITING,
    )
    # null while waiting / rejected, set when the note gets confirmed
    confirmed_date = models.DateField(null=True, blank=True)

    class Meta:
        abstract = True


class BaseCreditNoteItem(BaseModel):
    stock_product = models.ForeignKey(
        StockProduct, null=False, on_delete=models.PROTECT
    )
    amount = models.DecimalField(max_digits=10, decimal_places=4, null=False)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=4, default=Decimal("0")
    )
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=DEFAULT_TAX_RATE
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.amount} × {self.stock_product.name}"


class CreditNoteToSupplier(BaseCreditNote):
    """Credit note received from a supplier (DP), N:1 to the purchase order."""

    order = models.ForeignKey(
        InboundOrder, on_delete=models.CASCADE, related_name="credit_notes"
    )
    warehouse_order = models.ForeignKey(
        "warehouse.InboundWarehouseOrder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="supplier_credit_notes",
        help_text="Receipt (příjemka) the goods were discarded from",
    )

    items: QuerySet["CreditNoteToSupplierItem"]


class CreditNoteToSupplierItem(BaseCreditNoteItem):
    """Credit note item (returning back to suppliers)"""

    credit_note = ForeignKey(
        CreditNoteToSupplier,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="items",
    )


class CreditNoteToCustomer(BaseCreditNote):
    """Credit note issued to a customer (DV), N:1 to the sales order."""

    order = models.ForeignKey(
        OutboundOrder, on_delete=models.CASCADE, related_name="credit_notes"
    )
    warehouse_order = models.OneToOneField(
        "warehouse.InboundWarehouseOrder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="customer_credit_note",
        help_text="Receipt (příjemka) the returned goods came back with",
    )

    items: QuerySet["CreditNoteToCustomerItem"]


class CreditNoteToCustomerItem(BaseCreditNoteItem):
    """Credit note item (crediting customer)"""

    credit_note = ForeignKey(
        CreditNoteToCustomer,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="items",
    )
