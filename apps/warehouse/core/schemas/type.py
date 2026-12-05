from __future__ import annotations

from ninja import Schema
from pydantic import Field

from .base import BaseSchema, PaginatedResponse, Response


class ProductTypeSchema(BaseSchema):
    name: str
    non_physical: bool = False
    tax_rate: float = 21.0
    analytical_account: str | None = None


class ProductTypeCreateOrUpdateSchema(Schema):
    name: str
    non_physical: bool = False
    tax_rate: float = Field(default=21.0, ge=0, le=100)
    analytical_account: str | None = Field(default=None, max_length=32)


class GetProductTypeResponse(Response[ProductTypeSchema]): ...


class GetProductTypesResponse(PaginatedResponse[ProductTypeSchema]): ...
