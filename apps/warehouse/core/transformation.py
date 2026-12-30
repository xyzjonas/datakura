from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import cast

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ObjectDoesNotExist

from apps.warehouse.core.item_barcode import issued_item_barcode
from apps.warehouse.core.invoice_money import (
    credit_note_total,
    credit_note_total_with_tax,
    invoice_total,
    row_total,
)
from apps.warehouse.core.services.manufacturing_profit import (
    item_issue_price,
    item_profit,
    item_receipt_price,
    order_total_price,
    price_editable,
    unpriced_item_ids,
    picked_cost_by_item,
)
from apps.warehouse.core.services.expedition_dates import expedition_date_service
from apps.warehouse.core.services.external_code_duplicates import (
    external_code_duplicates_service,
)
from apps.warehouse.core.schemas.barcode import BarcodeSchema
from apps.warehouse.core.schemas.base import MediaFileSchema
from apps.warehouse.core.schemas.certification import CertificationSchema
from apps.warehouse.core.schemas.certification_ref import CertificationRefSchema
from apps.warehouse.core.schemas.base_orders import (
    InboundWarehouseOrderBaseSchema,
    OutboundWarehouseOrderBaseSchema,
    BaseOrder,
    CreditNoteItemSchema,
    CreditNoteBaseSchema,
    CreditNoteDirection,
    OrderType,
)
from apps.warehouse.core.schemas.credit_notes import CreditNoteSchema
from apps.warehouse.core.schemas.customer import (
    ContactPersonSchema,
    CustomerDefaultPaymentMethodSchema,
    CustomerGroupSchema,
    CustomerSchema,
    CustomerBaseSchema,
)
from apps.warehouse.core.schemas.group import ProductGroupSchema
from apps.warehouse.core.schemas.invoice import (
    InvoiceDetailSchema,
    InvoiceInboundOrderItemSchema,
    InvoiceInboundOrderSchema,
    InvoiceItemSchema,
    InvoiceOrderProductSchema,
    InvoiceOutboundOrderItemSchema,
    InvoiceOutboundOrderSchema,
    BankAccountSchema,
    InvoicePaymentMethodSchema,
    InvoiceSchema,
)
from apps.warehouse.core.schemas.shipping import (
    OutboundOrderShippingSchema,
    ShippingTypeSchema,
)
from apps.warehouse.core.schemas.manufacturing import (
    InspectionStatus,
    ManufacturingOrderOutboundOrderRefSchema,
    ManufacturingOrderItemSchema,
    ManufacturingOrderSchema,
)
from apps.warehouse.core.schemas.orders import (
    InboundOrderSchema,
    InboundOrderItemSchema,
    OutboundCalculationSchema,
    OutboundOrderSchema,
    OutboundOrderItemSchema,
    OutboundOrderItemPricingDetailsSchema,
)
from apps.warehouse.core.schemas.packaging import PackageTypeSchema
from apps.warehouse.core.schemas.printer import PrinterSchema, PrintOptionsSchema
from apps.warehouse.core.schemas.email import (
    EmailAccountOptionSchema,
    EmailAccountSchema,
)
from apps.warehouse.core.schemas.settings import (
    ExchangeRateSchema,
    GlobalSettingsSchema,
)
from apps.warehouse.core.schemas.norm import (
    NormRefSchema,
    NormSchema,
    NormTypeLiteral,
)
from apps.warehouse.core.schemas.product import (
    ProductSchema,
    DynamicProductPriceSchema,
    CustomerProductCodeSchema,
    DynamicProductPriceCustomerSchema,
    DiscountGroupSchema,
)
from apps.warehouse.core.schemas.type import ProductTypeSchema
from apps.warehouse.core.schemas.warehouse import (
    WarehouseItemSchema,
    PackageSchema,
    InboundWarehouseOrderSchema,
    InboundWarehouseOrderItemSchema,
    OutboundWarehouseOrderSchema,
    OutboundWarehouseOrderItemSchema,
    WarehouseMovementSchema,
    WarehouseLocationSchema,
    WarehouseLocationStockSchema,
    WarehouseLocationDetailSchema,
    WarehouseLocationWithCountSchema,
    BatchSchema,
)
from apps.warehouse.models.barcode import Barcode
from apps.warehouse.models.customer import Customer, CustomerGroup
from apps.warehouse.models.settings import (
    SUPPORTED_CURRENCIES,
    CodeSequence,
    CurrencyRate,
    EmailSecurity,
    EmailAccount,
    GlobalSettings,
)
from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
    ManufacturingOrderState,
)
from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderItem,
    InboundOrderState,
    OutboundOrder,
    OutboundCalculation,
    OutboundCalculationItem,
    OutboundCalculationState,
    OutboundOrderItem,
    OutboundOrderState,
    CreditNoteToSupplier,
    CreditNoteToCustomer,
    CreditNoteState,
    Invoice,
    InvoiceItem,
    BankAccount,
    InvoicePaymentMethod,
)
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.printer import Printer
from apps.warehouse.models.shipping import OutboundOrderShipping, ShippingType
from apps.warehouse.models.product import (
    Norm,
    CustomerProductCode,
    StockProduct,
    StockProductPrice,
    PriceGroup,
    ProductGroup,
    ProductType,
)
from apps.warehouse.models.warehouse import (
    Certification,
    WarehouseItem,
    WarehouseMovement,
    InboundWarehouseOrder,
    InboundWarehouseOrderItem,
    OutboundWarehouseOrder,
    WarehouseLocation,
    InboundWarehouseOrderState,
    OutboundWarehouseOrderState,
    Batch,
)


def product_group_orm_to_schema(group: ProductGroup) -> ProductGroupSchema:
    return ProductGroupSchema(
        name=group.name,
        created=group.created,
        changed=group.changed,
    )


def product_type_orm_to_schema(product_type: ProductType) -> ProductTypeSchema:
    return ProductTypeSchema(
        name=product_type.name,
        non_physical=product_type.non_physical,
        tax_rate=float(product_type.tax_rate),
        analytical_account=product_type.analytical_account,
        created=product_type.created,
        changed=product_type.changed,
    )


def barcode_orm_to_schema(barcode: Barcode | None = None) -> BarcodeSchema | None:
    if not barcode:
        return None
    return BarcodeSchema(
        id=barcode.pk,
        code=barcode.code,
        barcode_type=barcode.barcode_type,
        is_primary=barcode.is_primary,
        created=barcode.created,
        changed=barcode.changed,
    )


def bank_account_orm_to_schema(account: BankAccount) -> BankAccountSchema:
    return BankAccountSchema(
        id=account.pk,
        name=account.name,
        account_number=account.account_number,
        iban=account.iban,
        bank_code=account.bank_code,
        bank_name=account.bank_name,
        swift=account.swift,
        currency=account.currency,
        note=account.note,
        created=account.created,
        changed=account.changed,
    )


def invoice_payment_method_orm_to_schema(
    payment_method: InvoicePaymentMethod,
) -> InvoicePaymentMethodSchema:
    return InvoicePaymentMethodSchema(
        id=payment_method.pk,
        name=payment_method.name,
        bank_account=bank_account_orm_to_schema(payment_method.bank_account)
        if payment_method.bank_account
        else None,
        created=payment_method.created,
        changed=payment_method.changed,
    )


def shipping_type_orm_to_schema(shipping_type: ShippingType) -> ShippingTypeSchema:
    return ShippingTypeSchema(
        id=shipping_type.pk,
        name=shipping_type.name,
        is_personal_pickup=shipping_type.is_personal_pickup,
        delivery_days=shipping_type.delivery_days,
        created=shipping_type.created,
        changed=shipping_type.changed,
    )


def _opt_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def outbound_order_shipping_orm_to_schema(
    shipping: OutboundOrderShipping,
) -> OutboundOrderShippingSchema:
    return OutboundOrderShippingSchema(
        id=shipping.pk,
        # the "unknown" sentinel is exposed as no type
        shipping_type=None
        if shipping.shipping_type.is_unknown
        else shipping_type_orm_to_schema(shipping.shipping_type),
        package_number=shipping.package_number,
        width=_opt_float(shipping.width),
        height=_opt_float(shipping.height),
        depth=_opt_float(shipping.depth),
        name=shipping.name,
        state=shipping.state,
        city=shipping.city,
        street=shipping.street,
        postal_code=shipping.postal_code,
        email=shipping.email,
        phone=shipping.phone,
        has_separate_contact=shipping.has_separate_contact,
        contact_name=shipping.contact_name,
        contact_state=shipping.contact_state,
        contact_city=shipping.contact_city,
        contact_street=shipping.contact_street,
        contact_postal_code=shipping.contact_postal_code,
        contact_email=shipping.contact_email,
        contact_phone=shipping.contact_phone,
        price=_opt_float(shipping.price),
        price_with_vat=_opt_float(shipping.price_with_vat),
        created=shipping.created,
        changed=shipping.changed,
    )


def printer_orm_to_schema(printer: Printer) -> PrinterSchema:
    return PrinterSchema(
        code=printer.code,
        description=printer.description,
        ip=printer.ip,
        port=printer.port,
        dpi=printer.dpi,
        printer_type=printer.printer_type,  # type: ignore[arg-type]
        protocol=printer.protocol,  # type: ignore[arg-type]
        queue=printer.queue,
        defaults=PrintOptionsSchema(**(printer.defaults or {})),
        status=printer.status,  # type: ignore[arg-type]
        status_checked_at=printer.status_checked_at,
        status_error=printer.status_error,
        created=printer.created,
        changed=printer.changed,
    )


def invoice_document_to_schema(invoice: Invoice) -> MediaFileSchema | None:
    if not invoice.document or not invoice.document.name:
        return None
    return MediaFileSchema(
        name=Path(invoice.document.name).name,
        url=invoice.document.url,
    )


def invoice_orm_to_schema(invoice: Invoice) -> InvoiceSchema:
    return InvoiceSchema(
        code=invoice.code,
        status=invoice.status,  # type: ignore[arg-type]
        customer=customer_orm_to_schema(invoice.customer) if invoice.customer else None,
        supplier=customer_orm_to_schema(invoice.supplier) if invoice.supplier else None,
        issued_date=invoice.issued_date,
        due_date=invoice.due_date,
        payment_method=invoice_payment_method_orm_to_schema(invoice.payment_method)
        if invoice.payment_method
        else None,
        bank_account=bank_account_orm_to_schema(invoice.bank_account)
        if invoice.bank_account
        else None,
        effective_bank_account=bank_account_orm_to_schema(account)
        if (account := invoice.effective_bank_account)
        else None,
        external_code=invoice.external_code,
        taxable_supply_date=invoice.taxable_supply_date,
        paid_date=invoice.paid_date,
        currency=invoice.currency,
        note=invoice.note,
        codes=invoice.codes,
        document=invoice_document_to_schema(invoice) if invoice.document else None,
        is_manually_edited=invoice.is_manually_edited,
        email_status=invoice.email_status,  # type: ignore[arg-type]
        created=invoice.created,
        changed=invoice.changed,
    )


def invoice_item_orm_to_schema(item: InvoiceItem) -> InvoiceItemSchema:
    return InvoiceItemSchema(
        id=item.pk,
        index=item.index,
        order_code=item.order_code,
        product_code=item.product_code,
        product_name=item.product_name,
        unit=item.unit,
        amount=float(item.amount),
        unit_price=float(item.unit_price),
        total_price=float(item.total_price),
        is_returned=item.is_returned,
        created=item.created,
        changed=item.changed,
    )


def invoice_outbound_order_item_orm_to_schema(
    item: OutboundOrderItem,
) -> InvoiceOutboundOrderItemSchema:
    return InvoiceOutboundOrderItemSchema(
        product=InvoiceOrderProductSchema(
            code=item.stock_product.code,
            name=item.stock_product.name,
            unit=item.stock_product.unit_of_measure.name
            if item.stock_product.unit_of_measure
            else None,
        ),
        amount=float(item.amount),
        # invoiced in the document currency of the order
        unit_price=float(
            item.unit_price
            if item.document_unit_price is None
            else item.document_unit_price
        ),
        total_price=float(
            item.total_price
            if item.document_total_price is None
            else item.document_total_price
        ),
        index=item.index,
        is_returned=item.is_returned,
        changed=item.changed,
        created=item.created,
    )


def invoice_outbound_order_orm_to_schema(
    order: OutboundOrder,
) -> InvoiceOutboundOrderSchema:
    return InvoiceOutboundOrderSchema(
        code=order.code,
        external_code=order.external_code,
        state=OutboundOrderState.get_label(order.state),
        currency=order.document_currency,
        items=[
            invoice_outbound_order_item_orm_to_schema(item)
            for item in order.items.order_by("index", "created").all()
        ],
        created=order.created,
        changed=order.changed,
    )


def invoice_inbound_order_item_orm_to_schema(
    item: InboundOrderItem,
) -> InvoiceInboundOrderItemSchema:
    return InvoiceInboundOrderItemSchema(
        product=InvoiceOrderProductSchema(
            code=item.stock_product.code,
            name=item.stock_product.name,
            unit=item.stock_product.unit_of_measure.name
            if item.stock_product.unit_of_measure
            else None,
        ),
        amount=float(item.amount),
        unit_price=float(item.unit_price),
        total_price=float(item.total_price),
        index=item.index,
        changed=item.changed,
        created=item.created,
    )


def invoice_inbound_order_orm_to_schema(
    order: InboundOrder,
) -> InvoiceInboundOrderSchema:
    return InvoiceInboundOrderSchema(
        code=order.code,
        external_code=order.external_code,
        state=InboundOrderState.get_label(order.state),
        currency=order.currency,
        items=[
            invoice_inbound_order_item_orm_to_schema(item)
            for item in order.items.order_by("index", "created").all()
        ],
        created=order.created,
        changed=order.changed,
    )


def invoice_orm_to_detail_schema(invoice: Invoice) -> InvoiceDetailSchema:
    items = list(invoice.items.all())
    return InvoiceDetailSchema(
        **invoice_orm_to_schema(invoice).model_dump(),
        items=[invoice_item_orm_to_schema(item) for item in items],
        total_price=float(invoice_total(items)),
        outbound_orders=[
            invoice_outbound_order_orm_to_schema(order)
            for order in invoice.outbound_orders.order_by("created", "code").all()
        ],
        inbound_orders=[
            invoice_inbound_order_orm_to_schema(order)
            for order in invoice.inbound_orders.order_by("created", "code").all()
        ],
    )


def batch_certification_ref(batch: Batch | None) -> CertificationRefSchema | None:
    if batch is None or batch.certification is None:
        return None
    return CertificationRefSchema(
        id=batch.certification.pk, code=batch.certification.code
    )


def batch_orm_to_schema(batch: Batch) -> BatchSchema:
    barcode = batch.get_primary_barcode()
    return BatchSchema(
        id=batch.pk,
        primary_barcode=barcode_orm_to_schema(barcode) if barcode else None,
        created=batch.created,
        changed=batch.changed,
        description=batch.description,
        certification=batch_certification_ref(batch),
    )


def location_orm_to_schema(location: WarehouseLocation) -> WarehouseLocationSchema:
    return WarehouseLocationSchema(
        warehouse_name=location.warehouse.name,
        code=location.code,
        code_alias=location.code_alias,
        changed=location.changed,
        created=location.created,
        is_putaway=location.is_putaway,
    )


def location_orm_to_stock_schema(
    location: WarehouseLocation,
) -> WarehouseLocationStockSchema:
    """Location with the optional `stock_amount` / `stock_unit` annotations."""
    amount = getattr(location, "stock_amount", None)
    return WarehouseLocationStockSchema(
        **location_orm_to_schema(location).model_dump(),
        stock_amount=float(amount) if amount is not None else None,
        unit_of_measure=getattr(location, "stock_unit", None),
    )


def location_orm_to_schema_with_count(
    location: WarehouseLocation,
) -> WarehouseLocationWithCountSchema:
    return WarehouseLocationWithCountSchema(
        **location_orm_to_schema(location).model_dump(),
        count=location.items.values("stock_product").distinct().count(),
    )


def location_orm_to_detail_schema(
    location: WarehouseLocation, include_draft_items: bool = False
) -> WarehouseLocationDetailSchema:
    items_qs = location.items
    if not include_draft_items:
        items_qs = items_qs.exclude(order_in__state=InboundWarehouseOrderState.DRAFT)
    return WarehouseLocationDetailSchema(
        **location_orm_to_schema(location).model_dump(),
        items=[warehouse_item_orm_to_schema(item) for item in items_qs.all()],
    )


def customer_orm_to_base_schema(customer: Customer) -> CustomerBaseSchema:
    return CustomerBaseSchema(
        name=customer.name,
        code=customer.code,
        changed=customer.changed,
        created=customer.created,
        customer_type=customer.customer_type,
        state=customer.state,
        requires_origin_country=customer.requires_origin_country,
        group=customer_group_orm_to_schema(customer.customer_group)
        if customer.customer_group
        else None,
        discount_group=(
            discount_group_orm_to_schema(customer.discount_group)
            if customer.discount_group
            else None
        ),
        default_payment_method=CustomerDefaultPaymentMethodSchema(
            created=customer.default_payment_method.created,
            changed=customer.default_payment_method.changed,
            id=customer.default_payment_method.pk,
            name=customer.default_payment_method.name,
            bank_account_id=customer.default_payment_method.bank_account_id,
        )
        if customer.default_payment_method
        else None,
        default_shipping_type=shipping_type_orm_to_schema(
            customer.default_shipping_type
        )
        if customer.default_shipping_type
        else None,
        invoice_due_days=customer.invoice_due_days,
        requires_own_codes=customer.requires_own_codes,
        requires_order_email=customer.requires_order_email,
        currency=customer.currency,
    )


def global_settings_orm_to_schema(settings: GlobalSettings) -> GlobalSettingsSchema:
    return GlobalSettingsSchema(
        created=settings.created,
        changed=settings.changed,
        minimum_item_value=float(settings.minimum_item_value),
        minimum_markup_percent=float(settings.minimum_markup_percent),
        selling_price_coefficient=float(settings.selling_price_coefficient),
        default_delivery_days=settings.default_delivery_days,
        code_sequence=CodeSequence(settings.code_sequence),
        base_currency=settings.base_currency,
        supported_currencies=list(SUPPORTED_CURRENCIES),
        exchange_rates=[
            ExchangeRateSchema(currency=rate.currency, rate=float(rate.rate))
            for rate in CurrencyRate.objects.all()
        ],
        logo_url=settings.logo.url if settings.logo else None,
        auto_print_goods_receipt=settings.auto_print_goods_receipt,
    )


def customer_orm_to_schema(customer: Customer) -> CustomerSchema:
    return CustomerSchema(
        created=customer.created,
        changed=customer.changed,
        name=customer.name,
        email=customer.email,
        phone=customer.phone,
        code=customer.code,
        street=customer.street,
        city=customer.city,
        postal_code=customer.postal_code,
        state=customer.state,
        tax_identification=customer.tax_identification,
        identification=customer.identification,
        customer_type=customer.customer_type,
        price_type=customer.price_type,
        invoice_due_days=customer.invoice_due_days,
        block_after_due_days=customer.block_after_due_days,
        is_self=customer.is_self,
        is_supplier=customer.is_supplier,
        requires_origin_country=customer.requires_origin_country,
        minimum_item_value_enabled=customer.minimum_item_value_enabled,
        requires_own_codes=customer.requires_own_codes,
        requires_order_email=customer.requires_order_email,
        invoice_emails=customer.invoice_emails,
        currency=customer.currency,
        minimum_item_value=float(customer.minimum_item_value)
        if customer.minimum_item_value is not None
        else None,
        data_collection_agreement=customer.data_collection_agreement,
        marketing_data_use_agreement=customer.marketing_data_use_agreement,
        is_valid=customer.is_valid,
        is_deleted=customer.is_deleted,
        owner=customer.owner.username if customer.owner else None,
        responsible_user=customer.responsible_user.username
        if customer.responsible_user
        else None,
        group=CustomerGroupSchema.from_orm(customer.customer_group)
        if customer.customer_group
        else None,
        discount_group=DiscountGroupSchema(
            created=customer.discount_group.created,
            changed=customer.discount_group.changed,
            code=customer.discount_group.code,
            name=customer.discount_group.name,
            discount_percent=float(customer.discount_group.discount_percent),
            is_active=customer.discount_group.is_active,
        )
        if customer.discount_group
        else None,
        default_payment_method=CustomerDefaultPaymentMethodSchema(
            created=customer.default_payment_method.created,
            changed=customer.default_payment_method.changed,
            id=customer.default_payment_method.pk,
            name=customer.default_payment_method.name,
            bank_account_id=customer.default_payment_method.bank_account_id,
        )
        if customer.default_payment_method
        else None,
        default_shipping_type=shipping_type_orm_to_schema(
            customer.default_shipping_type
        )
        if customer.default_shipping_type
        else None,
        contacts=[
            ContactPersonSchema.from_orm(contact) for contact in customer.contacts.all()
        ],
        note=customer.note,
        register_information=customer.register_information,
    )


def customer_group_orm_to_schema(group: CustomerGroup) -> CustomerGroupSchema:
    return CustomerGroupSchema(
        code=group.code,
        name=group.name,
        created=group.created,
        changed=group.changed,
    )


def norm_ref_orm_to_schema(norm: Norm) -> NormRefSchema:
    return NormRefSchema(
        id=norm.pk,
        code=norm.code,
        type=cast(NormTypeLiteral, norm.type),
        label=norm.label,
    )


def norm_orm_to_schema(norm: Norm) -> NormSchema:
    return NormSchema(
        id=norm.pk,
        code=norm.code,
        type=cast(NormTypeLiteral, norm.type),
        label=norm.label,
        equivalents=[norm_ref_orm_to_schema(n) for n in norm.equivalents.all()],
    )


def product_orm_to_schema(product: StockProduct) -> ProductSchema:
    dynamic_prices = [
        dynamic_product_price_orm_to_schema(
            dynamic_price,
            base_price=Decimal(str(product.base_price or 0)),
        )
        for dynamic_price in product.dynamic_prices.all()
    ]

    barcode_models = product.barcode_list()
    barcodes = [barcode_orm_to_schema(barcode) for barcode in barcode_models]
    primary_barcode = next((b for b in barcode_models if b.is_primary), None)

    return ProductSchema(
        name=product.name,
        code=product.code,
        type=product.type.name,
        non_physical=product.type.non_physical,
        tax_rate=float(product.type.tax_rate),
        unit=product.unit_of_measure.name,
        group=product.group.name if product.group else None,
        created=product.created,
        changed=product.changed,
        unit_weight=float(product.unit_weight),
        currency=product.currency,
        base_price=float(product.base_price),
        purchase_price=float(product.purchase_price),
        base_price_changed=product.base_price_changed,
        purchase_price_changed=product.purchase_price_changed,
        no_discount=product.no_discount,
        disallow_unpacking=product.disallow_unpacking,
        customs_declaration_group=product.customs_declaration_group,
        norm=norm_orm_to_schema(product.norm) if product.norm else None,
        attributes=product.attributes,
        barcodes=[b for b in barcodes if b is not None],
        primary_barcode=barcode_orm_to_schema(primary_barcode),
        dynamic_prices=dynamic_prices,
    )


def get_product_by_code(product_code: str) -> ProductSchema:
    product = StockProduct.objects.prefetch_related(
        "unit_of_measure",
        "type",
        "group",
        "norm__equivalents",
        "dynamic_prices__customer",
    ).get(code=product_code)
    return product_orm_to_schema(product)


def dynamic_product_price_orm_to_schema(
    dynamic_price: StockProductPrice,
    base_price: Decimal,
) -> DynamicProductPriceSchema:
    fixed_price = Decimal(str(dynamic_price.fixed_price))
    discount_percent = Decimal("0")
    if base_price > 0:
        discount_percent = (
            (Decimal("1") - fixed_price / base_price) * Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return DynamicProductPriceSchema(
        price_id=dynamic_price.pk,
        created=dynamic_price.created,
        changed=dynamic_price.changed,
        fixed_price=float(fixed_price),
        discount_percent=float(discount_percent),
        min_amount=(
            None
            if dynamic_price.min_amount is None
            else float(dynamic_price.min_amount)
        ),
        customer=DynamicProductPriceCustomerSchema(
            code=dynamic_price.customer.code,
            name=dynamic_price.customer.name,
        ),
    )


def discount_group_orm_to_schema(discount_group: PriceGroup) -> DiscountGroupSchema:
    return DiscountGroupSchema(
        created=discount_group.created,
        changed=discount_group.changed,
        code=discount_group.code,
        name=discount_group.name,
        discount_percent=float(discount_group.discount_percent),
        is_active=discount_group.is_active,
    )


def package_orm_to_schema(package_type: PackageType | None) -> PackageSchema | None:
    if package_type is None:
        return None
    return PackageSchema(
        changed=package_type.changed,
        created=package_type.created,
        unit=package_type.unit_of_measure.name
        if package_type.unit_of_measure
        else None,
        type=package_type.name,
        description=package_type.description,
        amount=float(package_type.amount),
    )


def package_type_orm_to_schema(package_type: PackageType) -> PackageTypeSchema:
    return PackageTypeSchema(
        changed=package_type.changed,
        created=package_type.created,
        name=package_type.name,
        description=package_type.description,
        amount=float(package_type.amount),
        unit=package_type.unit_of_measure.name
        if package_type.unit_of_measure
        else None,
    )


def warehouse_item_orm_to_schema(item: WarehouseItem) -> WarehouseItemSchema:
    amount = float(item.amount) if item.amount else None
    package_type = package_orm_to_schema(item.package_type)
    if package_type and package_type.unit and item.package_amount_in_product_uom:
        package_type.amount = item.package_amount_in_product_uom
        if amount is None:
            amount = package_type.amount

    bar = item.get_primary_barcode()
    return WarehouseItemSchema(
        id=item.pk,
        primary_barcode=bar.code if bar else None,
        product=product_orm_to_schema(item.stock_product),
        unit_of_measure=item.unit_of_measure.name,
        created=item.created,
        changed=item.changed,
        amount=float(amount or 0),
        location=location_orm_to_schema(item.location) if item.location else None,
        inbound_order_code=item.order_in.code if item.order_in else None,
        outbound_order_code=item.live_outbound_assignment.warehouse_order.code
        if item.live_outbound_assignment is not None
        else None,
        package=package_type,
        batch=batch_orm_to_schema(item.batch) if getattr(item, "batch") else None,  # type: ignore
        tracking_level=item.tracking_level,  # type: ignore
        origin_country=item.origin_country,
        reserved_amount=float(item.reserved_amount),
        free_amount=float(item.free_amount),
    )


def batch_primary_barcode(batch: Batch) -> str | None:
    primary = batch.get_primary_barcode()
    return primary.code if primary else None


def certification_attachment_to_schema(
    certification: Certification,
) -> MediaFileSchema | None:
    if not certification.attachment or not certification.attachment.name:
        return None
    return MediaFileSchema(
        name=Path(certification.attachment.name).name,
        url=certification.attachment.url,
    )


def certification_orm_to_schema(certification: Certification) -> CertificationSchema:
    codes = [
        code
        for code in (batch_primary_barcode(b) for b in certification.batches.all())
        if code
    ]
    return CertificationSchema(
        id=certification.pk,
        code=certification.code,
        description=certification.description,
        attachment=certification_attachment_to_schema(certification),
        batch_codes=codes,
        created=certification.created,
        changed=certification.changed,
    )


def inbound_order_item_orm_to_schema(
    item: InboundOrderItem,
) -> InboundOrderItemSchema:
    return InboundOrderItemSchema(
        product=product_orm_to_schema(item.stock_product),
        amount=float(item.amount),
        unit_price=float(item.unit_price),
        total_price=float(item.total_price),
        index=item.index,
        requires_certification=item.requires_certification,
        origin_country=item.origin_country,
        certification=certification_orm_to_schema(item.certification)
        if item.certification
        else None,
        batch_code=batch_primary_barcode(item.batch) if item.batch else None,
        changed=item.changed,
        created=item.created,
    )


def customer_product_code_orm_to_schema(
    entry: CustomerProductCode,
) -> CustomerProductCodeSchema:
    return CustomerProductCodeSchema(
        id=entry.pk,
        code=entry.code,
        customer=DynamicProductPriceCustomerSchema(
            code=entry.customer.code, name=entry.customer.name
        ),
        created=entry.created,
        changed=entry.changed,
    )


def customer_codes_of_items(
    customer: Customer, items: list[OutboundOrderItem] | list[OutboundCalculationItem]
) -> dict[int, str]:
    """Customer's own product codes of the items - only for customers ordering by them."""
    if not customer.requires_own_codes or not items:
        return {}
    return CustomerProductCode.codes_for(customer, (i.stock_product_id for i in items))


def outbound_order_item_orm_to_schema(
    item: OutboundOrderItem | OutboundCalculationItem,
    pricing_details: OutboundOrderItemPricingDetailsSchema | None = None,
    customer_codes: dict[int, str] | None = None,
    returned_from_index: int | None = None,
    returned_amount: Decimal = Decimal(0),
    returned_total_price: Decimal = Decimal(0),
    returned_document_total_price: Decimal = Decimal(0),
) -> OutboundOrderItemSchema:
    desired_batch_barcode = None
    if item.desired_batch:
        primary_barcode = item.desired_batch.get_primary_barcode()
        if primary_barcode:
            desired_batch_barcode = primary_barcode.code

    document_total_price = (
        item.total_price
        if item.document_total_price is None
        else item.document_total_price
    )
    is_returned = isinstance(item, OutboundOrderItem) and item.is_returned
    # what stays with the customer: goods taken back are not part of it (a returned row
    # itself is shown as a confirmation only)
    kept_amount = Decimal(0) if is_returned else item.amount - returned_amount
    kept_total_price = (
        Decimal(0) if is_returned else item.total_price - returned_total_price
    )
    kept_document_total_price = (
        Decimal(0)
        if is_returned
        else document_total_price - returned_document_total_price
    )

    return OutboundOrderItemSchema(
        product=product_orm_to_schema(item.stock_product),
        amount=float(item.amount),
        unit_price=float(item.unit_price),
        total_price=float(item.total_price),
        document_unit_price=float(
            item.unit_price
            if item.document_unit_price is None
            else item.document_unit_price
        ),
        document_total_price=float(document_total_price),
        kept_amount=float(kept_amount),
        kept_total_price=float(kept_total_price),
        kept_document_total_price=float(kept_document_total_price),
        index=item.index,
        desired_package_type_name=item.desired_package_type.name
        if item.desired_package_type
        else None,
        desired_batch_code=desired_batch_barcode,
        desired_batch_certification=batch_certification_ref(item.desired_batch),
        note=item.note,
        required_origin_country=item.required_origin_country,
        customer_product_code=(customer_codes or {}).get(item.stock_product_id),
        pricing_details=pricing_details,
        is_returned=is_returned,
        returned_from_index=returned_from_index,
        returned_amount=float(returned_amount),
        changed=item.changed,
        created=item.created,
    )


def credit_note_orm_to_base_schema(
    credit_note: CreditNoteToSupplier | CreditNoteToCustomer,
) -> CreditNoteBaseSchema:
    items = [
        CreditNoteItemSchema(
            id=item.pk,
            product=product_orm_to_schema(item.stock_product),
            amount=float(item.amount),
            unit_price=float(item.unit_price),
            tax_rate=float(item.tax_rate),
            total_price=float(row_total(item.amount, item.unit_price)),
            changed=item.changed,
            created=item.created,
        )
        for item in sorted(credit_note.items.all(), key=lambda i: i.pk)
    ]
    return CreditNoteBaseSchema(
        code=credit_note.code,
        direction=(
            CreditNoteDirection.RECEIVED
            if isinstance(credit_note, CreditNoteToSupplier)
            else CreditNoteDirection.ISSUED
        ),
        created=credit_note.created,
        changed=credit_note.changed,
        reason=credit_note.reason,
        note=credit_note.note,
        state=CreditNoteState.get_label(credit_note.state),
        confirmed_date=credit_note.confirmed_date,
        items=items,
        total_price=float(credit_note_total(credit_note)),
        total_price_with_tax=float(credit_note_total_with_tax(credit_note)),
    )


def inbound_warehouse_order_to_base_schema(
    w_order: InboundWarehouseOrder,
) -> InboundWarehouseOrderBaseSchema:
    def to_shallow_base(
        order: InboundWarehouseOrder,
    ) -> InboundWarehouseOrderBaseSchema:
        return InboundWarehouseOrderBaseSchema(
            code=order.code,
            order_code=_inbound_wo_parent_code(order),
            state=InboundWarehouseOrderState.get_label(order.state),
            created=order.created,
            changed=order.changed,
            parent_order=None,
            child_orders=[],
        )

    parent_order = w_order.primary_order

    return InboundWarehouseOrderBaseSchema(
        code=w_order.code,
        order_code=_inbound_wo_parent_code(w_order),
        state=InboundWarehouseOrderState.get_label(w_order.state),
        created=w_order.created,
        changed=w_order.changed,
        parent_order=to_shallow_base(parent_order) if parent_order else None,
        child_orders=[to_shallow_base(child) for child in w_order.derived_orders.all()],
    )


def _newest_movements_first(movements):
    return sorted(movements, key=lambda movement: movement.moved_at, reverse=True)


def _newest_first(rows):
    """Sort in Python: `.order_by()` on a related manager would bypass the prefetch."""
    return sorted(rows, key=lambda row: row.created, reverse=True)


def _duplicate_external_codes(record) -> list[str]:
    """Codes of the counterparty's other records sharing `external_code` (soft warning).

    Querysets from `*_for_schema` carry a `has_duplicate_external_code` annotation, so
    only the (rare) duplicated rows cost a query; elsewhere it is computed on demand.
    """
    flag = getattr(record, "has_duplicate_external_code", None)
    if flag is False:
        return []
    return [d.code for d in external_code_duplicates_service.for_record(record)]


def inbound_order_orm_to_schema(order: InboundOrder) -> InboundOrderSchema:
    duplicates = _duplicate_external_codes(order)
    warehouse_orders = [
        InboundWarehouseOrderBaseSchema(
            code=wo.code,
            order_code=order.code,
            state=InboundWarehouseOrderState.get_label(wo.state),
            created=wo.created,
            changed=wo.changed,
            parent_order=(
                InboundWarehouseOrderBaseSchema(
                    code=wo.primary_order.code,
                    order_code=_inbound_wo_parent_code(wo.primary_order),
                    state=InboundWarehouseOrderState.get_label(wo.primary_order.state),
                    created=wo.primary_order.created,
                    changed=wo.primary_order.changed,
                    parent_order=None,
                    child_orders=[],
                )
                if wo.primary_order
                else None
            ),
            child_orders=[
                InboundWarehouseOrderBaseSchema(
                    code=child.code,
                    order_code=_inbound_wo_parent_code(child),
                    state=InboundWarehouseOrderState.get_label(child.state),
                    created=child.created,
                    changed=child.changed,
                    parent_order=None,
                    child_orders=[],
                )
                for child in wo.derived_orders.all()
            ],
        )
        for wo in _newest_first(order.warehouse_orders.all())
    ]
    return InboundOrderSchema(
        created=order.created,
        changed=order.changed,
        code=order.code,
        external_code=order.external_code,
        duplicate_external_code=bool(duplicates),
        duplicate_external_codes=duplicates,
        supplier=customer_orm_to_base_schema(order.supplier),
        customer=customer_orm_to_base_schema(order.customer),
        type=OrderType.Inbound,
        description=order.description,
        note=order.note,
        currency=order.currency,
        warehouse_order_codes=[wo.code for wo in order.warehouse_orders.all()],
        warehouse_orders=warehouse_orders,
        state=InboundOrderState.get_label(order.state),
        items=[inbound_order_item_orm_to_schema(item) for item in order.items.all()],
        credit_notes=[
            credit_note_orm_to_base_schema(note)
            for note in _newest_first(order.credit_notes.all())
        ],
        invoice=invoice_orm_to_schema(order.invoice) if order.invoice else None,
        requested_delivery_date=order.requested_delivery_date,
        cancelled_date=order.cancelled_date,
        received_date=order.received_date,
    )


def outbound_order_orm_to_schema(order: OutboundOrder) -> OutboundOrderSchema:
    duplicates = _duplicate_external_codes(order)
    expedition_date, expedition_date_actual = expedition_date_service.displayed(order)

    def to_outbound_warehouse_base(
        warehouse_order: OutboundWarehouseOrder,
        fallback_order_code: str,
    ) -> OutboundWarehouseOrderBaseSchema:
        warehouse_order_parent = warehouse_order.order
        return OutboundWarehouseOrderBaseSchema(
            code=warehouse_order.code,
            order_code=warehouse_order_parent.code
            if warehouse_order_parent
            else fallback_order_code,
            state=OutboundWarehouseOrderState.get_label(warehouse_order.state),
            is_quick=order.is_quick,
            created=warehouse_order.created,
            changed=warehouse_order.changed,
            completed_date=warehouse_order.completed_date,
            parent_order=None,
            child_orders=[],
        )

    warehouse_orders = [
        OutboundWarehouseOrderBaseSchema(
            code=wo.code,
            order_code=order.code,
            state=OutboundWarehouseOrderState.get_label(wo.state),
            is_quick=order.is_quick,
            created=wo.created,
            changed=wo.changed,
            completed_date=wo.completed_date,
            parent_order=(
                to_outbound_warehouse_base(wo.primary_order, order.code)
                if wo.primary_order
                else None
            ),
            child_orders=[
                to_outbound_warehouse_base(child, order.code)
                for child in wo.derived_orders.all()
            ],
        )
        for wo in _newest_first(order.warehouse_orders.all())
    ]
    # reverse one-to-one: missing when the order was not created from a calculation
    calculation = getattr(order, "calculation", None)
    # created with the order (signal); only legacy rows may lack it until migrated
    shipping = getattr(order, "shipping", None)
    if shipping is None:
        from apps.warehouse.core.services.shipping import shipping_service

        shipping = shipping_service.ensure_order_shipping(order)
    order_items = list(order.items.all())
    customer_codes = customer_codes_of_items(order.customer, order_items)
    index_by_pk = {item.pk: item.index for item in order_items}
    returned_amounts: dict[int, Decimal] = defaultdict(Decimal)
    returned_totals: dict[int, Decimal] = defaultdict(Decimal)
    returned_document_totals: dict[int, Decimal] = defaultdict(Decimal)
    for item in order_items:
        if item.is_returned and item.returned_from_id is not None:
            returned_amounts[item.returned_from_id] += item.amount
            returned_totals[item.returned_from_id] += item.total_price
            returned_document_totals[item.returned_from_id] += (
                item.total_price
                if item.document_total_price is None
                else item.document_total_price
            )
    return_warehouse_orders = [
        InboundWarehouseOrderBaseSchema(
            code=wo.code,
            order_code=order.code,
            state=InboundWarehouseOrderState.get_label(wo.state),
            created=wo.created,
            changed=wo.changed,
            parent_order=None,
            child_orders=[],
        )
        for wo in _newest_first(order.return_warehouse_orders.all())
    ]
    return OutboundOrderSchema(
        is_quick=order.is_quick,
        created=order.created,
        changed=order.changed,
        code=order.code,
        calculation_code=calculation.code if calculation else None,
        external_code=order.external_code,
        duplicate_external_code=bool(duplicates),
        duplicate_external_codes=duplicates,
        customer=customer_orm_to_base_schema(order.customer),
        contact=ContactPersonSchema.from_orm(order.contact) if order.contact else None,
        supplier=customer_orm_to_base_schema(order.supplier),
        type=OrderType.Outbound,
        description=order.description,
        note=order.note,
        currency=order.currency,
        document_currency=order.document_currency,
        exchange_rate=float(order.exchange_rate),
        warehouse_order_codes=[wo.code for wo in order.warehouse_orders.all()],
        manufacturing_order_codes=[
            mo.code
            for mo in sorted(
                order.manufacturing_orders.all(), key=lambda m: m.created, reverse=True
            )
        ],
        warehouse_orders=warehouse_orders,
        state=OutboundOrderState.get_label(order.state),
        items=[
            outbound_order_item_orm_to_schema(
                item,
                customer_codes=customer_codes,
                returned_from_index=index_by_pk.get(item.returned_from_id)
                if item.returned_from_id is not None
                else None,
                returned_amount=returned_amounts[item.pk],
                returned_total_price=returned_totals[item.pk],
                returned_document_total_price=returned_document_totals[item.pk],
            )
            for item in order_items
        ],
        return_warehouse_orders=return_warehouse_orders,
        credit_notes=[
            credit_note_orm_to_base_schema(note)
            for note in _newest_first(order.credit_notes.all())
        ],
        invoice=invoice_orm_to_schema(order.invoice) if order.invoice else None,
        shipping=outbound_order_shipping_orm_to_schema(shipping),
        # net weight: goods taken back do not count
        total_weight=float(
            sum(
                (
                    (-1 if item.is_returned else 1)
                    * item.amount
                    * item.stock_product.unit_weight
                    for item in order_items
                ),
                Decimal(0),
            )
        ),
        requested_delivery_date=order.requested_delivery_date,
        cancelled_date=order.cancelled_date,
        fulfilled_date=order.fulfilled_date,
        expedition_date=expedition_date,
        expedition_date_actual=expedition_date_actual,
    )


def outbound_calculation_orm_to_schema(
    calculation: OutboundCalculation,
) -> OutboundCalculationSchema:
    calculation_items = list(calculation.items.all())
    customer_codes = customer_codes_of_items(calculation.customer, calculation_items)
    duplicates = _duplicate_external_codes(calculation)
    return OutboundCalculationSchema(
        created=calculation.created,
        changed=calculation.changed,
        code=calculation.code,
        external_code=calculation.external_code,
        duplicate_external_code=bool(duplicates),
        duplicate_external_codes=duplicates,
        customer=customer_orm_to_base_schema(calculation.customer),
        contact=ContactPersonSchema.from_orm(calculation.contact)
        if calculation.contact
        else None,
        supplier=customer_orm_to_base_schema(calculation.supplier),
        type=OrderType.Outbound,
        description=calculation.description,
        note=calculation.note,
        currency=calculation.currency,
        document_currency=calculation.document_currency,
        exchange_rate=float(calculation.exchange_rate),
        state=OutboundCalculationState.get_label(calculation.state),
        items=[
            outbound_order_item_orm_to_schema(item, customer_codes=customer_codes)
            for item in calculation_items
        ],
        requested_delivery_date=calculation.requested_delivery_date,
        order_code=calculation.order.code if calculation.order else None,
    )


def credit_note_orm_to_schema(
    credit_note: CreditNoteToSupplier | CreditNoteToCustomer,
) -> CreditNoteSchema:
    warehouse_order = credit_note.warehouse_order
    return CreditNoteSchema(
        **credit_note_orm_to_base_schema(credit_note).model_dump(),
        order=base_order_orm_to_schema(credit_note.order),
        warehouse_order_code=warehouse_order.code if warehouse_order else None,
    )


def _certification_for_batch_barcode(code: str | None) -> CertificationRefSchema | None:
    """Certification of the batch carrying the barcode `code` (if any)."""
    if not code:
        return None
    batch_ids = Barcode.objects.filter(
        content_type=ContentType.objects.get_for_model(Batch), code=code
    ).values_list("object_id", flat=True)
    batch = (
        Batch.objects.filter(pk__in=batch_ids, certification__isnull=False)
        .select_related("certification")
        .first()
    )
    if batch is None or batch.certification is None:
        return None
    return CertificationRefSchema(
        id=batch.certification.pk, code=batch.certification.code
    )


def inbound_warehouse_order_item_to_schema(
    item: InboundWarehouseOrderItem,
) -> InboundWarehouseOrderItemSchema:
    linked_items = list(item.warehouse_items.all())
    outbound_assignment = next(
        (
            linked_item.live_outbound_assignment
            for linked_item in linked_items
            if linked_item.live_outbound_assignment is not None
        ),
        None,
    )
    outbound_order_code = (
        outbound_assignment.warehouse_order.code if outbound_assignment else None
    )

    is_pending = item.warehouse_order.state == InboundWarehouseOrderState.DRAFT or any(
        linked_item.location.is_putaway
        for linked_item in linked_items
        if linked_item.location is not None
    )
    if outbound_order_code is not None:
        is_pending = False

    return InboundWarehouseOrderItemSchema(
        id=item.pk,
        product=product_orm_to_schema(item.stock_product),
        unit_of_measure=item.stock_product.unit_of_measure.name,
        amount=item.amount,
        tracking_level=item.tracking_level,  # type: ignore
        package=package_orm_to_schema(item.package_type),
        unit_price_at_receipt=item.unit_price_at_receipt,
        index=item.index,
        batch_barcode=item.batch_barcode,
        certification=_certification_for_batch_barcode(item.batch_barcode),
        origin_country=item.origin_country,
        pending=is_pending,
        warehouse_item_id=linked_items[0].pk if linked_items else None,
        outbound_order_code=outbound_order_code,
        created=item.created,
        changed=item.changed,
    )


def _inbound_wo_parent_code(w_order: InboundWarehouseOrder) -> str:
    if w_order.order:
        return w_order.order.code
    if w_order.manufacturing_order:
        return w_order.manufacturing_order.code
    if w_order.return_order:
        return w_order.return_order.code
    return w_order.code


def base_order_orm_to_schema(
    order: InboundOrder | OutboundOrder | ManufacturingOrder,
) -> BaseOrder:
    if isinstance(order, InboundOrder):
        state = InboundOrderState.get_label(order.state)
        type_ = OrderType.Inbound
        currency = order.currency
    elif isinstance(order, OutboundOrder):
        state = OutboundOrderState.get_label(order.state)
        type_ = OrderType.Outbound
        currency = order.currency
    else:
        state = ManufacturingOrderState.get_label(order.state)
        type_ = OrderType.Manufacturing
        currency = "CZK"  # ugh... filthy

    return BaseOrder(
        code=order.code,
        state=state,
        supplier=customer_orm_to_base_schema(order.supplier),
        customer=customer_orm_to_base_schema(order.customer),
        type=type_,
        created=order.created,
        changed=order.changed,
        currency=currency,
    )


def warehouse_inbound_order_orm_to_schema(
    w_order: InboundWarehouseOrder,
) -> InboundWarehouseOrderSchema:
    order_items = list(w_order.order_items.all())
    order_item_schemas = [
        inbound_warehouse_order_item_to_schema(item) for item in order_items
    ]

    # total_amount / remaining_amount should reflect frozen warehouse-order lines,
    # not live WarehouseItem rows that may later merge or split.
    if order_item_schemas:
        total_amount: float = sum(float(item.amount) for item in order_item_schemas)
    elif w_order.order:
        total_amount = sum(float(item.amount) for item in w_order.order.items.all())
    elif w_order.manufacturing_order:
        total_amount = sum(
            float(item.out_amount) for item in w_order.manufacturing_order.items.all()
        )
    elif w_order.return_order:
        total_amount = sum(
            float(item.amount) for item in w_order.returned_order_items.all()
        )
    else:
        total_amount = 0.0

    warehouse_items = list(w_order.items.all())
    remaining_amount = sum(
        float(item.amount) for item in order_item_schemas if item.pending
    ) or sum(
        float(item.amount)
        for item in warehouse_items
        if item.location is not None and item.location.is_putaway
    )

    parent_order = w_order.primary_order

    # Build the linked inbound/manufacturing order reference (only set for regular inbound orders)
    if w_order.order:
        linked_order = base_order_orm_to_schema(w_order.order)
        supplier_notes = _newest_first(w_order.supplier_credit_notes.all())
        credit_note = (
            credit_note_orm_to_schema(supplier_notes[0]) if supplier_notes else None
        )
    elif w_order.manufacturing_order:
        linked_order = base_order_orm_to_schema(w_order.manufacturing_order)
        credit_note = None
    elif w_order.return_order:
        linked_order = base_order_orm_to_schema(w_order.return_order)
        customer_note = getattr(w_order, "customer_credit_note", None)
        credit_note = (
            credit_note_orm_to_schema(customer_note) if customer_note else None
        )
    else:
        raise ValueError(
            f"Warehouse order '{w_order.code}' is missing its parent order "
            "(purchase, manufacturing or returned sales order)."
        )

    def _child_parent_code(child: InboundWarehouseOrder) -> str:
        return _inbound_wo_parent_code(child)

    total_price_at_receipt = sum(
        (
            item.amount * (item.unit_price_at_receipt or 0)
            for item in order_item_schemas
        ),
        Decimal("0"),
    )
    # Frozen at draft confirmation; until then the parent order's currency applies.
    currency = w_order.currency if w_order.valued_at else linked_order.currency

    return InboundWarehouseOrderSchema(
        code=w_order.code,
        created=w_order.created,
        changed=w_order.changed,
        order_items=order_item_schemas,
        items=[warehouse_item_orm_to_schema(item) for item in warehouse_items],
        movements=[
            warehouse_movement_orm_to_schema(movement)
            for movement in _newest_movements_first(w_order.warehouse_movements.all())
        ],
        completed_items_count=len(
            [
                item
                for item in warehouse_items
                if item.location is None or not item.location.is_putaway
            ]
        ),
        total_amount=total_amount,
        remaining_amount=remaining_amount,
        total_price_at_receipt=total_price_at_receipt,
        prices_missing=(
            w_order.state == InboundWarehouseOrderState.DRAFT
            # purchase / return receipts never carry manufacturing rows - no query
            and bool(w_order.manufacturing_order_id or w_order.primary_order_id)
            and bool(unpriced_item_ids(w_order))
        ),
        currency=currency,
        order_code=linked_order.code,
        order=linked_order,
        state=InboundWarehouseOrderState.get_label(w_order.state),
        parent_order=(
            InboundWarehouseOrderBaseSchema(
                code=parent_order.code,
                order_code=_child_parent_code(parent_order),
                state=InboundWarehouseOrderState.get_label(parent_order.state),
                created=parent_order.created,
                changed=parent_order.changed,
                parent_order=None,
                child_orders=[],
            )
            if parent_order
            else None
        ),
        child_orders=[
            InboundWarehouseOrderBaseSchema(
                code=child.code,
                order_code=_child_parent_code(child),
                state=InboundWarehouseOrderState.get_label(child.state),
                created=child.created,
                changed=child.changed,
                parent_order=None,
                child_orders=[],
            )
            for child in w_order.derived_orders.all()
        ],
        credit_note=credit_note,
    )


def warehouse_outbound_order_to_base_schema(
    w_order: OutboundWarehouseOrder,
) -> OutboundWarehouseOrderBaseSchema:
    linked_order = w_order.order or w_order.manufacturing_order
    if linked_order is None:
        raise ValueError(
            f"Outbound warehouse order {w_order.code} is missing both "
            "outbound order and manufacturing order"
        )

    def to_shallow_base(
        order: OutboundWarehouseOrder,
    ) -> OutboundWarehouseOrderBaseSchema:
        order_parent = order.order or order.manufacturing_order
        return OutboundWarehouseOrderBaseSchema(
            code=order.code,
            order_code=order_parent.code if order_parent else linked_order.code,
            state=OutboundWarehouseOrderState.get_label(order.state),
            is_quick=order.is_quick,
            created=order.created,
            changed=order.changed,
            completed_date=order.completed_date,
            parent_order=None,
            child_orders=[],
        )

    parent_order = w_order.primary_order
    return OutboundWarehouseOrderBaseSchema(
        code=w_order.code,
        order_code=linked_order.code,
        state=OutboundWarehouseOrderState.get_label(w_order.state),
        is_quick=w_order.is_quick,
        created=w_order.created,
        changed=w_order.changed,
        completed_date=w_order.completed_date,
        parent_order=to_shallow_base(parent_order) if parent_order else None,
        child_orders=[to_shallow_base(child) for child in w_order.derived_orders.all()],
    )


def warehouse_outbound_order_orm_to_schema(
    w_order: OutboundWarehouseOrder,
) -> OutboundWarehouseOrderSchema:
    if w_order.order:
        base_order = base_order_orm_to_schema(w_order.order)
    elif w_order.manufacturing_order:
        base_order = base_order_orm_to_schema(w_order.manufacturing_order)
    else:
        raise ValueError(
            f"Outbound warehouse order {w_order.code} is missing both "
            "outbound order and manufacturing order"
        )

    order_items = list(w_order.order_items.all())

    order_item_schemas = []
    assigned_items = []
    for item in order_items:
        desired_batch_barcode = None
        if item.desired_batch:
            primary_barcode = item.desired_batch.get_primary_barcode()
            if primary_barcode:
                desired_batch_barcode = primary_barcode.code

        assigned_item_schema = None
        if item.warehouse_item:
            assigned_item_schema = warehouse_item_orm_to_schema(item.warehouse_item)
            assigned_items.append(assigned_item_schema)

        item_schema = OutboundWarehouseOrderItemSchema(
            id=item.pk,
            product=product_orm_to_schema(item.stock_product),
            unit_of_measure=item.stock_product.unit_of_measure.name,
            amount=item.amount,
            desired_package_type_name=item.desired_package_type.name
            if item.desired_package_type
            else None,
            desired_batch_code=desired_batch_barcode,
            desired_batch_certification=batch_certification_ref(item.desired_batch),
            required_origin_country=item.required_origin_country,
            warehouse_item_id=item.warehouse_item.pk if item.warehouse_item else None,
            warehouse_item=assigned_item_schema,
            pending=item.warehouse_item is None,
            index=item.index,
            source_order_item_id=item.source_order_item_id,
            price_at_shipment=item.price_at_shipment,
            suggested_item=warehouse_item_orm_to_schema(item.reserved_item)
            if item.reserved_item and not item.warehouse_item
            else None,
            reserved_amount=item.reserved_amount
            if not item.warehouse_item
            else Decimal("0"),
            unavailable=item.unavailable and not item.warehouse_item,
            created=item.created,
            changed=item.changed,
        )
        item_schema.item_barcode = issued_item_barcode(item_schema)
        order_item_schemas.append(item_schema)

    expected_amount = sum(float(item.amount) for item in order_items)
    remaining_amount = sum(
        float(item.amount) for item in order_item_schemas if item.pending
    )
    total_price_at_shipment = sum(
        (
            item.price_at_shipment
            for item in order_item_schemas
            if item.price_at_shipment is not None
        ),
        Decimal("0"),
    )

    parent_order = w_order.primary_order

    return OutboundWarehouseOrderSchema(
        code=w_order.code,
        created=w_order.created,
        changed=w_order.changed,
        order_items=order_item_schemas,
        items=assigned_items,
        movements=[
            warehouse_movement_orm_to_schema(movement)
            for movement in _newest_movements_first(w_order.warehouse_movements.all())
        ],
        completed_items_count=len(
            [item for item in order_item_schemas if item.warehouse_item_id is not None]
        ),
        total_amount=expected_amount,
        remaining_amount=remaining_amount,
        total_price_at_shipment=total_price_at_shipment,
        order_code=base_order.code,
        order=base_order,
        state=OutboundWarehouseOrderState.get_label(w_order.state),
        is_quick=w_order.is_quick,
        completed_date=w_order.completed_date,
        parent_order=(
            warehouse_outbound_order_to_base_schema(parent_order)
            if parent_order
            else None
        ),
        child_orders=[
            warehouse_outbound_order_to_base_schema(child)
            for child in w_order.derived_orders.all()
        ],
    )


def manufacturing_order_item_orm_to_schema(
    item: ManufacturingOrderItem,
    picked_costs: dict[int, Decimal] | None = None,
) -> ManufacturingOrderItemSchema:
    """picked_costs: per-item picked cost of the whole order (queried when omitted)."""
    if picked_costs is None:
        picked_costs = picked_cost_by_item(item.order)
    return ManufacturingOrderItemSchema(
        id=item.pk,
        in_product=product_orm_to_schema(item.in_product),
        in_amount=float(item.in_amount),
        out_product=product_orm_to_schema(item.out_product),
        out_amount=float(item.out_amount),
        index=item.index,
        desired_package_type_name=item.desired_package_type.name
        if item.desired_package_type
        else None,
        desired_batch_code=batch_primary_barcode(item.desired_batch)
        if item.desired_batch
        else None,
        desired_batch_certification=batch_certification_ref(item.desired_batch),
        required_origin_country=item.required_origin_country,
        part_number=item.part_number,
        material=item.material,
        surface=item.surface,
        tested_amount=item.tested_amount,
        series_amount=item.series_amount,
        order_number=item.order_number,
        inspection_status=_inspection_status(item),
        out_unit_price=float(item.out_unit_price)
        if item.out_unit_price is not None
        else None,
        profit=item_profit(item, picked_costs.get(item.pk)),
        added_price=float(item.added_price) if item.added_price is not None else None,
        issue_price=item_issue_price(item, picked_costs.get(item.pk)),
        receipt_price=item_receipt_price(item, picked_costs.get(item.pk)),
        created=item.created,
        changed=item.changed,
    )


def _inspection_status(item: ManufacturingOrderItem) -> InspectionStatus | None:
    try:
        inspection = item.inspection
    except ObjectDoesNotExist:
        return None
    return inspection_status(inspection.rows)


def inspection_status(rows: list[list]) -> InspectionStatus:
    """pending: no cell filled (incl. empty table), in_progress: some, completed: all."""
    cells = [cell for row in rows for cell in row]
    filled = sum(cell is not None for cell in cells)
    if filled == 0:
        return "pending"
    return "completed" if filled == len(cells) else "in_progress"


def manufacturing_order_orm_to_schema(
    order: ManufacturingOrder,
) -> ManufacturingOrderSchema:
    from apps.warehouse.models.warehouse import OutboundWarehouseOrderState

    outbound_wos = [
        OutboundWarehouseOrderBaseSchema(
            code=wo.code,
            state=OutboundWarehouseOrderState.get_label(wo.state),
            created=wo.created,
            changed=wo.changed,
            completed_date=wo.completed_date,
            order_code=order.code,
        )
        for wo in order.outbound_warehouse_orders.order_by("-created").all()
    ]
    picked_costs = picked_cost_by_item(order)
    inbound_wos = [
        InboundWarehouseOrderBaseSchema(
            code=wo.code,
            state=InboundWarehouseOrderState.get_label(wo.state),
            order_code=order.code,
            created=wo.created,
            changed=wo.changed,
        )
        for wo in order.inbound_warehouse_orders.order_by("-created").all()
    ]
    return ManufacturingOrderSchema(
        code=order.code,
        description=order.description,
        note=order.note,
        state=ManufacturingOrderState.get_label(order.state),
        is_external=order.is_external,
        outbound_order=(
            ManufacturingOrderOutboundOrderRefSchema(
                code=order.outbound_order.code,
                customer_name=order.outbound_order.customer.name,
            )
            if order.outbound_order
            else None
        ),
        customer=customer_orm_to_base_schema(order.customer),
        supplier=customer_orm_to_base_schema(order.supplier),
        type=OrderType.Manufacturing,
        items=[
            manufacturing_order_item_orm_to_schema(item, picked_costs)
            for item in order.items.select_related("inspection", "in_product")
        ],
        outbound_warehouse_orders=outbound_wos,
        inbound_warehouse_orders=inbound_wos,
        cancelled_date=order.cancelled_date,
        completed_date=order.completed_date,
        total_price=order_total_price(order, picked_costs),
        price_editable=price_editable(order),
        created=order.created,
        changed=order.changed,
        currency="CZK",
    )


def warehouse_movement_orm_to_schema(
    movement: WarehouseMovement,
) -> WarehouseMovementSchema:
    return WarehouseMovementSchema(
        moved_at=movement.moved_at,
        location_from_code=movement.location_from.code
        if movement.location_from
        else None,
        location_to_code=movement.location_to.code if movement.location_to else None,
        stock_product=product_orm_to_schema(movement.stock_product),
        amount=float(movement.amount),
        item=warehouse_item_orm_to_schema(movement.item) if movement.item else None,
        batch_id=movement.batch_id,
    )


def email_account_orm_to_schema(account: EmailAccount) -> EmailAccountSchema:
    return EmailAccountSchema(
        created=account.created,
        changed=account.changed,
        id=account.pk,
        name=account.name,
        host=account.host,
        port=account.port,
        username=account.username,
        has_password=bool(account.password),
        security=EmailSecurity(account.security),
        timeout=account.timeout,
        from_email=account.from_email,
        from_name=account.from_name,
        reply_to=account.reply_to,
        is_default=account.is_default,
        is_configured=account.is_configured,
    )


def email_account_orm_to_option(account: EmailAccount) -> EmailAccountOptionSchema:
    return EmailAccountOptionSchema(
        id=account.pk,
        name=account.name,
        from_email=account.from_email,
        from_name=account.from_name,
        is_default=account.is_default,
        is_configured=account.is_configured,
    )
