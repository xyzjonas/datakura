from datetime import datetime

from ninja import Schema

from apps.warehouse.core.schemas.base import BaseResponse


class OrderAttachmentSchema(Schema):
    id: int
    name: str
    url: str
    type: str
    size: int
    created: datetime


class GetOrderAttachmentsResponse(BaseResponse):
    data: list[OrderAttachmentSchema]


class GetOrderAttachmentResponse(BaseResponse):
    data: OrderAttachmentSchema
