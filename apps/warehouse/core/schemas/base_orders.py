from datetime import date, datetime
from enum import StrEnum

from apps.warehouse.core.schemas.base import BaseSchema
from apps.warehouse.core.schemas.customer import CustomerBaseSchema
from apps.warehouse.core.schemas.product import ProductSchema


class CreditNoteItemSchema(BaseSchema):
    id: int
    product: ProductSchema
    amount: float
    unit_price: float
    tax_rate: float
    # rounded to the cent, the note total is the plain sum of these
    total_price: float


# class InboundOrderBaseSchema(BaseSchema):
#     code: str
#     external_code: str | None = None
#     description: str | None = None
#     note: str | None = None
#     supplier: CustomerSchema
#     currency: str
#     state: str
#     warehouse_order_codes: list[str] = []
#     requested_delivery_date: datetime | None = None
#     cancelled_date: datetime | None = None
#     received_date: datetime | None = None


class InboundWarehouseOrderBaseSchema(BaseSchema):
    code: str
    order_code: str
    state: str
    parent_order: "InboundWarehouseOrderBaseSchema | None" = None
    child_orders: list["InboundWarehouseOrderBaseSchema"] = []


class OrderType(StrEnum):
    Manufacturing = "Manufacturing"
    Inbound = "Inbound"
    Outbound = "Outbound"


class BaseOrder(BaseSchema):
    code: str
    type: OrderType
    customer: CustomerBaseSchema
    supplier: CustomerBaseSchema
    state: str
    currency: str


# class OutboundOrderBaseSchema(BaseOrder):
#     external_code: str | None = None
#     description: str | None = None
#     note: str | None = None
#     customer: CustomerSchema
#     currency: str
#     state: str
#     warehouse_order_codes: list[str] = []
#     requested_delivery_date: datetime | None = None
#     cancelled_date: datetime | None = None
#     fulfilled_date: datetime | None = None


class OutboundWarehouseOrderBaseSchema(BaseSchema):
    code: str
    order_code: str
    state: str
    # belongs to a quick sale (rychlý prodej)
    is_quick: bool = False
    # when the issue note got completed (null = not completed yet)
    completed_date: datetime | None = None
    parent_order: "OutboundWarehouseOrderBaseSchema | None" = None
    child_orders: list["OutboundWarehouseOrderBaseSchema"] = []


class CreditNoteDirection(StrEnum):
    ISSUED = "issued"  # to a customer (DV)
    RECEIVED = "received"  # from a supplier (DP)


class CreditNoteBaseSchema(BaseSchema):
    code: str
    direction: CreditNoteDirection
    reason: str | None = None
    note: str | None = None
    state: str
    # set while confirmed only
    confirmed_date: date | None = None
    items: list[CreditNoteItemSchema]
    total_price: float
    total_price_with_tax: float


# class ManufacturingOrderBaseSchema(BaseSchema):
#     code: str
#     description: str | None = None
#     note: str | None = None
#     state: str
#     is_external: bool
#     customer: CustomerSchema | None = None
#     supplier: CustomerSchema | None = None
#     cancelled_date: datetime | None = None
#     completed_date: datetime | None = None
