from __future__ import annotations

from enum import StrEnum

from ninja import Schema

from apps.warehouse.core.schemas.base import BaseResponse


class CodeEntityType(StrEnum):
    WAREHOUSE_ITEM = "warehouse_item"
    BATCH = "batch"
    LOCATION = "location"
    PRODUCT = "product"
    CUSTOMER = "customer"
    INBOUND_ORDER = "inbound_order"
    OUTBOUND_ORDER = "outbound_order"
    OUTBOUND_CALCULATION = "outbound_calculation"
    INVOICE = "invoice"
    CREDIT_NOTE_SUPPLIER = "credit_note_supplier"
    CREDIT_NOTE_CUSTOMER = "credit_note_customer"
    MANUFACTURING_ORDER = "manufacturing_order"
    WAREHOUSE_INBOUND_ORDER = "warehouse_inbound_order"
    WAREHOUSE_OUTBOUND_ORDER = "warehouse_outbound_order"


class CodeMatchSchema(Schema):
    entity_type: CodeEntityType
    # value for the detail page route param (id or code) - null if the entity has no page
    identifier: str | None = None
    code: str
    title: str | None = None
    subtitle: str | None = None


class CodeFinderResponse(Schema):
    code: str
    matches: list[CodeMatchSchema]


class CodeFinderResponseWrapper(BaseResponse):
    data: CodeFinderResponse
