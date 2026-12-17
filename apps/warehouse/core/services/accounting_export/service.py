"""Builds accounting documents from invoices / credit notes and hands them to an exporter."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from django.utils import timezone

from apps.warehouse.core.exceptions import (
    NotFoundException,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.invoice_money import row_total, signed_total, to_cents
from apps.warehouse.core.schemas.base_orders import CreditNoteDirection
from apps.warehouse.core.schemas.invoice import InvoiceBulkExportSchema
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.orders import (
    CreditNoteState,
    CreditNoteToCustomer,
    CreditNoteToSupplier,
    Invoice,
)
from apps.warehouse.models.product import DEFAULT_TAX_RATE, StockProduct

from . import abra_flexi
from .document import ExportDocument, ExportParty, group_lines


class AccountingSystem(StrEnum):
    ABRA_FLEXI = "abra_flexi"


@dataclass(frozen=True)
class _Exporter:
    export: Callable[[list[ExportDocument]], bytes]
    content_type: str
    extension: str


# add new accounting systems here
_EXPORTERS: dict[AccountingSystem, _Exporter] = {
    AccountingSystem.ABRA_FLEXI: _Exporter(
        abra_flexi.export_documents, abra_flexi.CONTENT_TYPE, abra_flexi.FILE_EXTENSION
    ),
}


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    content_type: str
    filename: str


def _party(customer: Customer | None) -> ExportParty | None:
    if customer is None:
        return None
    return ExportParty(
        code=customer.code,
        name=customer.name,
        street=customer.street,
        city=customer.city,
        postal_code=customer.postal_code,
        state=customer.state,
        identification=customer.identification,
        tax_identification=customer.tax_identification,
    )


def _type_info_by_code(codes: Iterable[str]) -> dict[str, tuple[Decimal, str | None]]:
    """(VAT rate, analytical account) of the product type by product code."""
    return {
        code: (rate, account)
        for code, rate, account in StockProduct.objects.filter(
            code__in=set(codes)
        ).values_list("code", "type__tax_rate", "type__analytical_account")
    }


def _product_type_info(product: StockProduct) -> tuple[Decimal, str | None]:
    return product.type.tax_rate, product.type.analytical_account


MAX_BULK_EXPORT_INVOICES = 1000


class AccountingExportService:
    @staticmethod
    def _invoice_document(invoice: Invoice) -> ExportDocument:
        incoming = invoice.inbound_orders.exists()
        rows: list[tuple[Decimal, str | None, Decimal]] = []
        if incoming:
            for order in invoice.inbound_orders.prefetch_related(
                "items__stock_product__type"
            ):
                for order_item in order.items.all():
                    rate, account = _product_type_info(order_item.stock_product)
                    rows.append((rate, account, to_cents(order_item.total_price)))
        else:
            info = _type_info_by_code(i.product_code for i in invoice.items.all())
            for row in invoice.items.all():
                rate, account = info.get(row.product_code, (DEFAULT_TAX_RATE, None))
                rows.append(
                    (rate, account, signed_total(row.total_price, row.is_returned))
                )
        return ExportDocument(
            kind="invoice",
            incoming=incoming,
            code=invoice.code,
            external_code=invoice.external_code,
            issued_date=invoice.issued_date,
            taxable_supply_date=invoice.taxable_supply_date,
            due_date=invoice.due_date,
            currency=invoice.currency,
            note=invoice.note,
            description=invoice.codes,
            partner=_party(invoice.supplier if incoming else invoice.customer),
            lines=group_lines(rows),
        )

    @staticmethod
    def _credit_note_document(
        direction: CreditNoteDirection, code: str
    ) -> ExportDocument:
        incoming = direction == CreditNoteDirection.RECEIVED
        model = CreditNoteToSupplier if incoming else CreditNoteToCustomer
        try:
            note = model.objects.select_related(
                "order__supplier" if incoming else "order__customer", "order__invoice"
            ).get(code=code)
        except model.DoesNotExist as exc:
            raise NotFoundException(f"Credit note not found: {code}") from exc
        if note.state != CreditNoteState.CONFIRMED:
            raise WarehouseItemBadRequestError(
                "Only a confirmed credit note can be exported.", http_status=422
            )
        rows: list[tuple[Decimal, str | None, Decimal]] = []
        for item in note.items.select_related("stock_product__type"):
            account = item.stock_product.type.analytical_account
            rows.append(
                (
                    Decimal(item.tax_rate),
                    account,
                    row_total(item.amount, item.unit_price),
                )
            )
        order = note.order
        parent = order.invoice
        return ExportDocument(
            kind="credit_note",
            incoming=incoming,
            code=note.code,
            external_code=None,
            issued_date=note.confirmed_date,
            taxable_supply_date=note.confirmed_date,
            due_date=note.confirmed_date,
            currency=parent.currency if parent else "CZK",
            note=note.note,
            description=note.reason
            or (f"Dobropis k faktuře {parent.code}" if parent else None),
            partner=_party(order.supplier if incoming else order.customer),
            parent_code=parent.code if parent else None,
            lines=group_lines(rows),
        )

    @staticmethod
    def _render(system: AccountingSystem, document: ExportDocument) -> ExportFile:
        exporter = _EXPORTERS[AccountingSystem(system)]
        return ExportFile(
            content=exporter.export([document]),
            content_type=exporter.content_type,
            filename=f"{document.code}.{exporter.extension}",
        )

    @classmethod
    def export_invoice(cls, code: str, system: AccountingSystem) -> ExportFile:
        try:
            invoice = Invoice.objects.select_related("customer", "supplier").get(
                code=code
            )
        except Invoice.DoesNotExist as exc:
            raise NotFoundException(f"Invoice not found: {code}") from exc
        cls._require_taxable_supply_date([invoice])
        return cls._render(system, cls._invoice_document(invoice))

    @staticmethod
    def _require_taxable_supply_date(invoices: list[Invoice]) -> None:
        """Unconfirmed invoices (no DUZP) can not be exported - nothing is exported then."""
        missing = [i.code for i in invoices if i.taxable_supply_date is None]
        if missing:
            raise WarehouseItemBadRequestError(
                "Invoices without taxable supply date can not be exported: "
                + ", ".join(missing)
            )

    @classmethod
    def _bulk_invoices(cls, selection: InvoiceBulkExportSchema) -> list[Invoice]:
        if bool(selection.codes) == bool(selection.filters):
            raise WarehouseItemBadRequestError(
                "Provide either invoice codes or filters.", http_status=422
            )
        if selection.codes is not None and selection.codes:
            codes = list(dict.fromkeys(selection.codes))
            if len(codes) > MAX_BULK_EXPORT_INVOICES:
                raise cls._too_many()
            invoices = {
                i.code: i
                for i in Invoice.objects.select_related("customer", "supplier").filter(
                    code__in=codes
                )
            }
            missing = [c for c in codes if c not in invoices]
            if missing:
                raise NotFoundException(f"Invoice not found: {', '.join(missing)}")
            return [invoices[c] for c in codes]

        assert selection.filters is not None
        # local import: invoices service pulls in a lot of the app
        from apps.warehouse.core.services.invoices import invoice_service

        get = (
            invoice_service.get_inbound_invoices
            if selection.filters.direction == "inbound"
            else invoice_service.get_outbound_invoices
        )
        qs = get(None, selection.filters)
        if qs.count() > MAX_BULK_EXPORT_INVOICES:
            raise cls._too_many()
        return list(qs)

    @staticmethod
    def _too_many() -> WarehouseItemBadRequestError:
        return WarehouseItemBadRequestError(
            f"Too many invoices, at most {MAX_BULK_EXPORT_INVOICES} can be exported at once.",
            http_status=422,
        )

    @classmethod
    def export_invoices(
        cls, selection: InvoiceBulkExportSchema, system: AccountingSystem
    ) -> ExportFile:
        invoices = cls._bulk_invoices(selection)
        if not invoices:
            raise WarehouseItemBadRequestError(
                "No invoices match the selection.", http_status=422
            )
        cls._require_taxable_supply_date(invoices)
        exporter = _EXPORTERS[AccountingSystem(system)]
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
        return ExportFile(
            content=exporter.export([cls._invoice_document(i) for i in invoices]),
            content_type=exporter.content_type,
            filename=f"abra-export-{stamp}.{exporter.extension}",
        )

    @classmethod
    def export_credit_note(
        cls, direction: CreditNoteDirection, code: str, system: AccountingSystem
    ) -> ExportFile:
        return cls._render(system, cls._credit_note_document(direction, code))


accounting_export_service = AccountingExportService()
