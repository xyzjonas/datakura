from calendar import monthrange
from datetime import date, datetime, timedelta

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import (
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.invoice_money import (
    row_total,
    to_amount,
    to_cents,
)
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.invoice import (
    InvoiceDetailSchema,
    InvoiceFiltersSchema,
    InvoiceItemsUpdateSchema,
    InvoicePaidState,
    InvoicePreviewSchema,
    InvoiceStoreSchema,
    PaymentQrIssueSchema,
    OutboundInvoiceCreateSchema,
)
from apps.warehouse.core.services.ordering import OrderingMap, lower, ordering_service
from apps.warehouse.core.services import audit_service
from apps.warehouse.core.services.bank_accounts import bank_account_service
from apps.warehouse.core.services.outbound_common import has_completed_warehouse_order
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.services.order_returns import order_returns_service
from apps.warehouse.core.transformation import invoice_orm_to_detail_schema
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.orders import (
    Invoice,
    InvoiceEmailStatus,
    InvoiceItem,
    BankAccount,
    InvoicePaymentMethod,
    OutboundOrder,
    OutboundOrderState,
)


def _get_end_of_month(date: datetime) -> datetime:
    last_day = monthrange(date.year, date.month)[1]
    return date.replace(day=last_day)


def _get_month_range(date: datetime) -> tuple[datetime, datetime]:
    last_day = _get_end_of_month(date)
    return date.replace(day=1, hour=0, minute=0, second=0, microsecond=0), last_day


# only columns of the invoice itself or to-one relations (queryset is DISTINCT)
INVOICES_ORDERING: OrderingMap = {
    "code": "code",
    "created": "created",
    "issued_date": "issued_date",
    "due_date": "due_date",
    "paid_date": "paid_date",
    "currency": "currency",
    "customer": lower("customer__name"),
    "supplier": lower("supplier__name"),
}


class InvoicesService:
    @staticmethod
    def _build_invoice_changes(
        invoice: Invoice,
        *,
        customer: Customer | None,
        supplier: Customer | None,
        payment_method: InvoicePaymentMethod | None,
        bank_account: BankAccount | None,
        code: str,
        issued_date: date | None,
        due_date: date | None,
        external_code: str | None,
        taxable_supply_date: date | None,
        paid_date: date | None,
        currency: str,
        note: str | None,
        codes: str | None,
        invoice_file_name: str | None = None,
    ) -> dict[str, dict[str, str | None]]:
        changes: dict[str, dict[str, str | None]] = {}
        tracked_fields = {
            "customer": (
                invoice.customer.code if invoice.customer else None,
                customer.code if customer else None,
            ),
            "supplier": (
                invoice.supplier.code if invoice.supplier else None,
                supplier.code if supplier else None,
            ),
            "code": (invoice.code, code),
            "issued_date": (
                invoice.issued_date.isoformat() if invoice.issued_date else None,
                issued_date.isoformat() if issued_date else None,
            ),
            "due_date": (
                invoice.due_date.isoformat() if invoice.due_date else None,
                due_date.isoformat() if due_date else None,
            ),
            "payment_method": (
                invoice.payment_method.name if invoice.payment_method else None,
                payment_method.name if payment_method else None,
            ),
            "bank_account": (
                invoice.bank_account.name if invoice.bank_account else None,
                bank_account.name if bank_account else None,
            ),
            "external_code": (invoice.external_code, external_code),
            "taxable_supply_date": (
                invoice.taxable_supply_date.isoformat()
                if invoice.taxable_supply_date
                else None,
                taxable_supply_date.isoformat() if taxable_supply_date else None,
            ),
            "paid_date": (
                invoice.paid_date.isoformat() if invoice.paid_date else None,
                paid_date.isoformat() if paid_date else None,
            ),
            "currency": (invoice.currency, currency),
            "note": (invoice.note, note),
            "codes": (invoice.codes, codes),
        }

        if invoice_file_name is not None:
            tracked_fields["document"] = (
                invoice.document.name if invoice.document else None,
                invoice_file_name,
            )

        for field, (old_value, new_value) in tracked_fields.items():
            if old_value != new_value:
                changes[field] = {"old": old_value, "new": new_value}

        return changes

    @staticmethod
    def tracked_values(invoice: Invoice) -> dict[str, str | None]:
        """Audited header fields of an invoice as plain strings (for before/after diffs)."""

        def iso(value: date | None) -> str | None:
            return value.isoformat() if value else None

        return {
            "customer": invoice.customer.code if invoice.customer else None,
            "supplier": invoice.supplier.code if invoice.supplier else None,
            "code": invoice.code,
            "issued_date": iso(invoice.issued_date),
            "due_date": iso(invoice.due_date),
            "payment_method": invoice.payment_method.name
            if invoice.payment_method
            else None,
            "bank_account": invoice.bank_account.name if invoice.bank_account else None,
            "external_code": invoice.external_code,
            "taxable_supply_date": iso(invoice.taxable_supply_date),
            "paid_date": iso(invoice.paid_date),
            "currency": invoice.currency,
            "note": invoice.note,
            "codes": invoice.codes,
            "document": invoice.document.name if invoice.document else None,
        }

    @classmethod
    def log_invoice_stored(
        cls,
        invoice: Invoice,
        before: dict[str, str | None] | None,
        context: RequestContext,
    ) -> None:
        """Audit an invoice created / updated through an order (`before` None = created)."""
        if before is None:
            audit_service.add_entry(
                invoice,
                user=context.user_id,
                action=AuditAction.CREATE,
                reason=AuditMessages.INVOICE_CREATED.CS,
            )
            return
        after = cls.tracked_values(invoice)
        changes = {
            field: {"old": before[field], "new": value}
            for field, value in after.items()
            if before[field] != value
        }
        if changes:
            audit_service.add_entry(
                invoice,
                user=context.user_id,
                action=AuditAction.UPDATE,
                reason=AuditMessages.INVOICE_UPDATED.CS,
                changes=changes,
            )

    @staticmethod
    def snapshot_items(invoice: Invoice, orders: list[OutboundOrder]) -> None:
        """Copy the order rows into the invoice - from now on it is detached from them."""
        rows: list[InvoiceItem] = []
        for order in orders:
            kept = order_returns_service.kept_values(order)
            for item in order.items.filter(is_returned=False).order_by(
                "index", "created"
            ):
                amount = item.amount
                # invoiced in the document currency of the order
                unit_price = (
                    item.unit_price
                    if item.document_unit_price is None
                    else item.document_unit_price
                )
                total_price = (
                    item.total_price
                    if item.document_total_price is None
                    else item.document_total_price
                )
                if item.pk in kept:
                    # goods taken back are not invoiced: only the kept part
                    amount, _, total_price = kept[item.pk]
                    if not amount:
                        continue
                unit = item.stock_product.unit_of_measure
                rows.append(
                    InvoiceItem(
                        invoice=invoice,
                        index=len(rows),
                        order_code=order.code,
                        source_item=item,
                        product_code=item.stock_product.code,
                        product_name=item.stock_product.name,
                        unit=unit.name if unit else None,
                        amount=amount,
                        unit_price=to_cents(unit_price),
                        total_price=to_cents(total_price),
                    )
                )
        InvoiceItem.objects.bulk_create(rows)

    @staticmethod
    def _get_related_outbound_orders(invoice: Invoice) -> list[OutboundOrder]:
        return list(
            invoice.outbound_orders.select_related("invoice").prefetch_related(
                "warehouse_orders"
            )
        )

    @staticmethod
    def _get_invoice_queryset() -> QuerySet[Invoice]:
        return Invoice.objects.select_related(
            "customer",
            "supplier",
            "payment_method__bank_account",
            "bank_account",
        ).prefetch_related(
            "items",
            "inbound_orders__items__stock_product__unit_of_measure",
            "outbound_orders__items__stock_product__unit_of_measure",
        )

    @staticmethod
    def get_related_orders(invoice: InvoiceDetailSchema):
        return invoice.outbound_orders or invoice.inbound_orders

    @staticmethod
    def _paid_month_range(value: str) -> tuple[date, date]:
        try:
            first = datetime.strptime(value, "%Y-%m").date()
        except ValueError as exc:
            raise WarehouseItemBadRequestError(
                f"Invalid accounting period '{value}', expected YYYY-MM."
            ) from exc
        return first, first.replace(day=monthrange(first.year, first.month)[1])

    @classmethod
    def apply_filters(
        cls, qs: QuerySet[Invoice], filters: InvoiceFiltersSchema | None
    ) -> QuerySet[Invoice]:
        """Paid-date based filters; all optional and combinable."""
        if filters is None:
            return qs
        if filters.paid_from:
            qs = qs.filter(paid_date__gte=filters.paid_from)
        if filters.paid_to:
            qs = qs.filter(paid_date__lte=filters.paid_to)
        if filters.paid_month:
            first, last = cls._paid_month_range(filters.paid_month)
            qs = qs.filter(paid_date__range=(first, last))
        if filters.paid_year:
            qs = qs.filter(paid_date__year=filters.paid_year)
        match filters.paid_state:
            case InvoicePaidState.PAID:
                qs = qs.filter(paid_date__isnull=False)
            case InvoicePaidState.UNPAID:
                qs = qs.filter(paid_date__isnull=True)
            case InvoicePaidState.OVERDUE:
                qs = qs.filter(
                    paid_date__isnull=True, due_date__lt=timezone.localdate()
                )
        return qs

    @classmethod
    def get_outbound_invoices(
        cls, ordering: str | None = None, filters: InvoiceFiltersSchema | None = None
    ) -> QuerySet[Invoice]:
        qs = (
            cls._get_invoice_queryset().filter(outbound_orders__isnull=False).distinct()
        )
        qs = cls.apply_filters(qs, filters)
        return ordering_service.apply(qs, ordering, INVOICES_ORDERING, ("-created",))

    @classmethod
    def get_inbound_invoices(
        cls, ordering: str | None = None, filters: InvoiceFiltersSchema | None = None
    ) -> QuerySet[Invoice]:
        qs = cls._get_invoice_queryset().filter(inbound_orders__isnull=False).distinct()
        qs = cls.apply_filters(qs, filters)
        return ordering_service.apply(qs, ordering, INVOICES_ORDERING, ("-created",))

    @staticmethod
    def _get_self_customer() -> Customer:
        try:
            return Customer.objects.get(is_self=True, is_deleted=False)
        except Customer.DoesNotExist as exc:
            raise WarehouseItemBadRequestError(
                "Set exactly one active customer as self before creating outbound invoices."
            ) from exc

    @staticmethod
    def _resolve_external_code(
        ordered_orders: list[OutboundOrder], explicit: str | None
    ) -> str | None:
        normalized = (explicit or "").strip()
        if normalized:
            return normalized
        for order in ordered_orders:
            order_code = (order.external_code or "").strip()
            if order_code:
                return order_code
        return None

    @staticmethod
    def _resolve_payment_method(
        customer: Customer,
        payment_method_name: str | None,
    ) -> InvoicePaymentMethod:
        normalized_name = (payment_method_name or "").strip()
        if normalized_name:
            return InvoicePaymentMethod.objects.get_or_create(name=normalized_name)[0]

        if customer.default_payment_method_id:
            default_payment_method = customer.default_payment_method
            if default_payment_method is not None:
                return default_payment_method

        raise WarehouseItemBadRequestError(
            "Customer does not have a default payment method configured."
        )

    @staticmethod
    def _resolve_due_date(
        customer: Customer,
        issued_date: date,
        due_date: date | None,
    ) -> date:
        if due_date is not None:
            return due_date

        return issued_date + timedelta(days=customer.invoice_due_days)

    @staticmethod
    def _ordered_unique_codes(order_codes: list[str]) -> list[str]:
        return list(dict.fromkeys(order_codes))

    @staticmethod
    def generate_next_invoice_code(inbound: bool = False) -> str:
        """FV<YYYY><MM><NNNN> (outbound) or FP<YYYY><MM><NNNN> (inbound)."""
        now = timezone.now()
        dt_range = _get_month_range(now)
        prefix = f"{'FP' if inbound else 'FV'}{now.year}{now.month:02d}"
        sequence = (
            Invoice.objects.filter(
                created__range=dt_range, code__startswith=prefix
            ).count()
            + 1
        )

        while True:
            code = f"{prefix}{sequence:04d}"
            if not Invoice.objects.filter(code=code).exists():
                return code
            sequence += 1

    @classmethod
    def generate_next_outbound_invoice_code(cls) -> str:
        return cls.generate_next_invoice_code(inbound=False)

    @classmethod
    def get_invoice(cls, invoice_code: str) -> InvoiceDetailSchema:
        invoice = cls._get_invoice_queryset().get(code=invoice_code)
        return invoice_orm_to_detail_schema(invoice)

    @classmethod
    def get_audits(cls, invoice_code: str):
        try:
            invoice = Invoice.objects.get(code=invoice_code)
        except Invoice.DoesNotExist as exc:
            raise NotFoundException(f"Invoice not found: {invoice_code}") from exc
        return audit_service.get_timeline_for_object(invoice)

    @classmethod
    def get_html(cls, invoice_code: str) -> str:
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        return document_template_service.render_record_html(
            DocumentTarget.OUTBOUND_INVOICE, invoice_code
        )

    @classmethod
    def get_preview(cls, invoice_code: str) -> InvoicePreviewSchema:
        """Validation of what /html and /pdf render (payment QR), no rendering."""
        from apps.warehouse.core.services import document_data

        invoice = cls.get_invoice(invoice_code)
        _, issues = document_data.payment_qr_result(
            invoice, invoice.effective_bank_account
        )
        schemas = [
            PaymentQrIssueSchema.model_validate(i, from_attributes=True) for i in issues
        ]
        errors = [i for i in schemas if i.severity == "error"]
        return InvoicePreviewSchema(
            qr_ok=not errors,
            warnings=[i for i in schemas if i.severity == "warning"],
            errors=errors,
        )

    @classmethod
    def get_pdf(cls, invoice_code: str) -> bytes:
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        return document_template_service.render_record_pdf(
            DocumentTarget.OUTBOUND_INVOICE, invoice_code
        )

    @classmethod
    def create_outbound_invoice(
        cls,
        params: OutboundInvoiceCreateSchema,
        context: RequestContext,
    ) -> InvoiceDetailSchema:
        from apps.warehouse.core.services.outbound_orders import outbound_orders_service

        order_codes = cls._ordered_unique_codes(params.order_codes)
        if not order_codes:
            raise WarehouseItemBadRequestError(
                "Select at least one outbound order for invoicing."
            )

        orders = list(
            OutboundOrder.objects.select_related("customer", "invoice")
            .prefetch_related(
                "items__stock_product__unit_of_measure",
                "warehouse_orders",
            )
            .filter(code__in=order_codes)
        )
        orders_by_code = {order.code: order for order in orders}
        missing_codes = [code for code in order_codes if code not in orders_by_code]
        if missing_codes:
            raise NotFoundException(
                f"Outbound orders not found: {', '.join(missing_codes)}"
            )

        ordered_orders = [orders_by_code[code] for code in order_codes]

        invalid_states = [
            order.code
            for order in ordered_orders
            if order.state == OutboundOrderState.CANCELLED
        ]
        if invalid_states:
            raise WarehouseItemBadRequestError(
                "Only confirmed outbound orders can be invoiced: "
                + ", ".join(invalid_states)
            )

        orders_without_completed_warehouse = [
            order.code
            for order in ordered_orders
            if not has_completed_warehouse_order(order)
        ]
        if orders_without_completed_warehouse:
            raise WarehouseItemBadRequestError(
                "Only outbound orders with completed warehouse orders can be invoiced: "
                + ", ".join(orders_without_completed_warehouse)
            )

        already_invoiced = [
            order.code for order in ordered_orders if order.invoice_id is not None
        ]
        if already_invoiced:
            raise WarehouseItemBadRequestError(
                "Some outbound orders already have an invoice: "
                + ", ".join(already_invoiced)
            )

        customer_ids = {order.customer_id for order in ordered_orders}
        if len(customer_ids) != 1:
            raise WarehouseItemBadRequestError(
                "Selected outbound orders must belong to same customer."
            )

        currencies = {order.document_currency for order in ordered_orders}
        if len(currencies) != 1:
            raise WarehouseItemBadRequestError(
                "Selected outbound orders must use same currency."
            )

        customer = ordered_orders[0].customer
        supplier = cls._get_self_customer()
        payment_method = cls._resolve_payment_method(
            customer, params.payment_method_name
        )
        bank_account = bank_account_service.get_or_none(params.bank_account_id)
        due_date = cls._resolve_due_date(customer, params.issued_date, params.due_date)
        external_code = cls._resolve_external_code(ordered_orders, params.external_code)
        invoice_code = cls.generate_next_outbound_invoice_code()
        currency = ordered_orders[0].document_currency

        with transaction.atomic():
            invoice = Invoice.objects.create(
                customer=customer,
                supplier=supplier,
                code=invoice_code,
                issued_date=params.issued_date,
                due_date=due_date,
                payment_method=payment_method,
                bank_account=bank_account,
                external_code=external_code,
                # DUZP is filled when the invoice gets confirmed
                taxable_supply_date=None,
                paid_date=params.paid_date,
                currency=currency,
                note=params.note,
                codes=params.codes
                if params.codes is not None
                else ", ".join(order.code for order in ordered_orders),
            )

            cls.snapshot_items(invoice, ordered_orders)
            cls.log_invoice_stored(invoice, None, context)

            for order in ordered_orders:
                order.invoice = invoice
                order.save()
                audit_service.add_entry(
                    order,
                    user=context.user_id,
                    action=AuditAction.UPDATE,
                    reason=AuditMessages.INVOICE_CREATED_FOR_OUTBOUND_ORDER.CS.format(
                        invoice_code=invoice.code
                    ),
                    changes={
                        "invoice": {
                            "old": None,
                            "new": invoice.code,
                        }
                    },
                )
                outbound_orders_service.sync_state_from_invoice(order, context)

        created_invoice = cls._get_invoice_queryset().get(pk=invoice.pk)
        return invoice_orm_to_detail_schema(created_invoice)

    @classmethod
    def update_invoice(
        cls,
        invoice_code: str,
        params: InvoiceStoreSchema,
        context: RequestContext,
        invoice_file=None,
    ) -> InvoiceDetailSchema:
        from apps.warehouse.core.services.outbound_orders import outbound_orders_service

        invoice = cls._get_invoice_queryset().get(code=invoice_code)
        customer = (
            Customer.objects.get(code=params.customer_code)
            if params.customer_code
            else None
        )
        supplier = (
            Customer.objects.get(code=params.supplier_code)
            if params.supplier_code
            else None
        )
        payment_method = InvoicePaymentMethod.resolve(params.payment_method_name)
        bank_account = bank_account_service.get_or_none(params.bank_account_id)
        # a confirmed invoice never falls back to awaiting confirmation (PUT with no DUZP keeps it)
        taxable_supply_date = params.taxable_supply_date or invoice.taxable_supply_date
        changes = cls._build_invoice_changes(
            invoice,
            customer=customer,
            supplier=supplier,
            payment_method=payment_method,
            bank_account=bank_account,
            code=params.code,
            issued_date=params.issued_date,
            due_date=params.due_date,
            external_code=params.external_code,
            taxable_supply_date=taxable_supply_date,
            paid_date=params.paid_date,
            currency=params.currency or settings_service.get_base_currency(),
            note=params.note,
            codes=params.codes,
            invoice_file_name=invoice_file.name if invoice_file is not None else None,
        )

        with transaction.atomic():
            invoice.customer = customer
            invoice.supplier = supplier
            invoice.code = params.code
            invoice.issued_date = params.issued_date
            invoice.due_date = params.due_date
            invoice.payment_method = payment_method
            invoice.bank_account = bank_account
            invoice.external_code = params.external_code
            invoice.taxable_supply_date = taxable_supply_date
            invoice.paid_date = params.paid_date
            invoice.currency = params.currency or settings_service.get_base_currency()
            invoice.note = params.note
            invoice.codes = params.codes

            if invoice_file is not None:
                if invoice.document:
                    invoice.document.delete(save=False)
                invoice.document = invoice_file

            invoice.save()

            if changes:
                audit_service.add_entry(
                    invoice,
                    user=context.user_id,
                    action=AuditAction.UPDATE,
                    reason=AuditMessages.INVOICE_UPDATED.CS,
                    changes=changes,
                )

            for order in cls._get_related_outbound_orders(invoice):
                outbound_orders_service.sync_state_from_invoice(order, context)

        updated_invoice = cls._get_invoice_queryset().get(pk=invoice.pk)
        return invoice_orm_to_detail_schema(updated_invoice)

    @classmethod
    def update_invoice_items(
        cls,
        invoice_code: str,
        params: InvoiceItemsUpdateSchema,
        context: RequestContext,
    ) -> InvoiceDetailSchema:
        """
        Manual correction of the invoice rows (amounts and unit prices). A row whose
        values changed gets its total recomputed (rounded to the cent); untouched rows
        keep their frozen total. Flags the invoice as manually edited if anything moved.
        """
        try:
            invoice = cls._get_invoice_queryset().get(code=invoice_code)
        except Invoice.DoesNotExist as exc:
            raise NotFoundException(f"Invoice not found: {invoice_code}") from exc

        requested_ids = [row.id for row in params.items]
        if len(set(requested_ids)) != len(requested_ids):
            raise WarehouseItemBadRequestError("Invoice item listed more than once.")

        items_by_id = {item.pk: item for item in invoice.items.all()}
        unknown_ids = [pk for pk in requested_ids if pk not in items_by_id]
        if unknown_ids:
            raise WarehouseItemBadRequestError(
                "Items do not belong to the invoice: "
                + ", ".join(str(pk) for pk in unknown_ids)
            )

        changes: dict[str, dict[str, str | None]] = {}
        changed_items: list[InvoiceItem] = []
        for row in params.items:
            item = items_by_id[row.id]
            amount = to_amount(row.amount)
            unit_price = to_cents(row.unit_price)
            if amount == item.amount and unit_price == item.unit_price:
                continue
            old = f"{item.amount} x {item.unit_price} = {item.total_price}"
            item.amount = amount
            item.unit_price = unit_price
            item.total_price = row_total(amount, unit_price)
            changed_items.append(item)
            changes[f"item {item.index + 1} ({item.product_code})"] = {
                "old": old,
                "new": f"{amount} x {unit_price} = {item.total_price}",
            }

        if changed_items:
            with transaction.atomic():
                InvoiceItem.objects.bulk_update(
                    changed_items, ["amount", "unit_price", "total_price", "changed"]
                )
                invoice.is_manually_edited = True
                invoice.save(update_fields=["is_manually_edited", "changed"])
                audit_service.add_entry(
                    invoice,
                    user=context.user_id,
                    action=AuditAction.UPDATE,
                    reason=AuditMessages.INVOICE_ITEMS_EDITED.CS,
                    changes=changes,
                )

        return invoice_orm_to_detail_schema(
            cls._get_invoice_queryset().get(pk=invoice.pk)
        )

    @classmethod
    def confirm_invoice(
        cls,
        invoice_code: str,
        context: RequestContext,
        taxable_supply_date: date | None = None,
    ) -> InvoiceDetailSchema:
        """Outbound invoice awaiting confirmation -> confirmed: stores the DUZP."""
        try:
            invoice = cls._get_invoice_queryset().get(code=invoice_code)
        except Invoice.DoesNotExist as exc:
            raise NotFoundException(f"Invoice not found: {invoice_code}") from exc

        if not invoice.outbound_orders.exists():
            raise WarehouseItemBadRequestError(
                "Only an outbound invoice can be confirmed."
            )
        if invoice.status != "awaiting_confirmation":
            raise WarehouseItemBadRequestError("Invoice is already confirmed.")

        resolved_date = taxable_supply_date or timezone.localdate()
        with transaction.atomic():
            invoice.taxable_supply_date = resolved_date
            invoice.save(update_fields=["taxable_supply_date", "changed"])
            audit_service.add_entry(
                invoice,
                user=context.user_id,
                action=AuditAction.UPDATE,
                reason=AuditMessages.INVOICE_CONFIRMED.CS,
                changes={
                    "taxable_supply_date": {
                        "old": None,
                        "new": resolved_date.isoformat(),
                    }
                },
            )

        confirmed = cls._get_invoice_queryset().get(pk=invoice.pk)
        return invoice_orm_to_detail_schema(confirmed)

    @classmethod
    def mark_invoice_paid(
        cls,
        invoice_code: str,
        context: RequestContext,
        paid_date: date | None = None,
    ) -> InvoiceDetailSchema:
        from apps.warehouse.core.services.outbound_orders import outbound_orders_service

        invoice = cls._get_invoice_queryset().get(code=invoice_code)
        if invoice.taxable_supply_date is None:
            raise WarehouseItemBadRequestError(
                "Only a confirmed invoice can be marked as paid."
            )
        resolved_paid_date = paid_date or timezone.localdate()
        old_paid_date = invoice.paid_date.isoformat() if invoice.paid_date else None

        with transaction.atomic():
            invoice.paid_date = resolved_paid_date
            invoice.save(update_fields=["paid_date", "changed"])

            audit_service.add_entry(
                invoice,
                user=context.user_id,
                action=AuditAction.UPDATE,
                reason=AuditMessages.INVOICE_MARKED_AS_PAID.CS,
                changes={
                    "paid_date": {
                        "old": old_paid_date,
                        "new": resolved_paid_date.isoformat(),
                    }
                },
            )

            for order in cls._get_related_outbound_orders(invoice):
                outbound_orders_service.sync_state_from_invoice(order, context)

        paid_invoice = cls._get_invoice_queryset().get(pk=invoice.pk)
        return invoice_orm_to_detail_schema(paid_invoice)

    @staticmethod
    def record_email_status(audit_ref: dict | None, status: InvoiceEmailStatus) -> bool:
        """
        Stores the outcome of an e-mail delivery on the invoice the `audit_ref`
        points to (last attempt wins). Other records are ignored. Best effort - a
        vanished invoice must never break the e-mail job. Returns whether it was set.
        """
        if not audit_ref or (audit_ref.get("app_label"), audit_ref.get("model")) != (
            Invoice._meta.app_label,
            Invoice._meta.model_name,
        ):
            return False
        pk = audit_ref.get("pk")
        if pk is None:
            return False
        return bool(Invoice.objects.filter(pk=pk).update(email_status=status))


invoice_service = InvoicesService()
