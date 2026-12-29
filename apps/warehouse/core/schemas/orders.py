from datetime import date, datetime
from typing import Annotated, Literal

from ninja import Schema
from pydantic import Field

from apps.warehouse.models.orders import InboundOrderState, OutboundOrderState
from .base import BaseSchema, PaginatedResponse, BaseResponse
from .base_orders import (
    InboundWarehouseOrderBaseSchema,
    OutboundWarehouseOrderBaseSchema,
    CreditNoteBaseSchema,
    BaseOrder,
)
from .certification import CertificationSchema
from .certification_ref import CertificationRefSchema
from .country import CountryCode
from .customer import ContactPersonSchema
from .invoice import InvoiceSchema
from .product import ProductSchema
from .shipping import OutboundOrderShippingSchema


# --- IncomingOrderItem Schemas --- #


class InboundOrderItemCreateSchema(Schema):
    product_code: str
    product_name: str
    amount: Annotated[float, Field(gt=0, lt=1_000_000)]
    total_price: Annotated[float, Field(ge=0, lt=100_000_000)]
    unit_price: float | None = None
    index: int | None = None
    requires_certification: bool = False
    origin_country: CountryCode | None = None


class InboundOrderItemSchema(BaseSchema):
    product: ProductSchema
    amount: float
    # purchase prices, omitted for non-admins
    unit_price: float | None = None
    total_price: float | None = None
    index: int
    requires_certification: bool = False
    origin_country: str | None = None
    certification: CertificationSchema | None = None
    batch_code: str | None = None


class InboundOrderCreateOrUpdateSchema(Schema):
    external_code: str | None = None
    description: str | None = None
    note: str | None = None
    currency: str
    supplier_code: str
    supplier_name: str
    state: InboundOrderState | None = None
    requested_delivery_date: datetime | None = None


class ReorderItemSchema(Schema):
    new_index: int


class InboundOrderTransitionSchema(Schema):
    action: Literal["next", "cancel", "rollback"] = "next"


class InboundOrderSchema(BaseOrder):
    external_code: str | None = None
    # another record of the same counterparty uses this external code (soft warning)
    duplicate_external_code: bool = False
    duplicate_external_codes: list[str] = Field(default_factory=list)
    description: str | None = None
    note: str | None = None
    currency: str
    warehouse_order_codes: list[str] = []
    requested_delivery_date: datetime | None = None
    cancelled_date: datetime | None = None
    received_date: datetime | None = None
    items: list[InboundOrderItemSchema] = Field(default_factory=list)
    state: str
    warehouse_orders: list[InboundWarehouseOrderBaseSchema] = Field(
        default_factory=list
    )
    credit_notes: list[CreditNoteBaseSchema] = Field(default_factory=list)
    invoice: InvoiceSchema | None = None


class GetInboundOrderResponse(BaseResponse):
    data: InboundOrderSchema


class GetInboundOrdersResponse(PaginatedResponse[InboundOrderSchema]): ...


class CreateInboundOrderItemResponse(BaseResponse):
    data: InboundOrderItemSchema


class OutboundOrderItemCreateSchema(Schema):
    product_code: str
    product_name: str
    amount: Annotated[float, Field(gt=0, lt=1_000_000)]
    # Item total in the BASE currency. Optional only for orders in a foreign currency,
    # where `document_total_price` is the source of truth.
    total_price: Annotated[float, Field(ge=0, lt=100_000_000)] | None = None
    # Item total in the document currency of the order (only for orders in a foreign
    # currency). Stored as entered, the base total is derived from it with the order's
    # frozen exchange rate.
    document_total_price: Annotated[float, Field(ge=0, lt=100_000_000)] | None = None
    unit_price: float | None = None
    index: int | None = None
    desired_package_type_name: str | None = None
    desired_batch_code: str | None = None
    note: str | None = None
    required_origin_country: CountryCode | None = None
    # the customer's own code of the product; (re)sets it for the customer when given
    customer_product_code: Annotated[str, Field(max_length=100)] | None = None


class OutboundOrderItemPricingDetailsSchema(Schema):
    base_price: float
    # cost data, omitted for non-admins
    avg_purchase_price: float | None = None
    suggested_unit_price: float
    selected_unit_price: float
    discount_percent: float | None = None
    reason: str | None = None
    source: str | None = None
    margin_amount: float | None = None
    margin_percent: float | None = None


class OutboundOrderItemSchema(BaseSchema):
    product: ProductSchema
    amount: float
    # base currency (all the calculations)
    unit_price: float
    total_price: float
    # document currency of the order (equals the base prices for base currency orders)
    document_unit_price: float
    document_total_price: float
    # what the customer keeps: the sold row minus the goods taken back (0 for a returned
    # row). Equals the row values when nothing was returned.
    kept_amount: float
    kept_total_price: float
    kept_document_total_price: float
    index: int
    desired_package_type_name: str | None = None
    desired_batch_code: str | None = None
    # certification of the required batch (a certified batch = certification requirement)
    desired_batch_certification: CertificationRefSchema | None = None
    note: str | None = None
    required_origin_country: str | None = None
    # the customer's own code of the product, if the customer has one set
    customer_product_code: str | None = None
    pricing_details: OutboundOrderItemPricingDetailsSchema | None = None
    # "vratka": goods taken back from the customer - never sold, subtracted from the totals
    is_returned: bool = False
    # index of the sold row this returned row takes the goods back from
    returned_from_index: int | None = None
    # amount of this (sold) row that was already taken back
    returned_amount: float = 0


class OutboundDocumentCreateOrUpdateSchema(Schema):
    """Header of an outbound order or calculation (both are written the same way)."""

    external_code: str | None = None
    description: str | None = None
    note: str | None = None
    # Currency the customer is invoiced in. null = the customer's currency override,
    # or the base currency. For an existing document null keeps the current one.
    document_currency: str | None = None
    customer_code: str
    customer_name: str
    # must be a (non-deleted) contact of `customer_code`; null = not specified
    contact_id: int | None = None
    requested_delivery_date: datetime | None = None


class OutboundOrderCreateOrUpdateSchema(OutboundDocumentCreateOrUpdateSchema):
    state: OutboundOrderState | None = None


class OutboundCalculationCreateOrUpdateSchema(OutboundDocumentCreateOrUpdateSchema): ...


class OutboundOrderTransitionSchema(Schema):
    action: Literal["next", "cancel"] = "next"


class OutboundOrderReturnItemSchema(Schema):
    item_index: int
    amount: Annotated[float, Field(gt=0, lt=1_000_000)]


class OutboundOrderReturnSchema(Schema):
    """Goods taken back from the customer: any amount of any (sold) row."""

    items: Annotated[list[OutboundOrderReturnItemSchema], Field(min_length=1)]
    # print the příjemka right away: None = follow the global setting
    print: bool | None = None


class OutboundCalculationTransitionSchema(Schema):
    action: Literal["close", "reopen"]


class OutboundDocumentSchema(BaseOrder):
    """Read model shared by outbound orders and calculations."""

    contact: ContactPersonSchema | None = None
    external_code: str | None = None
    # another record of the same counterparty uses this external code (soft warning)
    duplicate_external_code: bool = False
    duplicate_external_codes: list[str] = Field(default_factory=list)
    description: str | None = None
    note: str | None = None
    # base currency, all the calculations are made in
    currency: str
    # currency shown on the document / invoiced (the base one unless overridden)
    document_currency: str
    # base currency units per 1 document currency unit, frozen with the document
    exchange_rate: float
    requested_delivery_date: datetime | None = None
    items: list[OutboundOrderItemSchema] = Field(default_factory=list)
    state: str


class OutboundOrderSchema(OutboundDocumentSchema):
    # walk-in sale (rychlý prodej)
    is_quick: bool = False
    # code of the calculation this order was created from, if any
    calculation_code: str | None = None
    warehouse_order_codes: list[str] = []
    # manufacturing orders (výroba) made for this order
    manufacturing_order_codes: list[str] = []
    cancelled_date: datetime | None = None
    fulfilled_date: datetime | None = None
    # when the order should leave the warehouse (delivery date minus the carrier lead
    # time in working days); the actual (frozen) date once fulfilled; None if cancelled
    expedition_date: date | None = None
    expedition_date_actual: bool = False
    # set on a transition when the výdejka could not be auto-printed
    print_warning: str | None = None
    warehouse_orders: list[OutboundWarehouseOrderBaseSchema] = Field(
        default_factory=list
    )
    # receipts (příjemky) of the goods taken back from the customer
    return_warehouse_orders: list[InboundWarehouseOrderBaseSchema] = Field(
        default_factory=list
    )
    # one credit note per return
    credit_notes: list[CreditNoteBaseSchema] = Field(default_factory=list)
    invoice: InvoiceSchema | None = None
    shipping: OutboundOrderShippingSchema
    # derived from the items (amount x product unit weight)
    total_weight: float = 0


class OutboundCalculationSchema(OutboundDocumentSchema):
    # code of the order this calculation was flipped over to, if any
    order_code: str | None = None


class QuickOrderSchema(Schema):
    order_code: str
    warehouse_order_code: str


class QuickOrderCreateSchema(Schema):
    customer_code: str


class GetQuickOrderResponse(BaseResponse):
    data: QuickOrderSchema


class GetOutboundOrderResponse(BaseResponse):
    data: OutboundOrderSchema


class GetOutboundOrdersResponse(PaginatedResponse[OutboundOrderSchema]): ...


class CreateOutboundOrderItemResponse(BaseResponse):
    data: OutboundOrderItemSchema


class GetOutboundCalculationResponse(BaseResponse):
    data: OutboundCalculationSchema


class GetOutboundCalculationsResponse(PaginatedResponse[OutboundCalculationSchema]): ...


class ExternalCodeDuplicateSchema(Schema):
    code: str
    state: str
    type: Literal["inbound_order", "outbound_order", "outbound_calculation"]


class GetExternalCodeDuplicatesResponse(BaseResponse):
    data: list[ExternalCodeDuplicateSchema]
