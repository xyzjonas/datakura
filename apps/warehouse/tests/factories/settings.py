from decimal import Decimal

import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.settings import (
    CurrencyRate,
    EmailGate,
    EmailAccount,
    EmailTemplate,
    GlobalSettings,
)


class GlobalSettingsFactory(DjangoModelFactory):
    class Meta:
        model = GlobalSettings
        django_get_or_create = ("pk",)

    pk = 1
    minimum_item_value = Decimal("0")
    minimum_markup_percent = Decimal("0")
    selling_price_coefficient = Decimal("0")
    base_currency = "CZK"


class CurrencyRateFactory(DjangoModelFactory):
    class Meta:
        model = CurrencyRate
        django_get_or_create = ("currency",)

    currency = "EUR"
    rate = Decimal("25")


class EmailAccountFactory(DjangoModelFactory):
    class Meta:
        model = EmailAccount

    name = factory.Sequence(lambda n: f"Account {n}")
    host = "smtp.example.com"
    port = 587
    username = "mailer"
    password = "secret"
    security = "starttls"
    timeout = 30
    from_email = "datakura@example.com"
    from_name = "Datakura"
    reply_to = ""
    is_default = False

    class Params:
        default = factory.Trait(is_default=True)


class EmailTemplateFactory(DjangoModelFactory):
    class Meta:
        model = EmailTemplate
        django_get_or_create = ("gate",)

    gate = EmailGate.OFFER
    enabled = True
    subject = "Custom {code}"
    body = "Hello {customer}"
    account = None
