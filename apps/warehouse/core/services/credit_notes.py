"""
Credit notes (dobropisy): tax documents issued to customers (DV) or received from
suppliers (DP). Both directions share all the behaviour; they only differ in the model,
the code prefix and which party of the order is the counterparty.

A credit note is detached from the warehouse: creating, editing or transitioning it
never touches warehouse orders, stock or returnable amounts.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Model, Q, QuerySet
from django.utils import timezone
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import (
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.invoice_money import row_total, to_amount, to_cents
from apps.warehouse.core.query_optimization import customer_related, product_prefetch
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.base_orders import CreditNoteDirection
from apps.warehouse.core.schemas.credit_notes import (
    CreditNoteFilterSchema,
    CreditNoteItemsUpdateSchema,
    CreditNoteSchema,
    CreditNoteTransitionSchema,
    CreditNoteUpdateSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.code_sequence import generate_next_sequential_code
from apps.warehouse.core.services.ordering import OrderingMap, lower, ordering_service
from apps.warehouse.core.transformation import credit_note_orm_to_schema
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.orders import (
    CreditNoteState,
    CreditNoteToCustomer,
    CreditNoteToCustomerItem,
    CreditNoteToSupplier,
    CreditNoteToSupplierItem,
    InboundOrder,
    OutboundOrder,
)
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.warehouse import InboundWarehouseOrder

UNPROCESSABLE = 422

STATE_BY_LABEL = {
    CreditNoteState.get_label(state): state
    for state in (
        CreditNoteState.WAITING,
        CreditNoteState.CONFIRMED,
        CreditNoteState.REJECTED,
    )
}


@dataclass(frozen=True)
class _Kind:
    model: Any
    item_model: Any
    prefix: str
    target: DocumentTarget
    # to-one path of the party the note is addressed to / comes from
    counterparty: str
    created_message: str


_KINDS: dict[CreditNoteDirection, _Kind] = {
    CreditNoteDirection.ISSUED: _Kind(
        model=CreditNoteToCustomer,
        item_model=CreditNoteToCustomerItem,
        prefix="DV",
        target=DocumentTarget.CREDIT_NOTE_ISSUED,
        counterparty="order__customer",
        created_message=AuditMessages.CREDIT_NOTE_CREATED_FOR_OUTBOUND_ORDER.CS,
    ),
    CreditNoteDirection.RECEIVED: _Kind(
        model=CreditNoteToSupplier,
        item_model=CreditNoteToSupplierItem,
        prefix="DP",
        target=DocumentTarget.CREDIT_NOTE_RECEIVED,
        counterparty="order__supplier",
        created_message=AuditMessages.CREDIT_NOTE_CREATED_FOR_INBOUND_ORDER.CS,
    ),
}

CREDIT_NOTES_ORDERING: OrderingMap = {
    "code": "code",
    "created": "created",
    "confirmed_date": "confirmed_date",
    "state": "state",
    "reason": lower("reason"),
    "order": "order__code",
    "customer": lower("order__customer__name"),
    "supplier": lower("order__supplier__name"),
}


def _kind(direction: CreditNoteDirection) -> _Kind:
    return _KINDS[CreditNoteDirection(direction)]


def _bad_request(message: str) -> WarehouseItemBadRequestError:
    return WarehouseItemBadRequestError(message, http_status=UNPROCESSABLE)


class CreditNotesService:
    @staticmethod
    def _queryset(direction: CreditNoteDirection) -> QuerySet[Any]:
        kind = _kind(direction)
        return kind.model.objects.select_related(
            *customer_related("order__customer"),
            *customer_related("order__supplier"),
            "warehouse_order",
            "order__invoice",
        ).prefetch_related("items", product_prefetch("items__stock_product"))

    @classmethod
    def get_credit_notes(
        cls, direction: CreditNoteDirection, filters: CreditNoteFilterSchema
    ) -> QuerySet[Any]:
        kind = _kind(direction)
        qs = cls._queryset(direction)

        if filters.search_term:
            term = filters.search_term.strip()
            qs = qs.filter(
                Q(code__icontains=term)
                | Q(reason__icontains=term)
                | Q(order__code__icontains=term)
                | Q(**{f"{kind.counterparty}__name__icontains": term})
            )
        if filters.counterparty_code:
            qs = qs.filter(**{f"{kind.counterparty}__code": filters.counterparty_code})
        if filters.state:
            qs = qs.filter(state=STATE_BY_LABEL[filters.state])
        if (
            filters.confirmed_from
            and filters.confirmed_to
            and filters.confirmed_from > filters.confirmed_to
        ):
            raise _bad_request("'confirmed_from' must not be after 'confirmed_to'.")
        if filters.confirmed_from:
            qs = qs.filter(confirmed_date__gte=filters.confirmed_from)
        if filters.confirmed_to:
            qs = qs.filter(confirmed_date__lte=filters.confirmed_to)
        if filters.year:
            year_field = "created" if filters.year_of == "created" else "confirmed_date"
            qs = qs.filter(**{f"{year_field}__year": filters.year})

        return ordering_service.apply(
            qs, filters.ordering, CREDIT_NOTES_ORDERING, ("-created",)
        )

    @classmethod
    def _get_model(cls, direction: CreditNoteDirection, code: str) -> Any:
        try:
            return cls._queryset(direction).get(code=code)
        except _kind(direction).model.DoesNotExist as exc:
            raise NotFoundException(f"Credit note not found: {code}") from exc

    @classmethod
    def get_credit_note(
        cls, direction: CreditNoteDirection, code: str
    ) -> CreditNoteSchema:
        return credit_note_orm_to_schema(cls._get_model(direction, code))

    @classmethod
    def get_order_references(
        cls, direction: CreditNoteDirection, code: str
    ) -> tuple[str | None, str | None]:
        """(invoice code, external code) of the credited order, for printing."""
        order = cls._get_model(direction, code).order
        return (order.invoice.code if order.invoice else None, order.external_code)

    @classmethod
    def get_audits(cls, direction: CreditNoteDirection, code: str):
        note = _kind(direction).model.objects.filter(code=code).first()
        if note is None:
            raise NotFoundException(f"Credit note not found: {code}")
        return audit_service.get_timeline_for_object(note)

    @classmethod
    def get_html(cls, direction: CreditNoteDirection, code: str) -> str:
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        return document_template_service.render_record_html(
            _kind(direction).target, code
        )

    @classmethod
    def get_pdf(cls, direction: CreditNoteDirection, code: str) -> bytes:
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        return document_template_service.render_record_pdf(
            _kind(direction).target, code
        )

    @staticmethod
    def create_credit_note(
        direction: CreditNoteDirection,
        order: InboundOrder | OutboundOrder,
        context: RequestContext,
        *,
        reason: str = "",
        warehouse_order: InboundWarehouseOrder | None = None,
    ) -> Any:
        """New note, waiting for confirmation. Never changes the order or the receipt."""
        kind = _kind(direction)
        with transaction.atomic():
            note = kind.model.objects.create(
                code=generate_next_sequential_code(
                    queryset=kind.model.objects.all(), prefix=kind.prefix
                ),
                order=order,
                warehouse_order=warehouse_order,
                reason=reason,
                note="",
                state=CreditNoteState.WAITING,
            )
            audit_service.add_entry(
                note,
                user=context.user_id,
                action=AuditAction.CREATE,
                reason=kind.created_message.format(credit_note_code=note.code),
            )
        return note

    @staticmethod
    def add_item(
        direction: CreditNoteDirection,
        note: Any,
        stock_product: StockProduct,
        amount: Decimal,
        unit_price: Decimal,
    ) -> None:
        """Row for the product; the amount is added to an existing row of the product."""
        item_model = _kind(direction).item_model
        existing = item_model.objects.filter(
            credit_note=note, stock_product=stock_product
        ).first()
        if existing:
            existing.amount += amount
            existing.save(update_fields=["amount", "changed"])
            return
        item_model.objects.create(
            credit_note=note,
            stock_product=stock_product,
            amount=amount,
            unit_price=unit_price,
            tax_rate=stock_product.type.tax_rate,
        )

    @classmethod
    def update_credit_note(
        cls,
        direction: CreditNoteDirection,
        code: str,
        params: CreditNoteUpdateSchema,
        context: RequestContext,
    ) -> CreditNoteSchema:
        """Header edit (reason, note, confirmed date); allowed in every state."""
        note = cls._get_model(direction, code)
        if note.state == CreditNoteState.CONFIRMED:
            if params.confirmed_date is None:
                raise _bad_request("A confirmed credit note needs a confirmed date.")
        elif params.confirmed_date is not None:
            raise _bad_request(
                "Only a confirmed credit note can have a confirmed date."
            )

        new_values = {
            "reason": params.reason,
            "note": params.note,
            "confirmed_date": params.confirmed_date,
        }
        changes: dict[str, dict[str, str | None]] = {}
        for field, new in new_values.items():
            old = getattr(note, field)
            if old != new:
                changes[field] = {
                    "old": None if old is None else str(old),
                    "new": None if new is None else str(new),
                }
                setattr(note, field, new)

        if changes:
            with transaction.atomic():
                note.save(update_fields=[*changes, "changed"])
                audit_service.add_entry(
                    note,
                    user=context.user_id,
                    action=AuditAction.UPDATE,
                    reason=AuditMessages.CREDIT_NOTE_UPDATED.CS,
                    changes=changes,
                )
        return cls.get_credit_note(direction, code)

    @classmethod
    def update_items(
        cls,
        direction: CreditNoteDirection,
        code: str,
        params: CreditNoteItemsUpdateSchema,
        context: RequestContext,
    ) -> CreditNoteSchema:
        """Edit amount, unit price and tax rate of rows; allowed in every state."""
        note = cls._get_model(direction, code)
        requested_ids = [row.id for row in params.items]
        if len(set(requested_ids)) != len(requested_ids):
            raise _bad_request("Credit note item listed more than once.")
        items_by_id = {item.pk: item for item in note.items.all()}
        unknown_ids = [pk for pk in requested_ids if pk not in items_by_id]
        if unknown_ids:
            raise _bad_request(
                "Items do not belong to the credit note: "
                + ", ".join(str(pk) for pk in unknown_ids)
            )

        changes: dict[str, dict[str, str | None]] = {}
        changed_items: list[Model] = []
        for row in params.items:
            item = items_by_id[row.id]
            amount = to_amount(row.amount)
            unit_price = to_cents(row.unit_price)
            tax_rate = to_cents(row.tax_rate)
            if (amount, unit_price, tax_rate) == (
                item.amount,
                item.unit_price,
                item.tax_rate,
            ):
                continue
            old = (
                f"{item.amount:f} x {item.unit_price:f}, {item.tax_rate:f} %"
                f" = {row_total(item.amount, item.unit_price):f}"
            )
            item.amount, item.unit_price, item.tax_rate = amount, unit_price, tax_rate
            changed_items.append(item)
            changes[f"item {item.stock_product.code}"] = {
                "old": old,
                "new": (
                    f"{amount:f} x {unit_price:f}, {tax_rate:f} %"
                    f" = {row_total(amount, unit_price):f}"
                ),
            }

        if changed_items:
            with transaction.atomic():
                _kind(direction).item_model.objects.bulk_update(
                    changed_items, ["amount", "unit_price", "tax_rate", "changed"]
                )
                note.save(update_fields=["changed"])
                audit_service.add_entry(
                    note,
                    user=context.user_id,
                    action=AuditAction.UPDATE,
                    reason=AuditMessages.CREDIT_NOTE_ITEMS_EDITED.CS,
                    changes=changes,
                )
        return cls.get_credit_note(direction, code)

    @classmethod
    def transition(
        cls,
        direction: CreditNoteDirection,
        code: str,
        params: CreditNoteTransitionSchema,
        context: RequestContext,
    ) -> CreditNoteSchema:
        """waiting -> confirmed (with its date) / rejected (date cleared). Nothing else."""
        note = cls._get_model(direction, code)
        new_state = STATE_BY_LABEL[params.state]
        if note.state != CreditNoteState.WAITING:
            raise _bad_request(
                f"Credit note '{code}' is {CreditNoteState.get_label(note.state)}, "
                "only a note waiting for confirmation can be confirmed or rejected."
            )
        if new_state == CreditNoteState.REJECTED and params.confirmed_date:
            raise _bad_request("A rejected credit note has no confirmed date.")

        old_state = note.state
        note.state = new_state
        note.confirmed_date = (
            (params.confirmed_date or timezone.localdate())
            if new_state == CreditNoteState.CONFIRMED
            else None
        )
        with transaction.atomic():
            note.save(update_fields=["state", "confirmed_date", "changed"])
            logger.info(
                f"Credit note '{note.code}' transitioned: {old_state} -> {new_state}"
            )
            # raw values: the audit timeline turns them into the state labels
            confirmed_date: date | None = note.confirmed_date
            audit_service.add_entry(
                note,
                user=context.user_id,
                action=AuditAction.TRANSITION,
                reason=AuditMessages.CREDIT_NOTE_STATE_CHANGED.CS.format(
                    old_state=int(old_state), new_state=int(new_state)
                ),
                changes={
                    "state": {"old": int(old_state), "new": int(new_state)},
                    **(
                        {"confirmed_date": {"old": None, "new": str(confirmed_date)}}
                        if confirmed_date
                        else {}
                    ),
                },
            )
        return cls.get_credit_note(direction, code)


credit_notes_service = CreditNotesService()
