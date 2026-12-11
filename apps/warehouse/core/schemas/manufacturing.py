from datetime import datetime
from typing import Literal

from ninja import Schema
from pydantic import Field

from .base import BaseSchema, BaseResponse
from .base_orders import (
    BaseOrder,
    OutboundWarehouseOrderBaseSchema,
    InboundWarehouseOrderBaseSchema,
)
from .certification_ref import CertificationRefSchema
from .country import CountryCode
from .product import ProductSchema


class ManufacturingOrderItemCreateSchema(Schema):
    in_product_code: str
    in_product_name: str
    in_amount: float
    out_product_code: str
    out_product_name: str
    out_amount: float
    index: int | None = None
    desired_package_type_name: str | None = None
    desired_batch_code: str | None = None
    required_origin_country: CountryCode | None = None


class ManufacturingOrderItemSchema(BaseSchema):
    id: int
    in_product: ProductSchema
    in_amount: float
    out_product: ProductSchema
    out_amount: float
    index: int
    desired_package_type_name: str | None = None
    desired_batch_code: str | None = None
    desired_batch_certification: CertificationRefSchema | None = None
    required_origin_country: str | None = None


class ManufacturingOrderOutboundOrderRefSchema(Schema):
    code: str
    customer_name: str


class ManufacturingOrderOutboundOrderLinkSchema(Schema):
    # None / empty string detaches the customer order
    outbound_order_code: str | None = None


class ManufacturingOrderCreateOrUpdateSchema(Schema):
    description: str | None = None
    note: str | None = None
    is_external: bool = False
    customer_code: str | None = None
    customer_name: str | None = None
    supplier_code: str | None = None
    supplier_name: str | None = None
    outbound_order_code: str | None = None


class ManufacturingOrderTransitionSchema(Schema):
    action: Literal["next", "cancel"] = "next"
    # print the příjemka created on the start of production: None = global setting
    print: bool | None = None


class ManufacturingOrderWarehouseOrderBaseSchema(BaseSchema):
    code: str
    state: str
    manufacturing_order_code: str


class ManufacturingOrderSchema(BaseOrder):
    description: str | None = None
    note: str | None = None
    is_external: bool
    outbound_order: ManufacturingOrderOutboundOrderRefSchema | None = None
    cancelled_date: datetime | None = None
    completed_date: datetime | None = None
    items: list[ManufacturingOrderItemSchema] = Field(default_factory=list)
    outbound_warehouse_orders: list[OutboundWarehouseOrderBaseSchema] = Field(
        default_factory=list
    )
    inbound_warehouse_orders: list[InboundWarehouseOrderBaseSchema] = Field(
        default_factory=list
    )
    # set on a transition when the příjemka could not be auto-printed
    print_warning: str | None = None


class GetManufacturingOrderResponse(BaseResponse):
    data: ManufacturingOrderSchema


class CreateManufacturingOrderItemResponse(BaseResponse):
    data: ManufacturingOrderItemSchema
