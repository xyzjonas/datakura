from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from ninja import Schema

from .audit import AuditTimelineEntrySchema
from .barcode import BarcodeSchema
from .base import BaseResponse, BaseSchema, PaginatedResponse
from .certification_ref import CertificationRefSchema
from .base_orders import (
    InboundWarehouseOrderBaseSchema,
    OutboundWarehouseOrderBaseSchema,
    BaseOrder,
)
from .credit_notes import CreditNoteSchema
from .product import ProductSchema
from ...models.warehouse import (
    InboundWarehouseOrderState,
    OutboundWarehouseOrderState,
    TrackingLevel,
)

if TYPE_CHECKING:
    pass


class WarehouseLocationSchema(BaseSchema):
    warehouse_name: str
    code: str
    #: comma / space separated alternative (legacy) codes the location can be found by
    code_alias: str = ""
    #: mark a location as temporary for receiving or putaway
    is_putaway: bool


class WarehouseLocationStockSchema(WarehouseLocationSchema):
    #: total amount of the filtered stock product on the location (only with `stock_product_code`)
    stock_amount: float | None = None
    unit_of_measure: str | None = None


class WarehouseLocationWithCountSchema(WarehouseLocationSchema):
    count: float


class PackageSchema(BaseSchema):
    type: str
    description: str | None = None
    amount: float
    unit: str | None = None


class BatchSchema(BaseSchema):
    id: int
    primary_barcode: BarcodeSchema | None = None
    description: str | None = None
    certification: CertificationRefSchema | None = None


class WarehouseItemSchema(BaseSchema):
    """Atomic unit of the inventory - uniquely identifiable and trackable item in a warehouse"""

    id: int
    product: ProductSchema
    unit_of_measure: str
    amount: float
    location: WarehouseLocationSchema | None = None
    tracking_level: TrackingLevel
    inbound_order_code: str | None = None
    outbound_order_code: str | None = None
    package: PackageSchema | None = None
    batch: BatchSchema | None = None
    primary_barcode: str | None = None
    # ISO alpha-2, deduced from the inbound order line the item came in with
    origin_country: str | None = None
    # planned for not yet picked V rows (picking itinerary)
    reserved_amount: float = 0
    free_amount: float | None = None


class WarehouseItemDetailSchema(WarehouseItemSchema):
    audits: list[AuditTimelineEntrySchema]


class WarehouseMovementSchema(Schema):
    moved_at: datetime
    location_from_code: str | None = None
    location_to_code: str | None = None
    stock_product: ProductSchema
    amount: float
    item: WarehouseItemSchema | None = None
    batch_id: int | None = None


class ProductWarehouseAvailability(Schema):
    """Summary of item's availability in the warehouse"""

    total_amount: Decimal
    available_amount: Decimal
    incoming_amount: Decimal


class WarehouseLocationDetailSchema(WarehouseLocationSchema):
    items: list[WarehouseItemSchema]


class WarehouseBaseSchema(BaseSchema):
    name: str
    description: str | None
    priority: int


class WarehouseSchema(WarehouseBaseSchema):
    locations: list[WarehouseLocationSchema]


class WarehouseWithCountsSchema(WarehouseBaseSchema):
    id: int
    locations: list[WarehouseLocationWithCountSchema]


class WarehouseExpandedSchema(BaseSchema):
    name: str
    description: str | None
    locations: list[WarehouseLocationDetailSchema]


class InboundWarehouseOrderItemSchema(BaseSchema):
    """Frozen snapshot of a single line configured during order drafting."""

    id: int
    product: ProductSchema
    unit_of_measure: str
    amount: Decimal
    tracking_level: TrackingLevel
    package: PackageSchema | None
    # purchase prices, omitted for non-admins
    unit_price_at_receipt: Decimal | None = None
    index: int
    batch_barcode: str | None
    certification: CertificationRefSchema | None = None
    origin_country: str | None = None
    pending: bool
    warehouse_item_id: int | None = None
    outbound_order_code: str | None = None


class DraftItemAddSchema(Schema):
    """Payload for adding a line item to a draft inbound warehouse order."""

    product_code: str
    amount: float


class InboundWarehouseOrderSchema(InboundWarehouseOrderBaseSchema):
    order_items: list[InboundWarehouseOrderItemSchema]
    items: list[WarehouseItemSchema]
    movements: list[WarehouseMovementSchema]
    completed_items_count: int
    total_amount: float
    remaining_amount: float
    total_price_at_receipt: Decimal | None = None
    # manufacturing receipt of an external order whose rows lack the contractor price
    prices_missing: bool = False
    currency: str
    order: BaseOrder
    credit_note: CreditNoteSchema | None = None
    # set on creation when the příjemka could not be auto-printed
    print_warning: str | None = None


class OutboundWarehouseOrderSchema(OutboundWarehouseOrderBaseSchema):
    order_items: list["OutboundWarehouseOrderItemSchema"]
    items: list[WarehouseItemSchema]
    movements: list[WarehouseMovementSchema]
    completed_items_count: int
    total_amount: float
    remaining_amount: float
    total_price_at_shipment: Decimal | None = None
    order: BaseOrder


class OutboundWarehouseOrderItemSchema(BaseSchema):
    id: int
    product: ProductSchema
    unit_of_measure: str
    amount: Decimal
    desired_package_type_name: str | None
    desired_batch_code: str | None
    desired_batch_certification: CertificationRefSchema | None = None
    required_origin_country: str | None = None
    warehouse_item_id: int | None = None
    warehouse_item: WarehouseItemSchema | None = None
    pending: bool
    index: int
    # parent order line this row was planned from (null for manufacturing rows)
    source_order_item_id: int | None = None
    price_at_shipment: Decimal | None = None
    # code scanned to find the item (see `issued_item_barcode`); drives label printing
    item_barcode: str | None = None
    # picking itinerary: the item the worker is expected to scan
    suggested_item: WarehouseItemSchema | None = None
    reserved_amount: Decimal = Decimal("0")
    # stock could not cover the row when planned (no suggestion)
    unavailable: bool = False


class InboundWarehouseOrderUpdateSchema(Schema):
    state: InboundWarehouseOrderState


class InboundWarehouseOrderSetStateSchema(Schema):
    location_code: str | None = None


class OutboundWarehouseOrderUpdateSchema(Schema):
    state: OutboundWarehouseOrderState


class OutboundWarehouseOrderSetStateSchema(Schema):
    state: OutboundWarehouseOrderState
    location_code: str | None = None


class WarehouseOrderCreateSchema(Schema):
    purchase_order_code: str
    # print the příjemka right away: None = follow the global setting
    print: bool | None = None


class WarehouseItemGetOrCreateSchema(Schema):
    code: str
    amount: float
    package_name: str | None
    location_code: str
    product_code: str


class GetWarehousesResponse(BaseResponse):
    data: list[WarehouseSchema]


class GetWarehousesWithCountsResponse(BaseResponse):
    data: list[WarehouseWithCountsSchema]


class GetWarehouseLocationsResponse(
    PaginatedResponse[WarehouseLocationStockSchema]
): ...


class GetWarehouseLocationResponse(BaseResponse):
    data: WarehouseLocationDetailSchema


class GetProductWarehouseAvailabilityResponse(BaseResponse):
    data: ProductWarehouseAvailability


class GetProductWarehouseInfoResponse(BaseResponse):
    data: list[WarehouseExpandedSchema]


class GetWarehouseOrderResponse(BaseResponse):
    data: InboundWarehouseOrderSchema


class GetOutboundWarehouseOrderResponse(BaseResponse):
    data: OutboundWarehouseOrderSchema


class UndoPickPreviewSchema(Schema):
    location_code: str
    # the original location is gone: the item would go to the first putaway location
    location_fallback: bool


class UndoPickPreviewResponse(BaseResponse):
    data: UndoPickPreviewSchema


class UndoPickResultSchema(Schema):
    order: OutboundWarehouseOrderSchema
    restored_location_code: str
    # the original location was gone: the item went to the first putaway location
    location_fallback: bool


class UndoPickResponse(BaseResponse):
    data: UndoPickResultSchema


class GetWarehouseItemResponse(BaseResponse):
    data: WarehouseItemDetailSchema


class GetWarehouseOrdersResponse(PaginatedResponse[InboundWarehouseOrderSchema]):
    ...
    # data: list[WarehouseOrderSchema]


class GetOutboundWarehouseOrdersResponse(
    PaginatedResponse[OutboundWarehouseOrderSchema]
): ...


class UpdateWarehouseOrderDraftItemsRequest(Schema):
    to_be_removed: list[int]  # IDs of InboundWarehouseOrderItem
    to_be_added: list[DraftItemAddSchema]


class SetupTrackingWarehouseItemRequest(Schema):
    to_be_added: list[WarehouseItemSchema]


class ReturnedItemMatchRequest(Schema):
    barcode: str


class ReturnedItemMatchSchema(BaseSchema):
    """A shipped item recognised by its barcode, offered to be received back as is."""

    warehouse_item: WarehouseItemSchema
    # the (fungible) receipt line the item would be taken from
    order_item_id: int


class GetReturnedItemMatchResponse(BaseResponse):
    data: ReturnedItemMatchSchema


class ReturnedItemClaimRequest(Schema):
    order_item_id: int
    warehouse_item_id: int


class RemoveItemToCreditNoteRequest(Schema):
    item_id: int
    amount: float


class PutawayItemRequest(Schema):
    new_location_code: str
    # Partial putaway of bulk goods (fungible / batch), whole item when omitted
    amount: Decimal | None = None


class CreateWarehouseMovementSchema(Schema):
    item_id: int
    warehouse_order_code: str
    new_location_code: str


class OffloadItemSchema(Schema):
    item_id: int
    amount: float


class OffloadItemsToChildOrderRequest(Schema):
    items: list[OffloadItemSchema]


class AssignOutboundWarehouseOrderItemRequest(Schema):
    warehouse_item_id: int
    amount: Decimal | None = None  # Optional: for partial picks


class AddAndPickQuickSellItemRequest(Schema):
    warehouse_item_id: int
    amount: Decimal


class GetOutboundWarehouseOrderItemCandidatesResponse(BaseResponse):
    data: list[WarehouseItemSchema]


class MoveItemRequest(Schema):
    item_id: int
    location_to_code: str
    amount: Decimal | None = None
    unpack: bool = False


class BarcodeLookupRequest(Schema):
    barcode: str
    product_code: str | None = None


class BarcodeLookupResponse(Schema):
    found: bool
    entity_type: str | None = None  # "warehouse_item", "batch", "location", "product"
    warehouse_item: WarehouseItemSchema | None = None
    batch: BatchSchema | None = None
    location: WarehouseLocationSchema | None = None
    product: ProductSchema | None = None
    matching_items: list[WarehouseItemSchema] | None = None


class BarcodeLookupResponseWrapper(BaseResponse):
    data: BarcodeLookupResponse
