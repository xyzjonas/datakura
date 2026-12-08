from pathlib import PurePosixPath
from typing import Literal

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models.fields.files import FieldFile
from django.utils.text import get_valid_filename

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.schemas.attachments import OrderAttachmentSchema
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services import audit_service
from apps.warehouse.models.attachments import OrderAttachment, OrderAttachmentType
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.manufacturing import ManufacturingOrder
from apps.warehouse.models.orders import InboundOrder, Invoice, OutboundOrder

MAX_ATTACHMENT_SIZE = 20 * 1024 * 1024

OrderKind = Literal["inbound", "outbound", "manufacturing"]
Order = InboundOrder | OutboundOrder | ManufacturingOrder

_ORDER_MODELS: dict[OrderKind, type[Order]] = {
    "inbound": InboundOrder,
    "outbound": OutboundOrder,
    "manufacturing": ManufacturingOrder,
}


def attachment_orm_to_schema(attachment: OrderAttachment) -> OrderAttachmentSchema:
    return OrderAttachmentSchema(
        id=attachment.pk,
        name=attachment.name,
        url=attachment.file.url,
        type=attachment.type,
        size=attachment.size,
        created=attachment.created,
    )


class OrderAttachmentsService:
    @staticmethod
    def _get_order(kind: OrderKind, order_code: str) -> Order:
        # raises DoesNotExist -> 404
        return _ORDER_MODELS[kind].objects.get(code=order_code)

    @staticmethod
    def _owned(kind: OrderKind, order: Order):
        return OrderAttachment.objects.filter(**{f"{kind}_order": order})

    @staticmethod
    def clean_name(raw_name: str | None) -> str:
        base = PurePosixPath((raw_name or "").replace("\\", "/")).name
        return get_valid_filename(base)[:200]

    @staticmethod
    def _delete_file_on_commit(file: FieldFile) -> None:
        """Remove the stored file, unless an invoice (legacy file) still uses it."""
        name = file.name
        if not name or Invoice.objects.filter(document=name).exists():
            return
        transaction.on_commit(lambda: file.storage.delete(name))

    @classmethod
    def list_attachments(
        cls, kind: OrderKind, order_code: str
    ) -> list[OrderAttachmentSchema]:
        order = cls._get_order(kind, order_code)
        return [attachment_orm_to_schema(a) for a in cls._owned(kind, order)]

    @classmethod
    def add_attachment(
        cls,
        kind: OrderKind,
        order_code: str,
        file: UploadedFile | None,
        context: RequestContext,
        attachment_type: str = OrderAttachmentType.OTHER,
    ) -> OrderAttachmentSchema:
        order = cls._get_order(kind, order_code)
        if file is None:
            raise WarehouseGenericError("No file uploaded")
        if not file.size:
            raise WarehouseGenericError("Uploaded file is empty")
        if file.size > MAX_ATTACHMENT_SIZE:
            raise WarehouseGenericError(
                f"File is too large (max {MAX_ATTACHMENT_SIZE // 1024 // 1024} MB)"
            )
        name = cls.clean_name(file.name)
        if not name:
            raise WarehouseGenericError("Invalid file name")

        with transaction.atomic():
            attachment = OrderAttachment(
                name=name,
                type=attachment_type,
                size=file.size,
                **{f"{kind}_order": order},
            )
            attachment.file.save(name, file, save=False)
            attachment.save()
            audit_service.add_entry(
                order,
                action=AuditAction.UPDATE,
                user=context.user_id,
                reason=AuditMessages.ORDER_ATTACHMENT_ADDED.CS.format(name=name),
                changes={"attachment": {"old": None, "new": name}},
            )
        return attachment_orm_to_schema(attachment)

    @classmethod
    def delete_attachment(
        cls,
        kind: OrderKind,
        order_code: str,
        attachment_id: int,
        context: RequestContext,
    ) -> None:
        order = cls._get_order(kind, order_code)
        # scoped to the order -> a foreign attachment is a 404
        attachment = cls._owned(kind, order).get(pk=attachment_id)
        name = attachment.name
        with transaction.atomic():
            file = attachment.file
            attachment.delete()
            audit_service.add_entry(
                order,
                action=AuditAction.UPDATE,
                user=context.user_id,
                reason=AuditMessages.ORDER_ATTACHMENT_DELETED.CS.format(name=name),
                changes={"attachment": {"old": name, "new": None}},
            )
            cls._delete_file_on_commit(file)

    @classmethod
    def set_invoice_attachment(
        cls, order: InboundOrder, file: UploadedFile, context: RequestContext
    ) -> OrderAttachment:
        """
        Store the uploaded invoice as the (single) INVOICE attachment of the inbound
        order, replacing the previous one.
        """
        for old in cls._owned("inbound", order).filter(
            type=OrderAttachmentType.INVOICE
        ):
            old_file = old.file
            old.delete()
            cls._delete_file_on_commit(old_file)
        name = cls.clean_name(file.name) or "invoice.pdf"
        attachment = OrderAttachment(
            name=name,
            type=OrderAttachmentType.INVOICE,
            size=file.size or 0,
            inbound_order=order,
        )
        file.seek(0)
        attachment.file.save(name, file, save=False)
        attachment.save()
        return attachment


order_attachments_service = OrderAttachmentsService()
