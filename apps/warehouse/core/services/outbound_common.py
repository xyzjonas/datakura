"""
Logic shared by sales orders (`OutboundOrder`) and their pre-stage, calculations
(`OutboundCalculation`): both have the very same items and pricing rules.

Everything here is duck-typed on "a document with `customer` and `items`".
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, TypeVar

from pydantic import BaseModel

from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.core.amounts import quantize_amount
from apps.warehouse.core.packaging import get_package_amount_in_product_uom
from apps.warehouse.core.query_optimization import outbound_orders_for_schema
from apps.warehouse.core.schemas.orders import (
    OutboundOrderItemCreateSchema,
    OutboundOrderSchema,
    OutboundDocumentSchema,
    OutboundOrderItemPricingDetailsSchema,
)
from apps.warehouse.core.services.exchange_rates import exchange_rates_service
from apps.warehouse.core.services.products import stock_product_service
from apps.warehouse.core.services.settings import MinimumItemValue, settings_service
from apps.warehouse.core.transformation import outbound_order_orm_to_schema
from apps.warehouse.models.barcode import Barcode
from apps.warehouse.models.customer import ContactPerson, Customer
from apps.warehouse.models.orders import OutboundCalculation, OutboundOrder
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.product import StockProduct, StockProductPrice
from apps.warehouse.models.warehouse import Batch, OutboundWarehouseOrderState

OutboundDocument = OutboundOrder | OutboundCalculation
DocumentSchemaT = TypeVar("DocumentSchemaT", bound=OutboundDocumentSchema)


def _get_end_of_month(date: datetime) -> datetime:
    last_day = monthrange(date.year, date.month)[1]
    return date.replace(day=last_day)


def _get_month_range(date: datetime) -> tuple[datetime, datetime]:
    last_day = _get_end_of_month(date)
    return date.replace(day=1, hour=0, minute=0, second=0, microsecond=0), last_day


def has_completed_warehouse_order(order: OutboundOrder) -> bool:
    """
    True when the OP has nothing left to pick: every non-cancelled V is completed.
    Cancelled V never block; an OP without any V is ready only if it has no
    physical (non-returned) items.
    """
    warehouse_orders = [
        warehouse_order
        for warehouse_order in order.warehouse_orders.all()
        if warehouse_order.state != OutboundWarehouseOrderState.CANCELLED
    ]
    if not warehouse_orders:
        # nothing to pick at all (non-physical items only) - nothing to wait for
        return (
            order.items.exists()
            and not order.items.filter(
                stock_product__type__non_physical=False, is_returned=False
            ).exists()
        )
    return all(
        warehouse_order.state == OutboundWarehouseOrderState.COMPLETED
        for warehouse_order in warehouse_orders
    )


def diff_schemas(previous: BaseModel, current: BaseModel) -> dict[str, dict[str, str]]:
    """Field-by-field `{old, new}` diff of two read schemas, for the audit trail."""
    new_values = current.model_dump()
    return {
        key: {"old": str(value), "new": str(new_values[key])}
        for key, value in previous.model_dump().items()
        if key not in ("created", "changed") and value != new_values[key]
    }


def get_customer_contact_or_none(
    customer: Customer, contact_id: int | None
) -> ContactPerson | None:
    if contact_id is None:
        return None
    contact = ContactPerson.objects.filter(
        id=contact_id, customer=customer, is_deleted=False
    ).first()
    if contact is None:
        raise WarehouseItemBadRequestError(
            f"Contact '{contact_id}' does not belong to customer '{customer.code}'."
        )
    return contact


def get_desired_package_or_none(name: str | None) -> PackageType | None:
    if not name:
        return None
    return PackageType.objects.get(name=name)


def get_desired_batch_or_none(batch_code: str | None) -> Batch | None:
    if not batch_code:
        return None

    barcode = (
        Barcode.objects.select_related("content_type").filter(code=batch_code).first()
    )
    if not barcode or barcode.content_type.model_class() is not Batch:
        raise WarehouseItemBadRequestError(f"Batch '{batch_code}' does not exist.")
    return barcode.content_object  # type: ignore[return-value]


def validate_desired_packaging(
    *,
    stock_product: StockProduct,
    amount: Decimal,
    desired_package_type: PackageType | None,
) -> None:
    if desired_package_type is None:
        return

    package_amount = get_package_amount_in_product_uom(
        desired_package_type, stock_product
    )
    if not package_amount:
        raise WarehouseItemBadRequestError(
            f"Package '{desired_package_type.name}' cannot be converted to product '{stock_product.code}'."
        )

    if package_amount <= 0:
        raise WarehouseItemBadRequestError(
            f"Package '{desired_package_type.name}' has invalid amount."
        )

    if quantize_amount(amount) % package_amount != 0:
        raise WarehouseItemBadRequestError(
            f"Requested amount '{amount}' does not fit package '{desired_package_type.name}'."
        )


def compute_unit_price(amount: Decimal, total_price: Decimal) -> Decimal:
    if amount <= 0:
        return Decimal("0")
    return (total_price / amount).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ItemPrices:
    """
    Prices of an item. `total_price`/`unit_price` are in the base currency (what the
    system calculates with), `document_*` are the exact amounts in the document
    currency - None for documents in the base currency.
    """

    total_price: Decimal
    unit_price: Decimal
    document_total_price: Decimal | None
    document_unit_price: Decimal | None


def is_foreign(document: OutboundDocument) -> bool:
    return document.document_currency != document.currency


def resolve_item_prices(
    document: OutboundDocument,
    item: OutboundOrderItemCreateSchema,
    amount: Decimal,
) -> ItemPrices:
    """
    The price entered in the document currency wins and is stored as it is (it never
    changes with the rate), the base price is derived from it with the frozen rate of
    the document. The customer's minimum item value (base currency) is applied last.
    """
    foreign = is_foreign(document)
    rate = Decimal(str(document.exchange_rate))
    if item.document_total_price is not None and not foreign:
        raise WarehouseItemBadRequestError(
            "Document total price can only be set for a document in a foreign currency."
        )

    document_total: Decimal | None = None
    if foreign and item.document_total_price is not None:
        document_total = Decimal(str(item.document_total_price))
        base_total = exchange_rates_service.to_base(document_total, rate)
    elif item.total_price is not None:
        base_total = Decimal(str(item.total_price))
    else:
        raise WarehouseItemBadRequestError("Item total price is required.")

    total_price = settings_service.apply_minimum_item_value(
        document.customer, base_total
    )
    if not foreign:
        return ItemPrices(
            total_price, compute_unit_price(amount, total_price), None, None
        )
    if document_total is None or total_price != base_total:
        document_total = exchange_rates_service.from_base(total_price, rate)
    return ItemPrices(
        total_price,
        compute_unit_price(amount, total_price),
        document_total,
        compute_unit_price(amount, document_total),
    )


def apply_item_prices(item_model, prices: ItemPrices) -> None:
    """Set all the price fields of an order / calculation item (does not save)."""
    item_model.total_price = prices.total_price
    item_model.unit_price = prices.unit_price
    item_model.document_total_price = prices.document_total_price
    item_model.document_unit_price = prices.document_unit_price


def resolve_document_currencies(
    existing: OutboundDocument | None,
    customer: Customer,
    requested: str | None,
) -> tuple[str, str, Decimal]:
    """
    `(currency, document_currency, exchange_rate)` for the header of a document.

    New documents are in the base currency, invoiced in the requested currency / the
    customer's currency / the base one. Existing documents keep their currency and
    their frozen rate, unless a different currency is requested (a new rate is frozen).
    """
    base = settings_service.get_base_currency()
    if existing is None:
        document_currency = settings_service.resolve_document_currency(
            customer, requested
        )
        return (
            base,
            document_currency,
            exchange_rates_service.get_rate(document_currency, base),
        )

    document_currency = settings_service.resolve_document_currency(
        None, requested or existing.document_currency
    )
    if document_currency == existing.document_currency:
        return existing.currency, document_currency, existing.exchange_rate
    if existing.currency != base:
        raise WarehouseItemBadRequestError(
            "The base currency changed since the document was created, "
            "its currency can't be changed."
        )
    return (
        base,
        document_currency,
        exchange_rates_service.get_rate(document_currency, base),
    )


def reprice_items_for_document_currency(document: OutboundDocument) -> None:
    """
    The document currency was changed: derive the document prices of all its items
    from their base prices with the (new) rate. Base prices stay untouched.
    """
    rate = Decimal(str(document.exchange_rate))
    foreign = is_foreign(document)
    for item in document.items.all():
        if foreign:
            item.document_total_price = exchange_rates_service.from_base(
                item.total_price, rate
            )
            item.document_unit_price = compute_unit_price(
                item.amount, item.document_total_price
            )
        else:
            item.document_total_price = None
            item.document_unit_price = None
        item.save(update_fields=["document_total_price", "document_unit_price"])


def build_item_pricing_details(
    *,
    order: OutboundDocument,
    stock_product: StockProduct,
    selected_unit_price: Decimal,
    total_price: Decimal,
    customer_overrides: dict[int, StockProductPrice] | None = None,
    minimum: MinimumItemValue | None | Literal["resolve"] = "resolve",
) -> OutboundOrderItemPricingDetailsSchema:
    """
    `customer_overrides` / `minimum` are per-order constants: pass them in when
    building details for many items, otherwise they are looked up for each call.
    """
    suggested = stock_product_service.build_selling_price_lookup(
        stock_product, order.customer, customer_overrides
    )

    reason = suggested.reason
    if minimum == "resolve":
        minimum = settings_service.resolve_minimum_item_value(order.customer)
    if minimum is not None and total_price == minimum.value:
        reason = f"{reason}; {minimum.explanation}"

    avg_purchase_price = Decimal(str(stock_product.purchase_price or 0))
    margin_amount = selected_unit_price - avg_purchase_price
    margin_percent = Decimal("0")
    if avg_purchase_price > 0:
        margin_percent = (margin_amount / avg_purchase_price * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    return OutboundOrderItemPricingDetailsSchema(
        base_price=suggested.base_price,
        avg_purchase_price=float(avg_purchase_price),
        suggested_unit_price=suggested.final_price,
        selected_unit_price=float(selected_unit_price),
        discount_percent=suggested.discount_percent,
        reason=reason,
        source=suggested.source,
        margin_amount=float(
            margin_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ),
        margin_percent=float(margin_percent),
    )


def with_pricing_details(
    schema: DocumentSchemaT, order_model: OutboundDocument
) -> DocumentSchemaT:
    # `.all()` serves from the prefetch cache when the order was loaded with items
    products = {
        item.stock_product.code: item.stock_product for item in order_model.items.all()
    }
    customer = order_model.customer
    # per-order constants, resolved once instead of once per item
    customer_overrides = (
        stock_product_service.get_customer_overrides(customer, products.values())
        if customer
        else None
    )
    minimum = settings_service.resolve_minimum_item_value(customer)
    for schema_item in schema.items:
        product = products.get(schema_item.product.code)
        if product is None:
            continue
        schema_item.pricing_details = build_item_pricing_details(
            order=order_model,
            stock_product=product,
            selected_unit_price=Decimal(str(schema_item.unit_price)),
            total_price=Decimal(str(schema_item.total_price)),
            customer_overrides=customer_overrides,
            minimum=minimum,
        )
    return schema


def outbound_order_schema(order: OutboundOrder) -> OutboundOrderSchema:
    """
    Read schema of the sales order (without pricing details). Re-loads the order with
    everything the serialization needs, so the cost doesn't grow with its items.
    """
    return outbound_order_orm_to_schema(outbound_orders_for_schema().get(pk=order.pk))


def outbound_order_schema_with_pricing(order: OutboundOrder) -> OutboundOrderSchema:
    """Like `outbound_order_schema`, including per-item pricing details."""
    loaded = outbound_orders_for_schema().get(pk=order.pk)
    return with_pricing_details(outbound_order_orm_to_schema(loaded), loaded)
