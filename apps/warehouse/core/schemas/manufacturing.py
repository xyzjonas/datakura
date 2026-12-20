from datetime import datetime
from typing import Literal

from ninja import Schema
from pydantic import Field, field_validator, model_validator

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
    part_number: str | None = None
    material: str | None = None
    surface: str | None = None
    tested_amount: str | None = None
    series_amount: str | None = None
    order_number: str | None = Field(default=None, max_length=255)
    out_unit_price: float | None = Field(default=None, ge=0)


InspectionStatus = Literal["pending", "in_progress", "completed"]

INSPECTION_MAX_COLUMNS = 50
INSPECTION_MAX_ROWS = 500
INSPECTION_MAX_CELL_LENGTH = 200


class ManufacturingInspectionSchema(Schema):
    """Inspection table: free-text columns x numbered rows of free-text cells (None = empty cell)."""

    columns: list[str] = Field(default_factory=list, max_length=INSPECTION_MAX_COLUMNS)
    rows: list[list[str | None]] = Field(
        default_factory=list, max_length=INSPECTION_MAX_ROWS
    )

    @field_validator("columns")
    @classmethod
    def _columns_not_blank(cls, columns: list[str]) -> list[str]:
        if any(not name.strip() for name in columns):
            raise ValueError("Column names must not be blank")
        return columns

    @model_validator(mode="after")
    def _normalize_rows(self):
        width = len(self.columns)
        rows: list[list[str | None]] = []
        for row in self.rows:
            if len(row) != width:
                raise ValueError(
                    f"Every row must have exactly {width} cells (one per column)"
                )
            cells: list[str | None] = []
            for cell in row:
                cell = cell.strip() if cell is not None else None
                if cell and len(cell) > INSPECTION_MAX_CELL_LENGTH:
                    raise ValueError(
                        f"Cell text is too long (max {INSPECTION_MAX_CELL_LENGTH} characters)"
                    )
                cells.append(cell or None)
            rows.append(cells)
        self.rows = rows
        return self


class ManufacturingInspectionDataSchema(Schema):
    columns: list[str]
    rows: list[list[str | None]]
    status: InspectionStatus


class GetManufacturingInspectionResponse(BaseResponse):
    data: ManufacturingInspectionDataSchema | None = None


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
    part_number: str | None = None
    material: str | None = None
    surface: str | None = None
    tested_amount: str | None = None
    series_amount: str | None = None
    order_number: str | None = Field(default=None, max_length=255)
    inspection_status: InspectionStatus | None = None
    out_unit_price: float | None = None
    # out_unit_price * out_amount - input cost; None without a price override
    profit: float | None = None
    # external orders: total contractor surcharge of the row (None = not set yet)
    added_price: float | None = None
    # input cost (picked, estimated before picking) and total value at receipt
    issue_price: float = 0
    receipt_price: float = 0


class ManufacturingItemPriceSchema(Schema):
    added_price: float = Field(ge=0, allow_inf_nan=False)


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
    # total receipt value - total issue value (should match the contractor invoice)
    total_price: float = 0
    # external order whose ZP is not confirmed yet - row prices can be set
    price_editable: bool = False


class GetManufacturingOrderResponse(BaseResponse):
    data: ManufacturingOrderSchema


class CreateManufacturingOrderItemResponse(BaseResponse):
    data: ManufacturingOrderItemSchema
