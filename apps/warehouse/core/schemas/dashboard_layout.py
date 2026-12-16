from __future__ import annotations

from ninja import Schema

from .base import Response


class DashboardLayoutItemSchema(Schema):
    key: str
    x: int
    y: int
    w: int
    h: int


class DashboardLayoutSchema(Schema):
    # null = nothing stored, the client shows its default layout
    items: list[DashboardLayoutItemSchema] | None


class DashboardLayoutUpdateSchema(Schema):
    items: list[DashboardLayoutItemSchema]


class DashboardLayoutResponse(Response[DashboardLayoutSchema]): ...
