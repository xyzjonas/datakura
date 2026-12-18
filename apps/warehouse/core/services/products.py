from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal, ROUND_HALF_UP

from django.db import IntegrityError, transaction
from django.contrib.contenttypes.models import ContentType
from django.db.models import (
    Case,
    Exists,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Value,
    When,
)

from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.services.ordering import OrderingMap, lower, ordering_service
from apps.warehouse.core.services.norms import norms_service
from apps.warehouse.core.schemas.type import ProductTypeCreateOrUpdateSchema
from apps.warehouse.core.schemas.product import (
    ProductBarcodeCreateSchema,
    ProductBarcodeUpdateSchema,
    ProductCreateOrUpdateSchema,
    ProductBasePriceSchema,
    ProductCustomsWeightSchema,
    ProductDuplicateSchema,
    CustomerPriceOverrideUpsertSchema,
    DynamicProductPriceCreateSchema,
    DynamicProductPriceUpdateSchema,
    SellingPriceLookupSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.core.transformation import get_product_by_code
from apps.warehouse.models.barcode import Barcode, BarcodeType
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.packaging import UnitOfMeasure
from apps.warehouse.models.product import (
    Norm,
    StockProduct,
    PriceGroup,
    ProductType,
    ProductGroup,
    StockProductPrice,
)


PRODUCTS_ORDERING: OrderingMap = {
    "code": "code",
    "name": lower("name"),
    "type": lower("type__name"),
    "group": lower("group__name"),
}


def _blank_to_none(value: str | None) -> str | None:
    return (value or "").strip() or None


class StockProductsService:
    @staticmethod
    def filtered(
        search_term: str | None = None,
        product_type: str | None = None,
        product_group: str | None = None,
        ordering: str | None = None,
    ) -> QuerySet[StockProduct]:
        """Products matching the list filters - shared by the list and the export."""
        qs = (
            StockProduct.objects.select_related(
                "type", "unit_of_measure__base_uom", "group", "norm"
            )
            .prefetch_related("dynamic_prices__customer", "norm__equivalents")
            .with_barcodes()
        )
        if search_term:
            qs = StockProductsService.search(qs, search_term)
        if product_type:
            qs = qs.filter(type__name=product_type)
        if product_group:
            qs = qs.filter(group__name=product_group)
        return StockProductsService.order(qs, ordering).all()

    @staticmethod
    def search(qs: QuerySet[StockProduct], term: str) -> QuerySet[StockProduct]:
        """Substring search on code/name/barcode, best matches first.

        Rank: exact code or barcode, code prefix, code substring, name prefix,
        name substring (a barcode substring ranks as a name substring); ties are
        sorted alphabetically by code.
        """
        barcodes = Barcode.objects.filter(
            content_type=ContentType.objects.get_for_model(StockProduct),
            object_id=OuterRef("pk"),
        )
        return (
            qs.annotate(
                barcode_exact=Exists(barcodes.filter(code__iexact=term)),
                barcode_partial=Exists(barcodes.filter(code__icontains=term)),
            )
            .filter(
                Q(code__icontains=term)
                | Q(name__icontains=term)
                | Q(barcode_partial=True)
            )
            .annotate(
                search_rank=Case(
                    When(Q(code__iexact=term) | Q(barcode_exact=True), then=Value(0)),
                    When(code__istartswith=term, then=Value(1)),
                    When(code__icontains=term, then=Value(2)),
                    When(name__istartswith=term, then=Value(3)),
                    default=Value(4),
                    output_field=IntegerField(),
                )
            )
            .order_by("search_rank", "code")
        )

    @staticmethod
    def order(
        qs: QuerySet[StockProduct], ordering: str | None
    ) -> QuerySet[StockProduct]:
        """Apply the `ordering` param; without it keep the current order."""
        if not (ordering and ordering.strip()):
            return qs
        return ordering_service.apply(qs, ordering, PRODUCTS_ORDERING)

    @staticmethod
    def _derive_discount_percent(base_price: Decimal, final_price: Decimal) -> Decimal:
        if base_price <= 0:
            return Decimal("0")
        return ((Decimal("1") - final_price / base_price) * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @staticmethod
    def _resolve_selling_price(
        product: StockProduct,
        customer: Customer | None = None,
        customer_overrides: dict[int, StockProductPrice] | None = None,
    ) -> tuple[Decimal, Decimal, str, str]:
        """
        `customer_overrides` (product id -> price, see `get_customer_overrides`) saves
        the per-product query when resolving many products for one customer.
        """
        base_price = Decimal(str(product.base_price or 0))

        if customer:
            if customer_overrides is not None:
                customer_discount = customer_overrides.get(product.pk)
            else:
                # Quantity limited prices need an amount, which the lookup doesn't have
                customer_discount = StockProductPrice.objects.filter(
                    product=product,
                    customer=customer,
                    min_amount__isnull=True,
                ).first()
            if customer_discount:
                final_price = Decimal(str(customer_discount.fixed_price))
                discount_percent = StockProductsService._derive_discount_percent(
                    base_price,
                    final_price,
                )
                return (
                    final_price,
                    discount_percent,
                    f"Customer override for {customer.code}",
                    "CUSTOMER_OVERRIDE",
                )

        if product.no_discount:
            return (
                base_price,
                Decimal("0"),
                "Discount groups disabled for this product",
                "NO_DISCOUNT",
            )

        if customer and customer.discount_group and customer.discount_group.is_active:
            discount_percent = Decimal(str(customer.discount_group.discount_percent))
            final_price = base_price * (
                Decimal("1") - discount_percent / Decimal("100")
            )
            return (
                final_price,
                discount_percent,
                f"Discount group {customer.discount_group.code}",
                "CUSTOMER_GROUP",
            )

        return base_price, Decimal("0"), "Base selling price", "BASE_PRICE"

    @staticmethod
    def get_selling_price_lookup(
        product_code: str,
        customer_code: str | None = None,
    ) -> SellingPriceLookupSchema:
        product = StockProduct.objects.get(code=product_code)
        customer = (
            Customer.objects.select_related("discount_group").get(code=customer_code)
            if customer_code
            else None
        )
        return StockProductsService.build_selling_price_lookup(product, customer)

    @staticmethod
    def get_customer_overrides(
        customer: Customer, products: Iterable[StockProduct]
    ) -> dict[int, StockProductPrice]:
        """
        The customer's price overrides without a minimum amount, for all the products
        in one query (the same row `.first()` would pick for each of them).
        """
        overrides: dict[int, StockProductPrice] = {}
        for price in StockProductPrice.objects.filter(
            customer=customer,
            product__in=list(products),
            min_amount__isnull=True,
        ):
            overrides.setdefault(price.product_id, price)
        return overrides

    @staticmethod
    def build_selling_price_lookup(
        product: StockProduct,
        customer: Customer | None = None,
        customer_overrides: dict[int, StockProductPrice] | None = None,
    ) -> SellingPriceLookupSchema:
        base_price = Decimal(str(product.base_price or 0))

        final_price, discount_percent, reason, source = (
            StockProductsService._resolve_selling_price(
                product, customer, customer_overrides
            )
        )
        return SellingPriceLookupSchema(
            product_code=product.code,
            customer_code=customer.code if customer else None,
            base_price=float(base_price.quantize(Decimal("0.01"))),
            final_price=float(final_price.quantize(Decimal("0.01"))),
            discount_percent=float(discount_percent),
            reason=reason,
            source=source,
        )

    @staticmethod
    def _resolve_norm(norm_type: str | None, norm_code: str | None) -> Norm | None:
        if not norm_type or not norm_code:
            return None
        return norms_service.get_or_create(norm_type, norm_code)

    @staticmethod
    def _build_product_defaults(params: ProductCreateOrUpdateSchema):
        product_type, _ = ProductType.objects.get_or_create(name=params.type)
        unit_of_measure, _ = UnitOfMeasure.objects.get_or_create(name=params.unit)
        product_group = None
        if params.group and params.group.strip():
            product_group, _ = ProductGroup.objects.get_or_create(name=params.group)

        return {
            "name": params.name,
            "type": product_type,
            "group": product_group,
            "unit_of_measure": unit_of_measure,
            "unit_weight": Decimal(str(params.unit_weight or 0)),
            "currency": params.currency or settings_service.get_base_currency(),
            "purchase_price": Decimal(str(params.purchase_price or 0)),
            "base_price": Decimal(str(params.base_price or 0)),
            "no_discount": params.no_discount,
            "disallow_unpacking": params.disallow_unpacking,
            "customs_declaration_group": params.customs_declaration_group,
            "norm": StockProductsService._resolve_norm(
                params.norm_type, params.norm_code
            ),
            "attributes": params.attributes,
        }

    @staticmethod
    def create_type(params: ProductTypeCreateOrUpdateSchema) -> ProductType:
        product_type, _ = ProductType.objects.get_or_create(
            name=params.name,
            defaults={
                "non_physical": params.non_physical,
                "tax_rate": Decimal(str(params.tax_rate)),
                "analytical_account": _blank_to_none(params.analytical_account),
            },
        )
        return product_type

    @staticmethod
    def update_type(
        type_name: str, params: ProductTypeCreateOrUpdateSchema
    ) -> ProductType:
        product_type = ProductType.objects.get(name=type_name)
        product_type.name = params.name
        product_type.non_physical = params.non_physical
        product_type.tax_rate = Decimal(str(params.tax_rate))
        product_type.analytical_account = _blank_to_none(params.analytical_account)
        product_type.save()
        return product_type

    @staticmethod
    @transaction.atomic
    def create_product(params: ProductCreateOrUpdateSchema):
        defaults = StockProductsService._build_product_defaults(params)
        product = StockProduct.objects.create(code=params.code, **defaults)
        audit_service.add_entry(
            product,
            action=AuditAction.CREATE,
            reason=AuditMessages.PRODUCT_CREATED.CS,
        )
        return get_product_by_code(product.code)

    @staticmethod
    def _audit_product_update(product: StockProduct, previous, current) -> None:
        changes: dict[str, dict[str, str]] = {}
        prev_dump = previous.model_dump()
        curr_dump = current.model_dump()
        for key, old_value in prev_dump.items():
            if key in (
                "created",
                "changed",
                "barcodes",
                "primary_barcode",
                "dynamic_prices",
            ):
                continue
            if old_value != curr_dump.get(key):
                changes[key] = {
                    "old": str(old_value),
                    "new": str(curr_dump.get(key)),
                }

        audit_service.add_entry(
            product,
            action=AuditAction.UPDATE,
            reason=AuditMessages.PRODUCT_UPDATED.CS,
            changes=changes,
        )

    @staticmethod
    @transaction.atomic
    def update_product(product_code: str, params: ProductCreateOrUpdateSchema):
        product = StockProduct.objects.get(code=product_code)
        previous = get_product_by_code(product_code)

        product.code = params.code
        defaults = StockProductsService._build_product_defaults(params)
        for field, value in defaults.items():
            setattr(product, field, value)
        product.save()

        current = get_product_by_code(product.code)
        StockProductsService._audit_product_update(product, previous, current)
        return current

    @staticmethod
    @transaction.atomic
    def update_base_price(product_code: str, params: ProductBasePriceSchema):
        product = StockProduct.objects.get(code=product_code)
        previous = get_product_by_code(product_code)

        product.base_price = Decimal(str(params.base_price))
        product.save()

        current = get_product_by_code(product.code)
        StockProductsService._audit_product_update(product, previous, current)
        return current

    @staticmethod
    @transaction.atomic
    def update_customs_and_weight(
        product_code: str, params: ProductCustomsWeightSchema
    ):
        product = StockProduct.objects.get(code=product_code)
        previous = get_product_by_code(product_code)

        product.unit_weight = Decimal(str(params.unit_weight))
        product.customs_declaration_group = params.customs_declaration_group
        product.save()

        current = get_product_by_code(product.code)
        StockProductsService._audit_product_update(product, previous, current)
        return current

    @staticmethod
    @transaction.atomic
    def duplicate_product(product_code: str, params: ProductDuplicateSchema):
        if params.code == product_code:
            raise WarehouseGenericError(
                "Duplicated product code must be different from source product code"
            )

        StockProduct.objects.get(code=product_code)
        return StockProductsService.create_product(
            ProductCreateOrUpdateSchema(**params.model_dump())
        )

    @staticmethod
    def _validate_discount(discount_percent: Decimal) -> None:
        if discount_percent < 0 or discount_percent > 100:
            raise WarehouseGenericError("discount_percent must be between 0 and 100")

    @staticmethod
    def _validate_fixed_price(fixed_price: Decimal) -> None:
        if fixed_price < 0:
            raise WarehouseGenericError(
                "fixed_price must be greater than or equal to 0"
            )

    @staticmethod
    def _resolve_override_customer(customer_code: str | None) -> Customer:
        if not customer_code:
            raise WarehouseGenericError("customer_code is required")
        return Customer.objects.get(code=customer_code)

    @staticmethod
    @transaction.atomic
    def upsert_customer_price_override(
        product_code: str,
        params: CustomerPriceOverrideUpsertSchema,
    ) -> SellingPriceLookupSchema:
        product = StockProduct.objects.get(code=product_code)
        customer = StockProductsService._resolve_override_customer(params.customer_code)
        fixed_price = Decimal(str(params.fixed_price))
        StockProductsService._validate_fixed_price(fixed_price)

        StockProductPrice.objects.update_or_create(
            product=product,
            customer=customer,
            min_amount=None,
            defaults={"fixed_price": fixed_price},
        )

        return StockProductsService.get_selling_price_lookup(
            product_code=product_code,
            customer_code=customer.code,
        )

    @staticmethod
    @transaction.atomic
    def add_dynamic_price(
        product_code: str,
        params: DynamicProductPriceCreateSchema,
    ):
        product = StockProduct.objects.get(code=product_code)
        fixed_price = Decimal(str(params.fixed_price))
        StockProductsService._validate_fixed_price(fixed_price)
        customer = StockProductsService._resolve_override_customer(params.customer_code)

        try:
            StockProductPrice.objects.create(
                product=product,
                fixed_price=fixed_price,
                customer=customer,
            )
        except IntegrityError as exc:
            raise WarehouseGenericError(str(exc))

        return get_product_by_code(product_code)

    @staticmethod
    @transaction.atomic
    def update_dynamic_price(
        product_code: str,
        price_id: int,
        params: DynamicProductPriceUpdateSchema,
    ):
        price = StockProductPrice.objects.select_related("product").get(
            pk=price_id,
            product__code=product_code,
        )

        next_fixed_price = Decimal(
            str(
                params.fixed_price
                if params.fixed_price is not None
                else price.fixed_price
            )
        )
        StockProductsService._validate_fixed_price(next_fixed_price)

        customer = (
            StockProductsService._resolve_override_customer(params.customer_code)
            if params.customer_code
            else price.customer
        )

        try:
            price.fixed_price = next_fixed_price
            price.customer = customer
            price.save()
        except IntegrityError as exc:
            raise WarehouseGenericError(str(exc))

        return get_product_by_code(product_code)

    @staticmethod
    @transaction.atomic
    def delete_dynamic_price(product_code: str, price_id: int):
        price = StockProductPrice.objects.select_related("product").get(
            pk=price_id,
            product__code=product_code,
        )
        price.delete()
        return get_product_by_code(product_code)

    @staticmethod
    def list_discount_groups() -> list[PriceGroup]:
        return list(PriceGroup.objects.order_by("code"))

    @staticmethod
    @transaction.atomic
    def create_discount_group(
        group_code: str,
        name: str,
        discount_percent: float,
        is_active: bool,
    ) -> PriceGroup:
        if not group_code or not group_code.strip():
            raise WarehouseGenericError("group_code is required")

        percent = Decimal(str(discount_percent))
        StockProductsService._validate_discount(percent)

        return PriceGroup.objects.create(
            code=group_code.strip(),
            name=name,
            discount_percent=percent,
            is_active=is_active,
        )

    @staticmethod
    @transaction.atomic
    def update_discount_group(
        group_code: str,
        name: str | None = None,
        discount_percent: float | None = None,
        is_active: bool | None = None,
    ) -> PriceGroup:
        group = PriceGroup.objects.get(code=group_code)

        if name is not None:
            group.name = name
        if discount_percent is not None:
            percent = Decimal(str(discount_percent))
            StockProductsService._validate_discount(percent)
            group.discount_percent = percent
        if is_active is not None:
            group.is_active = is_active

        group.save()
        return group

    @staticmethod
    @transaction.atomic
    def delete_discount_group(group_code: str) -> None:
        PriceGroup.objects.get(code=group_code).delete()

    @staticmethod
    def add_barcode(product_code: str, params: ProductBarcodeCreateSchema):
        product = StockProduct.objects.get(code=product_code)

        try:
            product.attach_barcode(
                code=params.code,
                barcode_type=BarcodeType(params.barcode_type),
                is_primary=params.is_primary,
            )
        except ValueError as exc:
            raise WarehouseGenericError(str(exc))

        return get_product_by_code(product_code)

    @staticmethod
    @transaction.atomic
    def update_barcode(
        product_code: str,
        barcode_id: int,
        params: ProductBarcodeUpdateSchema,
    ):
        product = StockProduct.objects.get(code=product_code)
        barcode = Barcode.objects.get(pk=barcode_id, object_id=product.pk)

        if params.code is not None and params.code != barcode.code:
            if Barcode.objects.filter(code=params.code).exists():
                raise WarehouseGenericError(f"Barcode {params.code} already exists")
            barcode.code = params.code

        if params.barcode_type is not None:
            barcode.barcode_type = BarcodeType(params.barcode_type)

        if params.is_primary is not None and params.is_primary:
            from django.contrib.contenttypes.models import ContentType

            ct = ContentType.objects.get_for_model(product)
            Barcode.objects.filter(
                content_type=ct, object_id=product.pk, is_primary=True
            ).update(is_primary=False)
            barcode.is_primary = True
        elif params.is_primary is not None:
            barcode.is_primary = False

        barcode.save()
        return get_product_by_code(product_code)

    @staticmethod
    @transaction.atomic
    def delete_barcode(product_code: str, barcode_id: int):
        product = StockProduct.objects.get(code=product_code)
        barcode = Barcode.objects.get(pk=barcode_id, object_id=product.pk)
        barcode.delete()
        return get_product_by_code(product_code)

    @staticmethod
    @transaction.atomic
    def set_primary_barcode(product_code: str, barcode_id: int):
        product = StockProduct.objects.get(code=product_code)
        barcode = Barcode.objects.get(pk=barcode_id, object_id=product.pk)

        from django.contrib.contenttypes.models import ContentType

        ct = ContentType.objects.get_for_model(product)
        Barcode.objects.filter(
            content_type=ct, object_id=product.pk, is_primary=True
        ).update(is_primary=False)

        barcode.is_primary = True
        barcode.save()
        return get_product_by_code(product_code)


stock_product_service = StockProductsService()
