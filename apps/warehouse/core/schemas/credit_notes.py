from datetime import date
from enum import StrEnum
from typing import Literal

from ninja import Schema
from pydantic import Field

from apps.warehouse.core.schemas.base import BaseResponse, PaginatedResponse
from apps.warehouse.core.schemas.base_orders import BaseOrder, CreditNoteBaseSchema


class CreditNoteDirection(StrEnum):
    ISSUED = "issued"  # to a customer (DV)
    RECEIVED = "received"  # from a supplier (DP)


class CreditNoteSchema(CreditNoteBaseSchema):
    direction: CreditNoteDirection
    order: BaseOrder
    # receipt the note refers to (if any)
    warehouse_order_code: str | None = None


class GetCreditNoteResponse(BaseResponse):
    data: CreditNoteSchema


class GetCreditNotesResponse(PaginatedResponse[CreditNoteSchema]): ...


class CreditNoteFilterSchema(Schema):
    search_term: str | None = None
    ordering: str | None = None
    # code of the customer (issued notes) / supplier (received notes)
    counterparty_code: str | None = None
    confirmed_from: date | None = None
    confirmed_to: date | None = None
    year: int | None = Field(default=None, ge=1900, le=2999)
    # which date the year refers to
    year_of: Literal["confirmed", "created"] = "confirmed"
    state: Literal["waiting_for_confirmation", "confirmed", "rejected"] | None = None


class CreditNoteUpdateSchema(Schema):
    reason: str | None = None
    note: str | None = None
    # required while confirmed, must be empty otherwise
    confirmed_date: date | None = None


class CreditNoteItemUpdateSchema(Schema):
    id: int
    # limits of the DB columns (10 digits, 4 decimals)
    amount: float = Field(gt=0, le=999_999.9999)
    unit_price: float = Field(ge=0, le=999_999.99)
    tax_rate: float = Field(ge=0, le=100)


class CreditNoteItemsUpdateSchema(Schema):
    items: list[CreditNoteItemUpdateSchema] = Field(min_length=1)


class CreditNoteTransitionSchema(Schema):
    state: Literal["confirmed", "rejected"]
    # confirming only, defaults to today
    confirmed_date: date | None = None
