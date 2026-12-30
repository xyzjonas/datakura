from django.contrib.auth.models import User
from django.core.validators import EmailValidator
from django.db import connection, models
from django.db.models import Q, QuerySet

from .base import BaseModel
from .currency import CURRENCY_CHOICES


STATE_CHOICES = [
    ("CZ", "Czech Republic"),
    ("SK", "Slovakia"),
    # Add more countries as needed
]


class CustomerGroup(BaseModel):
    """Customer group classification"""

    code = models.CharField(max_length=100, unique=True, null=False)
    name = models.CharField(max_length=255, null=False)

    def __str__(self):
        return self.name


GHOST_CUSTOMER_CODE = "ghost-customer"
# Highest possible 32-bit key keeps the low ids free for imported legacy customers
GHOST_CUSTOMER_ID = 2**31 - 1


class Customer(BaseModel):
    """Main customer model"""

    PRICE_TYPE_CHOICES = [
        ("FIRMY", "Companies"),
        # Add more price types as needed
    ]

    CUSTOMER_TYPE_CHOICES = [
        ("FIRMA", "Company"),
        ("OSOBA", "Person"),
        # Add more price types as needed
    ]

    # Basic Information
    name = models.CharField(max_length=255)
    email = models.EmailField(validators=[EmailValidator()], blank=True)
    # Billing addresses, comma separated (normalised by the API); invoices are mailed
    # here instead of `email` when set - see `EmailGate.INVOICE`.
    invoice_emails = models.CharField(max_length=500, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    code = models.CharField(max_length=50, unique=True)

    # Address
    street = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    state = models.CharField(max_length=50, choices=STATE_CHOICES, default="CZ")

    # Tax Information
    tax_identification = models.CharField(max_length=50, blank=True)
    identification = models.CharField(max_length=50, blank=True)

    # Business Settings
    customer_type = models.CharField(max_length=50, choices=CUSTOMER_TYPE_CHOICES)
    price_type = models.CharField(max_length=50, choices=PRICE_TYPE_CHOICES)
    invoice_due_days = models.IntegerField(default=14)
    block_after_due_days = models.IntegerField(default=30)
    is_self = models.BooleanField(default=False)
    # Admin hint about the main role of this customer. False (default) = buyer: mostly
    # appears on sales orders (`OutboundOrder`). True = supplier: mostly appears on
    # purchase orders (`InboundOrder`). Only drives what the customer detail shows.
    is_supplier = models.BooleanField(default=False)
    # Sales orders of this customer need the origin country of every item
    # (`OutboundOrderItem.required_origin_country`) before they go to the warehouse.
    requires_origin_country = models.BooleanField(default=False)
    # Rounding of order item value up to a minimum. When enabled, `minimum_item_value`
    # overrides the global one (null = use the global one), when disabled no minimum
    # applies to this customer at all.
    minimum_item_value_enabled = models.BooleanField(default=True)
    minimum_item_value = models.DecimalField(
        max_digits=12, decimal_places=4, null=True, blank=True
    )

    # The customer orders by its own product codes: every item of its outbound orders
    # needs a `CustomerProductCode` (order can't be confirmed otherwise) and only
    # these codes are shown/printed to the customer.
    requires_own_codes = models.BooleanField(default=False)

    # Mail the customer (as the supplier of an inbound order, OV) a confirmation of the
    # order once it is finally confirmed - see `EmailGate.INBOUND_ORDER`.
    requires_order_email = models.BooleanField(default=False)

    # Invoicing currency override (e.g. EUR when selling abroad). Null = the base
    # currency of the app (`GlobalSettings.base_currency`).
    currency = models.CharField(
        max_length=3, choices=CURRENCY_CHOICES, null=True, blank=True, default=None
    )

    # Agreements
    data_collection_agreement = models.BooleanField(default=False)
    marketing_data_use_agreement = models.BooleanField(default=False)

    # Status Fields
    is_valid = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)

    # Relationships
    owner = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_customers",
    )
    responsible_user = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responsible_for",
    )
    customer_group = models.ForeignKey(
        CustomerGroup,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="customers",
    )
    discount_group = models.ForeignKey(
        "warehouse.PriceGroup",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="discount_customers",
    )
    default_payment_method = models.ForeignKey(
        "warehouse.InvoicePaymentMethod",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="default_for_customers",
    )
    # prefilled on the shipping of every NEW sales order (existing ones stay untouched)
    default_shipping_type = models.ForeignKey(
        "warehouse.ShippingType",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="default_for_customers",
    )
    contacts: QuerySet["ContactPerson"]

    # Additional Fields
    note = models.TextField(blank=True, null=True)
    register_information = models.TextField(blank=True, null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["is_self"],
                condition=Q(is_self=True, is_deleted=False),
                name="warehouse_single_self_customer",
            )
        ]

    def __str__(self):
        return self.name

    def get_full_address(self):
        """Return formatted full address"""
        parts = [self.street, f"{self.postal_code} {self.city}".strip(), self.state]
        return ", ".join(filter(None, parts))

    @staticmethod
    def _table_matches_model() -> bool:
        with connection.cursor() as cursor:
            columns = {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, Customer._meta.db_table
                )
            }
        return {field.column for field in Customer._meta.concrete_fields} <= columns

    @staticmethod
    def get_ghost_customer():
        # Historic migrations (0077) call this as a field default against a table that
        # may predate the current Customer columns, so the row can't be created/read
        # with the current model then. Nothing references the ghost row at that point.
        if not Customer._table_matches_model():
            return GHOST_CUSTOMER_ID
        grp, _ = CustomerGroup.objects.get_or_create(name="default")
        return Customer.objects.get_or_create(
            name="N/A",
            code=GHOST_CUSTOMER_CODE,
            defaults={
                "id": GHOST_CUSTOMER_ID,
                "customer_group_id": grp.id,
            },
        )[0].id

    @staticmethod
    def get_self_or_ghost_customer():
        """Default party for the side of an order that is always "us" (our firm).

        Falls back to the ghost customer while no active self customer is set up.
        """
        self_id = (
            Customer.objects.filter(is_self=True, is_deleted=False)
            .values_list("id", flat=True)
            .first()
        )
        return self_id if self_id is not None else Customer.get_ghost_customer()


class ContactPerson(BaseModel):
    """Contact person associated with customer"""

    # Name components
    title_pre = models.CharField(max_length=50, blank=True, null=True)
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True, null=True)
    last_name = models.CharField(max_length=100)
    title_post = models.CharField(max_length=50, blank=True, null=True)

    # Contact information
    email = models.EmailField(validators=[EmailValidator()], blank=True)
    phone = models.CharField(max_length=50, blank=True)
    birth_date = models.DateField(null=True, blank=True)

    # Address (Person can have their own address)
    street = models.CharField(max_length=255, blank=True, null=True)
    city = models.CharField(max_length=100, blank=True, null=True)
    postal_code = models.CharField(max_length=20, blank=True, null=True)
    state = models.CharField(max_length=2, choices=STATE_CHOICES, blank=True, null=True)

    # Relationships
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="contacts"
    )

    # Profile picture
    profile_picture_url = models.CharField(max_length=255, null=True, blank=True)

    # Status
    is_deleted = models.BooleanField(default=False)

    # Additional
    note = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name = "Customer contact"
        verbose_name_plural = "Customer contacts"
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return self.get_full_name()

    def get_full_name(self):
        """Return formatted full name with titles"""
        parts = [
            self.title_pre,
            self.first_name,
            self.middle_name,
            self.last_name,
            self.title_post,
        ]
        return " ".join(filter(None, parts))
