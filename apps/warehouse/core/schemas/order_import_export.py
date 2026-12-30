"""
File format of the single-order JSON export/import.

Related objects are referenced by natural keys (codes / names), never by DB ids.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from apps.warehouse.core.schemas.country import CountryCode
from apps.warehouse.models.currency import CURRENCY_CHOICES

FORMAT_VERSION = 1

Kind = Literal["outbound_order", "outbound_calculation", "inbound_order"]

_Amount = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=4)]
_UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=4)]
_TotalPrice = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4)]
_DocUnitPrice = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]
_DocTotalPrice = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4)]
_ExchangeRate = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=8)]


def _check_currency(value: str) -> str:
    if value not in {code for code, _ in CURRENCY_CHOICES}:
        raise ValueError(f"unknown currency '{value}'")
    return value


_Currency = Annotated[str, AfterValidator(_check_currency)]


class _FileModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ExportedContactSchema(_FileModel):
    """Contacts have no code: matched by the order's customer + the name."""

    first_name: str
    last_name: str


class ExportedOutboundItemSchema(_FileModel):
    product_code: str
    amount: _Amount
    unit_price: _UnitPrice = Decimal("0")
    total_price: _TotalPrice = Decimal("0")
    document_unit_price: _DocUnitPrice | None = None
    document_total_price: _DocTotalPrice | None = None
    package_type: str | None = None
    batch_code: str | None = None
    note: str | None = None
    required_origin_country: CountryCode | None = None


class ExportedInboundItemSchema(_FileModel):
    product_code: str
    amount: _Amount
    unit_price: _UnitPrice = Decimal("0")
    total_price: _TotalPrice = Decimal("0")
    requires_certification: bool = False
    origin_country: CountryCode | None = None


class _ExportedHeaderSchema(_FileModel):
    format_version: int = FORMAT_VERSION
    external_code: str | None = None
    description: str | None = None
    note: str | None = None
    currency: _Currency
    customer_code: str
    supplier_code: str
    requested_delivery_date: datetime | None = None


class ExportedOutboundDocumentSchema(_ExportedHeaderSchema):
    """Shared by `OutboundOrder` and `OutboundCalculation`."""

    kind: Literal["outbound_order", "outbound_calculation"]
    document_currency: _Currency
    exchange_rate: _ExchangeRate = Decimal("1")
    contact: ExportedContactSchema | None = None
    items: list[ExportedOutboundItemSchema] = []


class ExportedInboundOrderSchema(_ExportedHeaderSchema):
    kind: Literal["inbound_order"] = "inbound_order"
    items: list[ExportedInboundItemSchema] = []
