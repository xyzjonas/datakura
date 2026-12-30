"""What each printable document offers to the layout: attributes (catalog) and values.

Every document kind is normalised into the same shape - header attributes, two parties,
item rows and summaries - so one base template can print all of them. The catalog lists
which attributes the admin may pick for each block.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from functools import partial
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Max, Model, Prefetch, Q
from django.forms.models import model_to_dict
from django.utils import timezone

from apps.warehouse.core.countries import country_name
from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.core.item_barcode import (
    issued_item_barcode as _issued_item_barcode,
    item_barcode as _item_barcode,
    primary_code as _primary_code,
)
from apps.warehouse.core.schemas.document_templates import DocumentRecordSchema
from apps.warehouse.core.schemas.base_orders import CreditNoteDirection
from apps.warehouse.core.schemas.invoice import BankAccountSchema, InvoiceDetailSchema
from apps.warehouse.core.schemas.credit_notes import (
    CreditNoteFilterSchema,
)
from apps.warehouse.core.services import payment_qr
from apps.warehouse.core.services.credit_notes import credit_notes_service
from apps.warehouse.core.services.invoices import invoice_service
from apps.warehouse.core.services.outbound_calculations import (
    outbound_calculations_service,
)
from apps.warehouse.core.services.outbound_orders import outbound_orders_service
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.customer import ContactPerson, Customer
from apps.warehouse.models.barcode import prefetch_barcodes
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
)
from apps.warehouse.models.packaging import UnitOfMeasure
from apps.warehouse.models.warehouse import WarehouseItem
from apps.warehouse.models.orders import (
    CreditNoteToCustomer,
    CreditNoteToSupplier,
    InboundOrder,
    Invoice,
    OutboundCalculation,
    OutboundOrder,
    OutboundOrderItem,
)
from apps.warehouse.models.shipping import OutboundOrderShipping
from apps.warehouse.models.product import DEFAULT_TAX_RATE, StockProduct
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderState,
)

logger = logging.getLogger(__name__)

MAX_RECORDS = 50
RETURNED_SUFFIX = " (vratka)"


class Kind(StrEnum):
    TEXT = "text"
    DATE = "date"
    DATETIME = "datetime"
    QUANTITY = "quantity"  # up to 4 decimals
    MONEY = "money"  # 2 decimals + the currency of the document
    PERCENT = "percent"  # no trailing zeros + " %"
    LOGO = "logo"  # the uploaded logo image (a data URL)
    QR = "qr"  # a generated QR code image (a data URL)


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str  # default caption
    kind: Kind = Kind.TEXT


@dataclass
class DocumentData:
    code: str
    currency: str | None
    header: dict[str, Any]
    customer: dict[str, Any] | None
    supplier: dict[str, Any] | None
    items: list[dict[str, Any]]
    summaries: dict[str, Any]
    # customer doesn't need the origin country -> templates drop that column
    hide_origin_country: bool = False
    # language of the captions and country names (cs | en)
    lang: str = "cs"
    # report documents: one section per row (attributes + an inspection table)
    report_items: list[dict[str, Any]] = field(default_factory=list)
    # placeholders of the rich text blocks (`{{key}}` -> raw value), conformity declaration
    text_values: dict[str, Any] = field(default_factory=dict)
    # VAT recap per tax rate ({tax_rate, base, tax, total}), invoice only
    tax_summary: list[dict[str, Any]] = field(default_factory=list)
    # delivery note: ship-to address / contact lines, `{"address": [...], "contact": [...]}`
    shipping_footer: dict[str, list[str]] | None = None

    def __post_init__(self) -> None:
        add_base_units(self.items)
        add_origin_names(self.items, self.lang)
        add_origin_names(self.report_items, self.lang)


F = FieldDef
PARTY_FIELDS = [
    F("name", "Název"),
    F("address", "Adresa"),
    F("street", "Ulice"),
    F("city", "Město"),
    F("postal_code", "PSČ"),
    F("country", "Země"),
    F("identification", "IČO"),
    F("tax_identification", "DIČ"),
    F("email", "E-mail"),
    F("phone", "Telefon"),
    F("code", "Kód"),
]

# the selected contact person of the document (orders, offers, ...)
CONTACT_FIELDS = [
    F("contact_name", "Kontakt - jméno"),
    F("contact_email", "Kontakt - e-mail"),
    F("contact_phone", "Kontakt - telefon"),
    F("contact_address", "Kontakt - adresa"),
    F("contact_street", "Kontakt - ulice"),
    F("contact_city", "Kontakt - město"),
    F("contact_postal_code", "Kontakt - PSČ"),
    F("contact_country", "Kontakt - země"),
    F("contact_note", "Kontakt - poznámka"),
]
# "Způsob dopravy": the shipping snapshot of the outbound order (see `_shipping_values`)
SHIPPING_FIELDS = [
    F("shipping_type", "Způsob dopravy"),
    F("package_number", "Číslo balíku"),
    F("dimensions", "Rozměry (Š x V x H)"),
    F("shipping_price", "Cena dopravy", Kind.MONEY),
    F("shipping_price_with_vat", "Cena dopravy s DPH", Kind.MONEY),
]
SHIPPED_DATE = F("shipped_date", "Datum odeslání", Kind.DATETIME)
DOCUMENT_CODE = F("code", "Kód dokladu")
# evaluated when the document is printed (not stored)
PRINTED_AT = F("printed_at", "Vytištěno", Kind.DATETIME)
# the logo image of the layout, placeable anywhere in the header or the parties
LOGO = F("logo", "Logo", Kind.LOGO)

ITEM_INDEX = F("index", "#")
PRODUCT_CODE = F("product_code", "Kód")
PRODUCT_NAME = F("product_name", "Název")
AMOUNT = F("amount", "Množství", Kind.QUANTITY)
UNIT = F("unit", "MJ")
# the amount recounted to the base unit of measure: 5 x "100ks" -> 500 "ks"
BASE_AMOUNT = F("base_amount", "Množství v základní MJ", Kind.QUANTITY)
BASE_UNIT = F("base_unit", "Základní MJ")
UNIT_PRICE = F("unit_price", "Cena / MJ", Kind.MONEY)
TOTAL_PRICE = F("total_price", "Celkem", Kind.MONEY)
UNIT_PRICE_WITH_TAX = F("unit_price_with_tax", "Cena s DPH", Kind.MONEY)
TOTAL_PRICE_WITH_TAX = F("total_price_with_tax", "Cena celkem s DPH", Kind.MONEY)
TAX_RATE = F("tax_rate", "Sazba DPH", Kind.PERCENT)
ORIGIN = F("origin_country", "Země původu - ISO")
ORIGIN_NAME = F("origin_country_name", "Země původu")
BATCH = F("batch", "Šarže")
NORM = F("norm", "Norma")
DELIVERY_CODE = F("delivery_code", "Dodací kód")
# the warehouse item's scannable code - see `_item_barcode`
ITEM_BARCODE = F("item_barcode", "Čárový kód položky")
# the customer's / supplier's own code of the related order
ORDER_EXTERNAL_CODE = F("external_code", "Externí číslo")
# code of the certification attached to the item's batch
CERTIFICATION = F("certification", "Certifikace")
# name of the package type the order item asks for
PACKAGE_TYPE = F("package_type", "Typ balení")

ITEMS_COUNT = F("items_count", "Počet položek", Kind.QUANTITY)
TOTAL_QUANTITY = F("total_quantity", "Celkové množství", Kind.QUANTITY)
WEIGHT = F("weight", "Hmotnost", Kind.QUANTITY)
TOTAL_WEIGHT = F("total_weight", "Celková hmotnost", Kind.QUANTITY)
TOTAL_AMOUNT = F("total_amount", "Celkem", Kind.MONEY)
TOTAL_AMOUNT_WITH_TAX = F("total_amount_with_tax", "Celkem s DPH", Kind.MONEY)

# English captions of the attributes (documents in English; the keys are the same)
EN_LABELS = {
    "name": "Name",
    "weight": "Weight",
    "total_weight": "Total weight",
    "address": "Address",
    "street": "Street",
    "city": "City",
    "postal_code": "Postal code",
    "country": "Country",
    "identification": "Reg. no.",
    "tax_identification": "VAT no.",
    "email": "E-mail",
    "phone": "Phone",
    "code": "Code",
    "printed_at": "Printed",
    "logo": "Logo",
    "origin_country": "Country of origin - ISO",
    "origin_country_name": "Country of origin",
}
EN_HEADER_LABELS = {"code": "Document code"}


@dataclass(frozen=True)
class DocumentSpec:
    target: DocumentTarget
    header_fields: list[FieldDef]
    item_columns: list[FieldDef]
    summaries: list[FieldDef]
    list_records: Callable[[str | None], list[DocumentRecordSchema]]
    build: Callable[[str], DocumentData]
    get_record: Callable[[str], Model]  # the record itself (audit trail)
    has_contact: bool = False  # the document has a contact person of the customer
    # attributes only the labels print (one label per warehouse item, not per product)
    label_columns: list[FieldDef] = field(default_factory=list)
    # attributes of the per-order header row of the items table (invoice only)
    order_header_fields: list[FieldDef] = field(default_factory=list)
    # the un-aggregated rows (one per warehouse item) feeding the labels
    build_items: Callable[[str], DocumentData] | None = None
    # attributes of the per-item report sections (report documents only, else empty)
    report_fields: list[FieldDef] = field(default_factory=list)
    lang: str = "cs"  # language of the default captions (cs | en)
    # declaration of conformity: two rich text blocks around the signature
    has_text_blocks: bool = False
    # the items table may be followed by a VAT recap table (invoice only)
    has_tax_summary: bool = False
    # outgoing documents: shipping snapshot fields (header + customer) and the ship-to block
    has_shipping: bool = False

    @property
    def build_for_labels(self) -> Callable[[str], DocumentData]:
        return self.build_items or self.build

    _by_block: dict[str, dict[str, FieldDef]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    @property
    def is_report(self) -> bool:
        return bool(self.report_fields)

    @property
    def is_manufacturing_document(self) -> bool:
        """Prints a manufacturing order: customer only, when/where line and signature."""
        return self.is_report or self.has_text_blocks

    @property
    def customer_fields(self) -> list[FieldDef]:
        return [
            *PARTY_FIELDS,
            *(CONTACT_FIELDS if self.has_contact else []),
            *(SHIPPING_FIELDS if self.has_shipping else []),
            PRINTED_AT,
            LOGO,
        ]

    def fields_of(self, block: str) -> dict[str, FieldDef]:
        """Attributes of a block by key.

        "header" | "supplier" | "customer" | "items" | "summaries" | "order_header"
        """
        if not self._by_block:
            blocks = dict(
                header=(DOCUMENT_CODE, PRINTED_AT, LOGO, *self.header_fields),
                supplier=(*PARTY_FIELDS, PRINTED_AT, LOGO),
                customer=self.customer_fields,
                items=(*self.item_columns, PRINTED_AT),
                summaries=(*self.summaries, PRINTED_AT),
                order_header=self.order_header_fields,
                report=(*self.report_fields, PRINTED_AT),
            )
            self._by_block.update(
                {
                    name: {f.key: self._localised(name, f) for f in defs}
                    for name, defs in blocks.items()
                }
            )
        return self._by_block[block]

    def _localised(self, block: str, definition: FieldDef) -> FieldDef:
        """The attribute with its caption in the language of the document."""
        if self.lang != "en":
            return definition
        label = (
            EN_HEADER_LABELS.get(definition.key) if block == "header" else None
        ) or EN_LABELS.get(definition.key)
        return replace(definition, label=label) if label else definition


# --- helpers -----------------------------------------------------------------------


def _address(street: Any, city: Any, postal_code: Any) -> str:
    locality = " ".join(p for p in (postal_code, city) if p)
    return ", ".join(p for p in (street, locality) if p)


def _contact_values(contact: dict[str, Any] | None) -> dict[str, Any]:
    if not contact:
        return {}
    return {
        "contact_name": _contact_name(contact),
        "contact_email": contact.get("email"),
        "contact_phone": contact.get("phone"),
        "contact_address": _address(
            contact.get("street"), contact.get("city"), contact.get("postal_code")
        ),
        "contact_street": contact.get("street"),
        "contact_city": contact.get("city"),
        "contact_postal_code": contact.get("postal_code"),
        "contact_country": contact.get("state"),
        "contact_note": contact.get("note"),
    }


def _party(
    code: str | None, contact: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    customer = Customer.objects.filter(code=code).first() if code else None
    if customer is None:
        return None
    return {
        **_contact_values(contact),
        "name": customer.name,
        "address": _address(customer.street, customer.city, customer.postal_code),
        "street": customer.street,
        "city": customer.city,
        "postal_code": customer.postal_code,
        "country": customer.state,
        "identification": customer.identification,
        "tax_identification": customer.tax_identification,
        "email": customer.email,
        "phone": customer.phone,
        "code": customer.code,
    }


def _hides_origin(customer_code: str | None) -> bool:
    """Origin country is printed only for customers flagged as requiring it."""
    if not customer_code:
        return False
    return Customer.objects.filter(
        code=customer_code, requires_origin_country=False
    ).exists()


def _order_contact(order_code: str) -> dict[str, Any] | None:
    """Contact person of an outbound order (the warehouse order only references it)."""
    contact = ContactPerson.objects.filter(outbound_orders__code=order_code).first()
    return model_to_dict(contact) if contact else None


def _contact_name(contact: dict[str, Any] | None) -> str | None:
    if not contact:
        return None
    parts = (
        contact.get("title_pre"),
        contact.get("first_name"),
        contact.get("middle_name"),
        contact.get("last_name"),
        contact.get("title_post"),
    )
    return " ".join(p for p in parts if p) or None


def add_base_units(items: list[dict[str, Any]]) -> None:
    """Gives every item `base_amount` / `base_unit`: its amount in the base unit of
    measure of its unit ("5 x 100ks" -> 500 ks). A unit without a base one (or an unknown
    one) stays as it is - the base values are then the plain amount and unit."""
    names = {str(i["unit"]) for i in items if i.get("unit")}
    units = {
        u.name: u
        for u in UnitOfMeasure.objects.filter(name__in=names).select_related("base_uom")
    }
    for item in items:
        amount, unit = item.get("amount"), item.get("unit")
        uom = units.get(str(unit)) if unit else None
        if uom and uom.base_uom and uom.amount_of_base_uom and amount is not None:
            item["base_amount"] = _dec(amount) * uom.amount_of_base_uom
            item["base_unit"] = uom.base_uom.name
        else:
            item["base_amount"], item["base_unit"] = amount, unit


def add_origin_names(items: list[dict[str, Any]], lang: str = "cs") -> None:
    """Gives every item `origin_country_name`: the name of its origin country in `lang`."""
    for item in items:
        item["origin_country_name"] = country_name(item.get("origin_country"), lang)


def _dec(value: Any) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def _sum(rows: list[dict[str, Any]], key: str) -> Decimal:
    return sum((_dec(r[key]) for r in rows if r.get(key) is not None), Decimal("0"))


def _with_tax(amount: Any, tax_rate: Any) -> Decimal:
    """Net amount + VAT; a product without a known rate gets the default one."""
    rate = DEFAULT_TAX_RATE if tax_rate is None else _dec(tax_rate)
    return (_dec(amount) * (1 + rate / 100)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _total_with_tax(items: list[dict[str, Any]]) -> Decimal:
    """Czech rule: VAT is applied to the sum of the net rows of each rate, not per row."""
    net_by_rate: dict[Decimal, Decimal] = defaultdict(Decimal)
    for item in items:
        rate = DEFAULT_TAX_RATE if item.get("tax_rate") is None else item["tax_rate"]
        net_by_rate[_dec(rate)] += _dec(item.get("total_price"))
    return sum(
        (_with_tax(net, rate) for rate, net in net_by_rate.items()), Decimal("0")
    )


def tax_summary_rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Base, VAT and total per tax rate (sorted by rate) and a final total row (rate None).

    Same Czech rule as `_total_with_tax`: VAT is applied to the sum of each rate.
    """
    net_by_rate: dict[Decimal, Decimal] = defaultdict(Decimal)
    for item in items:
        rate = DEFAULT_TAX_RATE if item.get("tax_rate") is None else item["tax_rate"]
        net_by_rate[_dec(rate)] += _dec(item.get("total_price"))
    rows: list[dict[str, Any]] = []
    for rate, base in sorted(net_by_rate.items()):
        total = _with_tax(base, rate)
        rows.append(
            {"tax_rate": rate, "base": base, "tax": total - base, "total": total}
        )
    if rows:
        rows.append(
            {
                "tax_rate": None,
                **{
                    k: sum((r[k] for r in rows), Decimal("0"))
                    for k in ("base", "tax", "total")
                },
            }
        )
    return rows


def _tax_rates_by_code(codes: Iterable[str]) -> dict[str, Decimal]:
    """VAT rate (of the product type) by product code."""
    return dict(
        StockProduct.objects.filter(code__in=set(codes)).values_list(
            "code", "type__tax_rate"
        )
    )


def _negate(value: Any) -> Any:
    """Flip the sign of a number; zero stays zero (never "-0")."""
    return -value if value else value


def _price_item(item: dict[str, Any], *, unit_price: Any, total_price: Any) -> dict:
    """Item row of a priced document; goods taken back are subtracted."""
    returned = bool(item.get("is_returned"))
    product = item["product"]
    sign = -1 if returned else 1
    signed_total = _dec(total_price) * sign
    return {
        "index": item["index"] + 1 if item.get("index") is not None else None,
        "product_code": product["code"],
        # the customer's own code when the order carries one, ours otherwise - never empty
        "delivery_code": item.get("customer_product_code") or product["code"],
        "product_name": product["name"] + (RETURNED_SUFFIX if returned else ""),
        "norm": (product.get("norm") or {}).get("label"),
        "amount": item["amount"],
        # kg; rows without a known product weight weigh nothing
        "weight": (
            0
            if product.get("non_physical")
            else _dec(item["amount"]) * _dec(product.get("unit_weight")) * sign
        ),
        "unit": product.get("unit"),
        "unit_price": unit_price,
        "unit_price_with_tax": _with_tax(unit_price, product.get("tax_rate")),
        "total_price": signed_total,
        "total_price_with_tax": _with_tax(signed_total, product.get("tax_rate")),
        "tax_rate": product.get("tax_rate"),
        "origin_country": item.get("required_origin_country")
        or item.get("origin_country"),
        "customer_product_code": item.get("customer_product_code"),
        "note": item.get("note"),
        "non_physical": bool(product.get("non_physical")),
    }


def _priced_summaries(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "items_count": len(items),
        "total_quantity": _sum(items, "amount"),
        "total_weight": _sum(items, "weight"),
        "total_amount": _sum(items, "total_price"),
        "total_amount_with_tax": _total_with_tax(items),
    }


def order_summary(order_code: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Values of the per-order header row, computed from the invoice's own rows."""
    return {"order_code": order_code, **_priced_summaries(items)}


def _record_getter(model: type[Model]) -> Callable[[str], Model]:
    """Lookup of the record by its code, for the audit trail"""

    def get(code: str) -> Model:
        try:
            return model.objects.get(code=code)  # type: ignore[attr-defined]
        except ObjectDoesNotExist:
            raise NotFoundException(f"{model._meta.verbose_name} '{code}' not found")

    return get


def _record(code: str, *parts: Any) -> DocumentRecordSchema:
    label = " · ".join(str(p) for p in (code, *parts) if p)
    return DocumentRecordSchema(code=code, label=label)


def _customer_name(order: Any) -> str | None:
    customer = getattr(order, "customer", None)
    return customer.name if customer else None


# --- invoice -----------------------------------------------------------------------


def _list_invoices(q: str | None) -> list[DocumentRecordSchema]:
    qs = invoice_service.get_outbound_invoices()
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(customer__name__icontains=q))
    return [_record(i.code, _customer_name(i)) for i in qs[:MAX_RECORDS]]


def _account_number(account: BankAccountSchema | None) -> str | None:
    if account is None or not account.account_number:
        return None
    if account.bank_code:
        return f"{account.account_number}/{account.bank_code}"
    return account.account_number


def payment_qr_result(
    invoice: InvoiceDetailSchema, account: BankAccountSchema | None
) -> tuple[str | None, list[payment_qr.QrIssue]]:
    """QR data URI (None when it cannot be built) plus the reasons why."""
    if account is None:
        return None, [payment_qr.QrIssue("no_bank_account", "error", "no bank account")]
    issues = payment_qr.validate_payment_qr(
        iban=account.iban, amount=invoice.total_price
    )
    if issues:
        return None, issues
    try:
        payload = payment_qr.build_spayd(
            iban=account.iban,
            amount=invoice.total_price,
            currency=invoice.currency,
            invoice_code=invoice.code,
            message=invoice.code,
        )
        if payload is None:  # unreachable after validation, kept for safety
            return None, [
                payment_qr.QrIssue("qr_generation_failed", "error", "no payload")
            ]
        return payment_qr.to_svg_data_uri(payload), []
    except Exception as exc:
        logger.exception("Payment QR generation failed for %s", invoice.code)
        return None, [
            payment_qr.QrIssue(
                "qr_generation_failed", "error", f"QR generation failed: {exc}"
            )
        ]


def _payment_qr(
    invoice: InvoiceDetailSchema, account: BankAccountSchema | None
) -> str | None:
    """SPAYD QR of the invoice (any state); none when it cannot be built."""
    uri, issues = payment_qr_result(invoice, account)
    for issue in issues:
        if issue.code != "qr_generation_failed":  # already logged with traceback
            logger.warning("Payment QR skipped for %s: %s", invoice.code, issue.message)
    return uri


def _build_invoice(code: str) -> DocumentData:
    invoice = invoice_service.get_invoice(code)
    # the invoice's own (possibly hand-corrected) rows - never the orders
    tax_rates = _tax_rates_by_code(i.product_code for i in invoice.items)
    items = [
        _price_item(
            {
                "index": item.index,
                "product": {
                    "code": item.product_code,
                    "name": item.product_name,
                    "unit": item.unit,
                    "tax_rate": tax_rates.get(item.product_code),
                },
                "amount": item.amount,
                "is_returned": item.is_returned,
            },
            unit_price=item.unit_price,
            total_price=item.total_price,
        )
        | {"order_code": item.order_code}
        for item in invoice.items
    ]
    payment = invoice.payment_method
    account = invoice.effective_bank_account
    return DocumentData(
        code=invoice.code,
        currency=invoice.currency,
        header={
            "issued_date": invoice.issued_date,
            "due_date": invoice.due_date,
            "taxable_supply_date": invoice.taxable_supply_date or timezone.localdate(),
            "paid_date": invoice.paid_date,
            "payment_method": payment.name if payment else None,
            "bank_account_number": _account_number(account),
            "iban": account.iban if account else None,
            "bank_name": account.bank_name if account else None,
            "swift": account.swift if account else None,
            "variable_symbol": payment_qr.variable_symbol(invoice.code),
            "payment_qr": _payment_qr(invoice, account),
            "external_code": invoice.external_code,
            "currency": invoice.currency,
            "note": invoice.note,
            "codes": invoice.codes,
        },
        customer=_party(invoice.customer.code if invoice.customer else None),
        supplier=_party(invoice.supplier.code if invoice.supplier else None),
        items=items,
        summaries=_priced_summaries(items),
        hide_origin_country=_hides_origin(
            invoice.customer.code if invoice.customer else None
        ),
        tax_summary=tax_summary_rows(items),
    )


# --- credit notes (dobropis) -------------------------------------------------------


def _list_credit_notes(direction: CreditNoteDirection):
    def list_records(q: str | None) -> list[DocumentRecordSchema]:
        qs = credit_notes_service.get_credit_notes(
            direction, CreditNoteFilterSchema(search_term=q)
        )
        return [
            _record(
                n.code,
                n.order.customer.name
                if direction == CreditNoteDirection.ISSUED
                else n.order.supplier.name,
            )
            for n in qs[:MAX_RECORDS]
        ]

    return list_records


def _build_credit_note(direction: CreditNoteDirection):
    def build(code: str) -> DocumentData:
        note = credit_notes_service.get_credit_note(direction, code)
        invoice_code, external_code = credit_notes_service.get_order_references(
            direction, code
        )
        items = [
            _price_item(
                {
                    "index": position,
                    "product": {
                        "code": item.product.code,
                        "name": item.product.name,
                        "unit": item.product.unit,
                        "norm": None,
                        "tax_rate": Decimal(str(item.tax_rate)),
                    },
                    "amount": item.amount,
                },
                unit_price=item.unit_price,
                total_price=item.total_price,
            )
            for position, item in enumerate(note.items)
        ]
        # a credit note prints negative amounts and totals; unit prices stay positive
        for row in items:
            for key in ("amount", "total_price", "total_price_with_tax"):
                row[key] = _negate(row[key])
        return DocumentData(
            code=note.code,
            currency=note.order.currency,
            header={
                "confirmed_date": note.confirmed_date,
                "created": note.created,
                "order_code": note.order.code,
                "invoice_code": invoice_code,
                "external_code": external_code,
                "warehouse_order_code": note.warehouse_order_code,
                "reason": note.reason,
                "note": note.note,
                "currency": note.order.currency,
            },
            customer=_party(note.order.customer.code),
            supplier=_party(note.order.supplier.code),
            items=items,
            summaries=_priced_summaries(items),
            tax_summary=tax_summary_rows(items),
            hide_origin_country=_hides_origin(note.order.customer.code),
        )

    return build


_CREDIT_NOTE_HEADER = [
    F("confirmed_date", "Potvrzeno", Kind.DATE),
    F("created", "Vytvořeno", Kind.DATETIME),
    F("order_code", "Objednávka"),
    F("invoice_code", "Faktura"),
    F("external_code", "Externí kód"),
    F("warehouse_order_code", "Příjemka"),
    F("reason", "Důvod"),
    F("note", "Poznámka"),
    F("currency", "Měna"),
]


# --- outbound order (delivery note) / calculation (offer) --------------------------


def _list_outbound_orders(q: str | None) -> list[DocumentRecordSchema]:
    qs = outbound_orders_service.get_outbound_orders(search_term=q, include_all=True)
    return [_record(o.code, _customer_name(o)) for o in qs[:MAX_RECORDS]]


def _list_offers(q: str | None) -> list[DocumentRecordSchema]:
    qs = outbound_calculations_service.get_calculations(search_term=q, include_all=True)
    return [_record(o.code, _customer_name(o)) for o in qs[:MAX_RECORDS]]


def _kept_rows(doc: Any, only_indexes: set[int] | None = None) -> list[dict[str, Any]]:
    """
    Rows the customer keeps: goods taken back are not on the document - sold rows are
    reduced to the kept amount / total and fully returned rows vanish. `only_indexes`
    restricts the rows to those order item indexes.
    """
    rows = []
    for item in sorted(doc.items, key=lambda i: i.index):
        if only_indexes is not None and item.index not in only_indexes:
            continue
        if item.is_returned or (item.returned_amount and not item.kept_amount):
            continue
        rows.append(
            item.model_dump()
            | {
                "amount": item.kept_amount,
                "document_total_price": item.kept_document_total_price,
            }
        )
    return rows


def _build_outbound_document(
    doc: Any, extra_header: dict[str, Any], only_indexes: set[int] | None = None
) -> DocumentData:
    items = [
        _price_item(
            row,
            unit_price=row["document_unit_price"],
            total_price=row["document_total_price"],
        )
        for row in _kept_rows(doc, only_indexes)
    ]
    return DocumentData(
        code=doc.code,
        currency=doc.document_currency,
        header={
            "external_code": doc.external_code,
            "state": doc.state,
            "created": doc.created,
            "requested_delivery_date": doc.requested_delivery_date,
            "currency": doc.document_currency,
            "contact": _contact_name(doc.contact.model_dump() if doc.contact else None),
            "description": doc.description,
            "note": doc.note,
            **extra_header,
        },
        customer=_party(
            doc.customer.code, doc.contact.model_dump() if doc.contact else None
        ),
        supplier=_party(doc.supplier.code),
        items=items,
        summaries=_priced_summaries(items),
        hide_origin_country=_hides_origin(doc.customer.code),
    )


def _build_outbound_order(code: str) -> DocumentData:
    order = outbound_orders_service.get_outbound_order(code)
    return _build_outbound_document(order, {"fulfilled_date": order.fulfilled_date})


def _clean(*parts: str | None) -> list[str]:
    return [p.strip() for p in parts if p and p.strip()]


def _shipping_footer(order_code: str, lang: str = "cs") -> dict[str, list[str]] | None:
    """Ship-to address and contact lines of the order's shipping snapshot (None when
    there is nothing to print). Without a separate contact the address set doubles as one."""
    shipping = OutboundOrderShipping.objects.filter(order__code=order_code).first()
    if shipping is None:
        return None
    address = _clean(
        shipping.name,
        shipping.street,
        " ".join(_clean(shipping.postal_code, shipping.city)),
        country_name(shipping.state, lang) if shipping.state else None,
    )
    if shipping.has_separate_contact:
        contact = _clean(
            shipping.contact_name, shipping.contact_phone, shipping.contact_email
        )
    else:
        contact = _clean(shipping.name, shipping.phone, shipping.email)
    # the country alone is no address
    if len(address) == 1 and not shipping.street and not shipping.city:
        address = []
    if not address and not contact:
        return None
    return {"address": address, "contact": contact}


def _dimension(value: Any) -> str:
    return f"{_dec(value).normalize():f}"


def _shipping_values(order_code: str) -> dict[str, Any]:
    """Shipping type, package number, dimensions and price of the order (empty values
    when the order has no shipping snapshot)."""
    shipping = (
        OutboundOrderShipping.objects.filter(order__code=order_code)
        .select_related("shipping_type")
        .first()
    )
    if shipping is None:
        return dict.fromkeys(f.key for f in SHIPPING_FIELDS)
    sizes = (shipping.width, shipping.height, shipping.depth)
    return {
        "shipping_type": (
            None if shipping.shipping_type.is_unknown else shipping.shipping_type.name
        ),
        "package_number": shipping.package_number or None,
        "dimensions": (
            " x ".join(_dimension(v) for v in sizes)
            if all(v is not None for v in sizes)
            else None
        ),
        "shipping_price": shipping.price,
        "shipping_price_with_vat": shipping.price_with_vat,
    }


def _shipped_date(order_code: str, note_code: str | None = None) -> Any:
    """When the goods left: completion of the výdejka, or the latest completed one of the order."""
    notes = OutboundWarehouseOrder.objects.filter(
        order__code=order_code, completed_date__isnull=False
    )
    if note_code is not None:
        notes = notes.filter(code=note_code)
    return notes.aggregate(latest=Max("completed_date"))["latest"]


def _with_shipping(
    data: DocumentData, order_code: str, note_code: str | None = None
) -> DocumentData:
    """The outgoing document with the shipping values (header + customer), the shipped
    date and the ship-to block."""
    shipping = _shipping_values(order_code)
    return replace(
        data,
        header={
            **data.header,
            **shipping,
            "shipped_date": _shipped_date(order_code, note_code),
        },
        customer={**data.customer, **shipping} if data.customer is not None else None,
        shipping_footer=_shipping_footer(order_code, data.lang),
    )


def _list_delivery_notes(q: str | None) -> list[DocumentRecordSchema]:
    return _list_issue_notes(q)


def _get_delivery_note_record(code: str) -> Model:
    """The výdejka; the order code (e-mail gate of the whole order) is accepted too"""
    if OutboundOrder.objects.filter(code=code).exists():
        return OutboundOrder.objects.get(code=code)
    return _record_getter(OutboundWarehouseOrder)(code)


def _non_physical_indexes(note: Any) -> set[int]:
    """
    Indexes of the parent order rows that are never picked (fees, packaging, services).
    They print on the first (non-cancelled) výdejka of the order only - no duplicates
    on split orders.
    """
    first = (
        OutboundWarehouseOrder.objects.filter(order__code=note.order.code)
        .exclude(state=OutboundWarehouseOrderState.CANCELLED)
        .order_by("created", "pk")
        .first()
    )
    if first is None or first.code != note.code:
        return set()
    return set(
        OutboundOrderItem.objects.filter(
            order__code=note.order.code, stock_product__type__non_physical=True
        ).values_list("index", flat=True)
    )


def _build_delivery_note(code: str) -> DocumentData:
    """
    Delivery note = what ships with one výdejka: the parent order rows still attached
    to it (rows moved to another výdejka are left out). An order code prints the whole
    order (the pickup e-mail).
    """
    if OutboundOrder.objects.filter(code=code).exists():
        return _with_shipping(_build_outbound_order(code), code)
    note = warehouse_service.get_outbound_warehouse_order(code)
    source_ids = {
        item.source_order_item_id
        for item in note.order_items
        if item.source_order_item_id is not None
    }
    indexes = set(
        OutboundOrderItem.objects.filter(pk__in=source_ids).values_list(
            "index", flat=True
        )
    )
    indexes |= _non_physical_indexes(note)
    order = outbound_orders_service.get_outbound_order(note.order.code)
    data = _build_outbound_document(
        order, {"fulfilled_date": order.fulfilled_date}, indexes
    )
    return _with_shipping(replace(data, code=note.code), note.order.code, note.code)


def _build_offer(code: str) -> DocumentData:
    return _build_outbound_document(
        outbound_calculations_service.get_calculation(code), {}
    )


# --- manufacturing order: dimensional report ---------------------------------------

# label per language: (cs, en)
_REPORT_ITEM_FIELDS = [
    ("index", "#", "#", Kind.TEXT),
    (
        "order_external_code",
        "Externí kód OP",
        "Customer order external code",
        Kind.TEXT,
    ),
    ("product_code", "Kód výrobku", "Product code", Kind.TEXT),
    ("product_name", "Název výrobku", "Product name", Kind.TEXT),
    ("in_product_code", "Kód materiálu", "Material product code", Kind.TEXT),
    ("in_product_name", "Název materiálu", "Material product name", Kind.TEXT),
    ("in_amount", "Množství vstup", "Input amount", Kind.QUANTITY),
    ("out_amount", "Množství výstup", "Output amount", Kind.QUANTITY),
    ("part_number", "Číslo dílu", "Part number", Kind.TEXT),
    ("material", "Materiál", "Material", Kind.TEXT),
    ("surface", "Povrch", "Surface", Kind.TEXT),
    ("tested_amount", "Testované množství", "Tested amount", Kind.TEXT),
    ("series_amount", "Množství v sérii", "Series amount", Kind.TEXT),
    ("origin_country", "Země původu - ISO", "Country of origin - ISO", Kind.TEXT),
    ("origin_country_name", "Země původu", "Country of origin", Kind.TEXT),
]
_REPORT_HEADER_FIELDS = [
    ("outbound_order_code", "Zákaznická objednávka", "Customer order", Kind.TEXT),
    ("created", "Vytvořeno", "Created", Kind.DATETIME),
    ("completed_date", "Dokončeno", "Completed", Kind.DATETIME),
    ("description", "Popis", "Description", Kind.TEXT),
    ("note", "Poznámka", "Note", Kind.TEXT),
]


def _report_defs(rows: list[tuple[str, str, str, Kind]], lang: str) -> list[FieldDef]:
    return [F(key, en if lang == "en" else cs, kind) for key, cs, en, kind in rows]


def _list_manufacturing_orders(q: str | None) -> list[DocumentRecordSchema]:
    qs = ManufacturingOrder.objects.select_related("outbound_order")
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(outbound_order__code__icontains=q))
    return [
        _record(o.code, o.outbound_order.code if o.outbound_order else None)
        for o in qs[:MAX_RECORDS]
    ]


def _report_item(
    item: Any, position: int, order_external_code: str | None = None
) -> dict[str, Any]:
    try:
        inspection = item.inspection
    except ObjectDoesNotExist:
        inspection = None
    return {
        "index": position,
        "order_external_code": order_external_code,
        "product_code": item.out_product.code,
        "product_name": item.out_product.name,
        "in_product_code": item.in_product.code,
        "in_product_name": item.in_product.name,
        "in_amount": item.in_amount,
        "out_amount": item.out_amount,
        "part_number": item.part_number,
        "material": item.material,
        "surface": item.surface,
        "tested_amount": item.tested_amount,
        "series_amount": item.series_amount,
        "origin_country": item.required_origin_country,
        # the table as it was entered: verbatim column names and values
        "inspection": {"columns": inspection.columns, "rows": inspection.rows}
        if inspection and inspection.columns
        else None,
    }


def _build_dimensional_report(lang: str) -> Callable[[str], DocumentData]:
    def build(code: str) -> DocumentData:
        order = (
            ManufacturingOrder.objects.select_related("outbound_order__customer")
            .prefetch_related(
                Prefetch(
                    "items",
                    queryset=ManufacturingOrderItem.objects.select_related(
                        "in_product", "out_product", "inspection"
                    ),
                )
            )
            .filter(code=code)
            .first()
        )
        if order is None:
            raise NotFoundException(f"Manufacturing order '{code}' not found")
        customer_order = order.outbound_order
        return DocumentData(
            code=order.code,
            currency=None,
            header={
                "outbound_order_code": customer_order.code if customer_order else None,
                "created": order.created,
                "completed_date": order.completed_date,
                "description": order.description,
                "note": order.note,
            },
            # the customer of the related customer order only, none without one
            customer=_party(customer_order.customer.code) if customer_order else None,
            supplier=None,
            items=[],
            summaries={},
            lang=lang,
            report_items=[
                _report_item(
                    item,
                    position,
                    customer_order.external_code if customer_order else None,
                )
                for position, item in enumerate(order.items.all(), start=1)
            ],
        )

    return build


def _dimensional_report_spec(target: DocumentTarget, lang: str) -> DocumentSpec:
    return DocumentSpec(
        target=target,
        header_fields=_report_defs(_REPORT_HEADER_FIELDS, lang),
        item_columns=[],
        summaries=[],
        list_records=_list_manufacturing_orders,
        build=_build_dimensional_report(lang),
        get_record=_record_getter(ManufacturingOrder),
        report_fields=_report_defs(_REPORT_ITEM_FIELDS, lang),
        lang=lang,
    )


# --- customer order: declaration of conformity -------------------------------------

TEXT_PLACEHOLDERS = [
    ("issue_notes", "Seznam výdejek", "Issue notes"),
]


def _build_conformity_declaration(lang: str) -> Callable[[str], DocumentData]:
    def build(code: str) -> DocumentData:
        order = (
            OutboundOrder.objects.select_related("customer")
            .prefetch_related(
                Prefetch(
                    "warehouse_orders",
                    queryset=OutboundWarehouseOrder.objects.filter(
                        state=OutboundWarehouseOrderState.COMPLETED
                    ).order_by("completed_date", "code"),
                    to_attr="completed_issue_notes",
                )
            )
            .filter(code=code)
            .first()
        )
        if order is None:
            raise NotFoundException(f"Customer order '{code}' not found")
        return DocumentData(
            code=order.code,
            currency=None,
            header={
                "outbound_order_code": order.code,
                "created": order.created,
                "completed_date": order.fulfilled_date,
                "description": order.description,
                "note": order.note,
            },
            customer=_party(order.customer.code),
            supplier=None,
            items=[],
            summaries={},
            lang=lang,
            text_values={
                # (code, closure date) of the completed issue notes, oldest first
                "issue_notes": [
                    (n.code, n.completed_date) for n in order.completed_issue_notes
                ],
            },
        )

    return build


def _conformity_declaration_spec(target: DocumentTarget, lang: str) -> DocumentSpec:
    return DocumentSpec(
        target=target,
        header_fields=_report_defs(_REPORT_HEADER_FIELDS, lang),
        item_columns=[],
        summaries=[],
        list_records=_list_outbound_orders,
        build=_build_conformity_declaration(lang),
        get_record=_record_getter(OutboundOrder),
        lang=lang,
        has_text_blocks=True,
    )


# --- warehouse orders (issue note / goods receipt) ---------------------------------


def _list_issue_notes(q: str | None) -> list[DocumentRecordSchema]:
    qs = warehouse_service.list_outbound_warehouse_orders(
        search_term=q, include_all=True
    )
    return [_record(o.code, _customer_name(o.order)) for o in qs[:MAX_RECORDS]]


def _list_goods_receipts(q: str | None) -> list[DocumentRecordSchema]:
    qs = warehouse_service.list_inbound_warehouse_orders(
        search_term=q, include_all=True
    )
    return [_record(o.code, _customer_name(o.order)) for o in qs[:MAX_RECORDS]]


def _stock_item(item: Any, position: int, **extra: Any) -> dict[str, Any]:
    return {
        "index": position,
        # the order item itself (the labels are printed for it, see `LabelTemplateService`)
        "item_id": item.id,
        "product_code": item.product.code,
        "product_name": item.product.name,
        "norm": item.product.norm.label if item.product.norm else None,
        "tax_rate": item.product.tax_rate,
        "amount": item.amount,
        "unit": item.unit_of_measure,
        **extra,
    }


_SUMMED = ("amount", "weight", "total_price", "total_price_with_tax")


def _aggregate(rows: list[dict[str, Any]], *keys: str) -> list[dict[str, Any]]:
    """Merge rows that are the same thing to pick / put away.

    Rows sharing the product and the requirement (`keys`, e.g. batch, origin) become
    one with summed amounts. Issue notes also key on the parent order item, so rows
    deliberately split on the parent order stay distinct (rows split off one parent
    item, e.g. by partial picking, still merge). The order follows the first (parent
    order) index of each group and the rows are numbered anew.
    """
    groups: dict[tuple, dict[str, Any]] = {}
    for row in sorted(rows, key=lambda r: r["index"]):
        key = tuple(row.get(k) for k in ("product_code", *keys))
        merged = groups.get(key)
        if merged is None:
            groups[key] = dict(row)
            continue
        for name in _SUMMED:
            if name in row:
                merged[name] = merged[name] + row[name]
    return [{**row, "index": i} for i, row in enumerate(groups.values(), 1)]


def _aggregate_if(
    aggregate: bool, rows: list[dict[str, Any]], *keys: str
) -> list[dict[str, Any]]:
    return _aggregate(rows, *keys) if aggregate else rows


def _warehouse_summaries(items: list[dict[str, Any]]) -> dict[str, Any]:
    return _priced_summaries(items)


def _parent_customer_codes(order_code: str) -> dict[str, str]:
    """Customer's own product codes (by our code) carried by the parent order."""
    order = outbound_orders_service.get_outbound_order(order_code)
    return {
        i.product.code: i.customer_product_code
        for i in order.items
        if i.customer_product_code
    }


def _external_code(model: Any, code: str) -> str | None:
    return (
        model.objects.filter(code=code).values_list("external_code", flat=True).first()
    )


def _issued_certification(item: Any) -> str | None:
    """Certification of the picked item's batch, else of the batch the order asks for."""
    batch = item.warehouse_item.batch if item.warehouse_item else None
    cert = (batch and batch.certification) or item.desired_batch_certification
    return cert.code if cert else None


def _build_issue_note(code: str, *, aggregate: bool = True) -> DocumentData:
    note = warehouse_service.get_outbound_warehouse_order(code)
    external_code = _external_code(OutboundOrder, note.order.code)
    customer_codes = _parent_customer_codes(note.order.code)
    parents = _parent_rows(note)
    items = [
        _stock_item(
            item,
            position,
            **_parent_pricing(item, parents),
            delivery_code=customer_codes.get(item.product.code) or item.product.code,
            # kg; non-physical rows and products without a weight weigh nothing
            weight=(
                0
                if item.product.non_physical
                else _dec(item.amount) * _dec(item.product.unit_weight)
            ),
            batch=item.desired_batch_code,
            origin_country=item.required_origin_country,
            item_barcode=_issued_item_barcode(item),
            package_type=item.desired_package_type_name,
            external_code=external_code,
            certification=_issued_certification(item),
            source_item_id=item.source_order_item_id,
        )
        for position, item in enumerate(
            sorted(note.order_items, key=lambda i: i.index), 1
        )
    ]
    rows = _aggregate_if(
        aggregate,
        items,
        "source_item_id",
        "batch",
        "origin_country",
        "package_type",
        "certification",
    )
    order = outbound_orders_service.get_outbound_order(note.order.code)
    data = DocumentData(
        code=note.code,
        currency=order.document_currency,
        header={
            "order_code": note.order_code,
            "state": note.state,
            "created": note.created,
            "external_code": order.external_code,
            "requested_delivery_date": order.requested_delivery_date,
            "currency": order.document_currency,
            "contact": _contact_name(
                order.contact.model_dump() if order.contact else None
            ),
            "description": order.description,
            "note": order.note,
            "fulfilled_date": order.fulfilled_date,
        },
        customer=_party(note.order.customer.code, _order_contact(note.order.code)),
        supplier=_party(note.order.supplier.code),
        items=rows,
        summaries=_warehouse_summaries(rows),
        hide_origin_country=_hides_origin(note.order.customer.code),
    )
    return _with_shipping(data, note.order.code, note.code)


def _parent_rows(note: Any) -> dict[int, Any]:
    """Parent order rows (the priced ones) by the pk of the order item they are picked for."""
    pks = {
        i.source_order_item_id
        for i in note.order_items
        if i.source_order_item_id is not None
    }
    indexes = dict(
        OutboundOrderItem.objects.filter(pk__in=pks).values_list("pk", "index")
    )
    order = outbound_orders_service.get_outbound_order(note.order.code)
    by_index = {row.index: row for row in order.items}
    return {pk: by_index[i] for pk, i in indexes.items() if i in by_index}


def _parent_pricing(item: Any, parents: dict[int, Any]) -> dict[str, Any]:
    """Price columns of a picked row: the parent row's document price x the picked amount."""
    parent = parents.get(item.source_order_item_id)
    if parent is None:
        return {}
    unit_price = parent.document_unit_price
    total = _dec(item.amount) * _dec(unit_price)
    return {
        "unit_price": unit_price,
        "unit_price_with_tax": _with_tax(unit_price, item.product.tax_rate),
        "total_price": total,
        "total_price_with_tax": _with_tax(total, item.product.tax_rate),
        "customer_product_code": parent.customer_product_code,
        "note": parent.note,
    }


def _own_item_barcodes(item_ids: list[int]) -> dict[int, str | None]:
    """Own primary barcode of warehouse items by id (one query for the barcodes)."""
    items = list(WarehouseItem.objects.filter(pk__in=item_ids))
    prefetch_barcodes(items)
    return {i.pk: _primary_code(i.get_primary_barcode()) for i in items}


def _build_goods_receipt(code: str, *, aggregate: bool = True) -> DocumentData:
    receipt = warehouse_service.get_inbound_warehouse_order(code)
    external_code = _external_code(InboundOrder, receipt.order.code)
    own_barcodes = _own_item_barcodes(
        [i.warehouse_item_id for i in receipt.order_items if i.warehouse_item_id]
    )
    items = [
        _stock_item(
            item,
            position,
            unit_price=item.unit_price_at_receipt,
            unit_price_with_tax=_with_tax(
                item.unit_price_at_receipt, item.product.tax_rate
            ),
            total_price=item.unit_price_at_receipt * item.amount,
            total_price_with_tax=_with_tax(
                item.unit_price_at_receipt * item.amount, item.product.tax_rate
            ),
            batch=item.batch_barcode,
            origin_country=item.origin_country,
            external_code=external_code,
            certification=item.certification.code if item.certification else None,
            item_barcode=_item_barcode(
                item.tracking_level,
                own=own_barcodes.get(item.warehouse_item_id),
                batch=item.batch_barcode,
                product=_primary_code(item.product.primary_barcode),
            ),
        )
        for position, item in enumerate(
            sorted(receipt.order_items, key=lambda i: i.index), 1
        )
    ]
    rows = _aggregate_if(
        aggregate, items, "batch", "origin_country", "unit_price", "certification"
    )
    return DocumentData(
        code=receipt.code,
        currency=receipt.currency,
        header={
            "order_code": receipt.order_code,
            "state": receipt.state,
            "created": receipt.created,
            "currency": receipt.currency,
        },
        customer=_party(receipt.order.customer.code),
        supplier=_party(receipt.order.supplier.code),
        items=rows,
        summaries=_warehouse_summaries(rows),
    )


# --- catalog -----------------------------------------------------------------------

_PRICED_ITEMS = [
    ITEM_INDEX,
    PRODUCT_CODE,
    PRODUCT_NAME,
    NORM,
    DELIVERY_CODE,
    F("customer_product_code", "Kód zákazníka"),
    AMOUNT,
    UNIT,
    BASE_AMOUNT,
    BASE_UNIT,
    UNIT_PRICE,
    UNIT_PRICE_WITH_TAX,
    TAX_RATE,
    TOTAL_PRICE,
    TOTAL_PRICE_WITH_TAX,
    WEIGHT,
    ORIGIN,
    ORIGIN_NAME,
    F("note", "Poznámka"),
]
_PRICED_SUMMARIES = [
    TOTAL_AMOUNT,
    TOTAL_AMOUNT_WITH_TAX,
    ITEMS_COUNT,
    TOTAL_QUANTITY,
    TOTAL_WEIGHT,
]
_ORDER_HEADER_FIELDS = [
    F("order_code", "Objednávka"),
    F("external_code", "Externí číslo"),
    ITEMS_COUNT,
    F("total_amount", "Mezisoučet", Kind.MONEY),
    F("total_amount_with_tax", "Mezisoučet s DPH", Kind.MONEY),
]
_OUTBOUND_HEADER = [
    F("external_code", "Externí kód"),
    F("state", "Stav"),
    F("created", "Vytvořeno", Kind.DATETIME),
    F("requested_delivery_date", "Požadované dodání", Kind.DATETIME),
    F("currency", "Měna"),
    F("contact", "Kontaktní osoba"),
    F("description", "Popis"),
    F("note", "Poznámka"),
]
# shared by the documents that leave the warehouse (delivery note, výdejka)
_SHIPPED_HEADER = [
    *_OUTBOUND_HEADER,
    F("fulfilled_date", "Vyřízeno", Kind.DATETIME),
    SHIPPED_DATE,
    *SHIPPING_FIELDS,
]

SPECS: dict[DocumentTarget, DocumentSpec] = {
    DocumentTarget.OUTBOUND_INVOICE: DocumentSpec(
        target=DocumentTarget.OUTBOUND_INVOICE,
        header_fields=[
            F("issued_date", "Vystaveno", Kind.DATE),
            F("due_date", "Splatnost", Kind.DATE),
            F("taxable_supply_date", "DUZP", Kind.DATE),
            F("paid_date", "Uhrazeno", Kind.DATE),
            F("payment_method", "Způsob platby"),
            F("bank_account_number", "Číslo účtu"),
            F("iban", "IBAN"),
            F("bank_name", "Banka"),
            F("swift", "SWIFT/BIC"),
            F("variable_symbol", "Variabilní symbol"),
            F("payment_qr", "QR platba", Kind.QR),
            F("external_code", "Externí číslo"),
            F("currency", "Měna"),
            F("note", "Poznámka"),
            F("codes", "Kódy"),
        ],
        item_columns=[
            *_PRICED_ITEMS[:4],
            F("order_code", "Objednávka"),
            *_PRICED_ITEMS[4:],
        ],
        summaries=_PRICED_SUMMARIES,
        order_header_fields=_ORDER_HEADER_FIELDS,
        has_tax_summary=True,
        list_records=_list_invoices,
        build=_build_invoice,
        get_record=_record_getter(Invoice),
    ),
    DocumentTarget.CREDIT_NOTE_ISSUED: DocumentSpec(
        target=DocumentTarget.CREDIT_NOTE_ISSUED,
        header_fields=_CREDIT_NOTE_HEADER,
        item_columns=_PRICED_ITEMS,
        summaries=_PRICED_SUMMARIES,
        list_records=_list_credit_notes(CreditNoteDirection.ISSUED),
        has_tax_summary=True,
        build=_build_credit_note(CreditNoteDirection.ISSUED),
        get_record=_record_getter(CreditNoteToCustomer),
    ),
    DocumentTarget.CREDIT_NOTE_RECEIVED: DocumentSpec(
        target=DocumentTarget.CREDIT_NOTE_RECEIVED,
        header_fields=_CREDIT_NOTE_HEADER,
        item_columns=_PRICED_ITEMS,
        summaries=_PRICED_SUMMARIES,
        list_records=_list_credit_notes(CreditNoteDirection.RECEIVED),
        has_tax_summary=True,
        build=_build_credit_note(CreditNoteDirection.RECEIVED),
        get_record=_record_getter(CreditNoteToSupplier),
    ),
    DocumentTarget.DELIVERY_NOTE: DocumentSpec(
        target=DocumentTarget.DELIVERY_NOTE,
        header_fields=_SHIPPED_HEADER,
        item_columns=_PRICED_ITEMS,
        summaries=_PRICED_SUMMARIES,
        list_records=_list_delivery_notes,
        build=_build_delivery_note,
        get_record=_get_delivery_note_record,
        has_contact=True,
        has_shipping=True,
    ),
    DocumentTarget.OUTBOUND_ORDER: DocumentSpec(
        target=DocumentTarget.OUTBOUND_ORDER,
        header_fields=[
            *_OUTBOUND_HEADER,
            F("fulfilled_date", "Vyřízeno", Kind.DATETIME),
        ],
        item_columns=_PRICED_ITEMS,
        summaries=_PRICED_SUMMARIES,
        list_records=_list_outbound_orders,
        build=_build_outbound_order,
        get_record=_record_getter(OutboundOrder),
        has_contact=True,
    ),
    DocumentTarget.OFFER: DocumentSpec(
        target=DocumentTarget.OFFER,
        header_fields=_OUTBOUND_HEADER,
        item_columns=_PRICED_ITEMS,
        summaries=_PRICED_SUMMARIES,
        list_records=_list_offers,
        build=_build_offer,
        get_record=_record_getter(OutboundCalculation),
        has_contact=True,
    ),
    DocumentTarget.ISSUE_NOTE: DocumentSpec(
        target=DocumentTarget.ISSUE_NOTE,
        header_fields=[F("order_code", "Objednávka"), *_SHIPPED_HEADER],
        item_columns=[
            ITEM_INDEX,
            PRODUCT_CODE,
            PRODUCT_NAME,
            NORM,
            DELIVERY_CODE,
            AMOUNT,
            UNIT,
            BASE_AMOUNT,
            BASE_UNIT,
            BATCH,
            ORIGIN,
            CERTIFICATION,
            PACKAGE_TYPE,
            ORIGIN_NAME,
            UNIT_PRICE,
            UNIT_PRICE_WITH_TAX,
            TAX_RATE,
            TOTAL_PRICE,
            TOTAL_PRICE_WITH_TAX,
            WEIGHT,
            F("customer_product_code", "Kód zákazníka"),
            F("note", "Poznámka"),
        ],
        summaries=_PRICED_SUMMARIES,
        list_records=_list_issue_notes,
        build=_build_issue_note,
        get_record=_record_getter(OutboundWarehouseOrder),
        has_contact=True,
        has_shipping=True,
        label_columns=[ITEM_BARCODE, ORDER_EXTERNAL_CODE, CERTIFICATION],
        build_items=partial(_build_issue_note, aggregate=False),
    ),
    DocumentTarget.DIMENSIONAL_REPORT_CS: _dimensional_report_spec(
        DocumentTarget.DIMENSIONAL_REPORT_CS, "cs"
    ),
    DocumentTarget.DIMENSIONAL_REPORT_EN: _dimensional_report_spec(
        DocumentTarget.DIMENSIONAL_REPORT_EN, "en"
    ),
    DocumentTarget.CONFORMITY_DECLARATION_CS: _conformity_declaration_spec(
        DocumentTarget.CONFORMITY_DECLARATION_CS, "cs"
    ),
    DocumentTarget.CONFORMITY_DECLARATION_EN: _conformity_declaration_spec(
        DocumentTarget.CONFORMITY_DECLARATION_EN, "en"
    ),
    DocumentTarget.GOODS_RECEIPT: DocumentSpec(
        target=DocumentTarget.GOODS_RECEIPT,
        header_fields=[
            F("order_code", "Objednávka"),
            F("state", "Stav"),
            F("created", "Vytvořeno", Kind.DATETIME),
            F("currency", "Měna"),
        ],
        item_columns=[
            ITEM_INDEX,
            PRODUCT_CODE,
            PRODUCT_NAME,
            NORM,
            AMOUNT,
            UNIT,
            BASE_AMOUNT,
            BASE_UNIT,
            UNIT_PRICE,
            UNIT_PRICE_WITH_TAX,
            TAX_RATE,
            TOTAL_PRICE,
            TOTAL_PRICE_WITH_TAX,
            BATCH,
            ORIGIN,
            CERTIFICATION,
            ORIGIN_NAME,
        ],
        summaries=[TOTAL_AMOUNT, TOTAL_AMOUNT_WITH_TAX, ITEMS_COUNT, TOTAL_QUANTITY],
        list_records=_list_goods_receipts,
        build=_build_goods_receipt,
        get_record=_record_getter(InboundWarehouseOrder),
        label_columns=[ITEM_BARCODE, ORDER_EXTERNAL_CODE, CERTIFICATION],
        build_items=partial(_build_goods_receipt, aggregate=False),
    ),
}
