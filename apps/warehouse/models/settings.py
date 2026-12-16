from decimal import Decimal

from django.db import models

from .base import BaseModel
from .currency import CURRENCY_CHOICES


class CodeSequence(models.TextChoices):
    """How often the sequential part of generated document codes restarts"""

    MONTHLY = "monthly", "Monthly"  # OP2026110003 -> OP + YYYY + MM + 4 digits
    YEARLY = "yearly", "Yearly"  # OP202600003  -> OP + YYYY + 5 digits


# Currencies the app can do business in. Base currency is one of them, the rest can
# be used as a customer's invoicing currency (needs an exchange rate to the base one).
SUPPORTED_CURRENCIES = ["CZK", "EUR", "PLN"]
DEFAULT_BASE_CURRENCY = "CZK"


class GlobalSettings(BaseModel):
    """Application wide settings - singleton, always use `GlobalSettings.load()`"""

    # Smallest value an outbound order item may have. 0 = no minimum.
    minimum_item_value = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )

    # Lowest allowed profit of an outbound order / item, as přirážka (markup on top of
    # the purchase price, in %). Marže is derived from it. 0 = no guard.
    minimum_markup_percent = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0")
    )

    # Multiplier turning a (new) purchase price into the suggested selling price,
    # e.g. 1.25 = purchase price + 25 %. 0 = not configured (no suggestion).
    selling_price_coefficient = models.DecimalField(
        max_digits=8, decimal_places=4, default=Decimal("0")
    )

    # Carrier lead time (working days) of shipping types that have none of their own
    default_delivery_days = models.PositiveIntegerField(default=1)

    # Numbering schema of newly generated order codes
    code_sequence = models.CharField(
        max_length=10,
        choices=CodeSequence.choices,
        default=CodeSequence.YEARLY,
    )

    # The currency the company does its taxes in. Everything (valuation, analytics,
    # stock) is calculated in it, other currencies only exist as a label + frozen
    # amounts on outbound documents.
    base_currency = models.CharField(
        max_length=3, default=DEFAULT_BASE_CURRENCY, choices=CURRENCY_CHOICES
    )

    # Print the příjemka on the creating user's default document printer as soon as it
    # is created (the user can override it per creation).
    auto_print_goods_receipt = models.BooleanField(default=False)

    # The company logo, printed on the documents. Single source of truth: uploading a
    # new one replaces (and deletes) the previous file.
    logo = models.ImageField(upload_to="logo/", null=True, blank=True)

    class Meta(BaseModel.Meta):
        verbose_name_plural = "Global settings"

    def __str__(self) -> str:
        return "Global settings"

    @classmethod
    def load(cls) -> "GlobalSettings":
        return cls.objects.get_or_create(pk=1)[0]


class CurrencyRate(BaseModel):
    """
    User defined (stable) exchange rate of a foreign currency to the base currency,
    e.g. the yearly rate issued by the central bank.

    `rate` = how many units of the base currency one unit of `currency` costs
    (EUR -> CZK: 25.00). Orders freeze the rate they were created with, so changing
    it only affects documents created later.
    """

    currency = models.CharField(max_length=3, unique=True, choices=CURRENCY_CHOICES)
    rate = models.DecimalField(max_digits=18, decimal_places=8)

    class Meta(BaseModel.Meta):
        ordering = ["currency"]

    def __str__(self) -> str:
        return f"{self.currency}: {self.rate}"


class EmailSecurity(models.TextChoices):
    NONE = "none", "None"
    STARTTLS = "starttls", "STARTTLS"  # usually port 587
    SSL = "ssl", "SSL/TLS"  # usually port 465


class EmailAccount(BaseModel):
    """
    Outgoing mail (SMTP) account. Any number of them, exactly one is the default
    (used by templates without an account of their own).
    The account counts as configured as soon as it has a host and a sender address.

    NOTE: the password is stored as plain text (the app has to present it to the
    SMTP server), so it is never returned by the API - only `has_password`.
    """

    name = models.CharField(max_length=255, unique=True)
    host = models.CharField(max_length=255, blank=True, default="")
    port = models.PositiveIntegerField(default=587)
    username = models.CharField(max_length=255, blank=True, default="")
    password = models.CharField(max_length=255, blank=True, default="")
    security = models.CharField(
        max_length=10, choices=EmailSecurity.choices, default=EmailSecurity.STARTTLS
    )
    # seconds
    timeout = models.PositiveIntegerField(default=30)
    from_email = models.CharField(max_length=254, blank=True, default="")
    from_name = models.CharField(max_length=255, blank=True, default="")
    reply_to = models.CharField(max_length=254, blank=True, default="")
    is_default = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="unique_default_email_account",
            )
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.from_email)


class EmailGate(models.TextChoices):
    """Places of the app that send a document by e-mail (see `GateEmailService`)"""

    INBOUND_ORDER = "inbound_order", "Potvrzení objednávky (OV)"
    OFFER = "offer", "Nabídka (N)"
    OUTBOUND_ORDER = "outbound_order", "Potvrzení objednávky (OP)"
    DELIVERY_NOTE = "delivery_note", "Dodací list (OP)"
    INVOICE = "invoice", "Faktura"


class EmailTemplate(BaseModel):
    """
    Defaults of the e-mail sent at a gate. No row => the built-in defaults of the
    gate. The send dialog is prefilled from these, the user may still edit it.
    Subject and body may use the placeholders of the gate, e.g. `{code}`.
    """

    gate = models.CharField(max_length=32, choices=EmailGate.choices, unique=True)
    # automatic gates only: off = the action is done without any dialog / e-mail
    enabled = models.BooleanField(default=True)
    subject = models.CharField(max_length=255, blank=True, default="")
    body = models.TextField(blank=True, default="")
    # blank = the default account
    account = models.ForeignKey(
        EmailAccount, null=True, blank=True, on_delete=models.SET_NULL
    )
    # False = legacy plain text, converted to HTML when read / sent
    body_is_html = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"E-mail template: {self.gate}"
