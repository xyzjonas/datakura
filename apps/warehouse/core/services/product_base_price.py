"""Bulk recalculation of product base prices from the purchase prices"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.schemas.product_base_price import (
    ProductBasePriceErrorSchema,
    ProductBasePriceExampleSchema,
    ProductBasePricePreviewSchema,
    ProductBasePriceRecalculationSchema,
    ProductBasePriceResultSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.core.services.products import StockProductsService
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.product import StockProduct

CENT = Decimal("0.01")
MAX_PRICE = Decimal("99999999.99")  # Decimal(10, 2)


def round_price(value: Decimal) -> Decimal:
    """Cents, half up (the frontend `suggestSellingPrice` rounds the same way)"""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def suggested_base_price(purchase_price: Decimal, coefficient: Decimal) -> Decimal:
    return round_price(purchase_price * coefficient)


class ProductBasePriceRecalculationService:
    @staticmethod
    def resolve_coefficient(params: ProductBasePriceRecalculationSchema) -> Decimal:
        if params.coefficient is not None:
            return Decimal(str(params.coefficient))
        configured = settings_service.get_settings().selling_price_coefficient
        if not configured or configured <= 0:
            raise WarehouseGenericError("Selling price coefficient is not configured")
        return Decimal(configured)

    @staticmethod
    def _products(params: ProductBasePriceRecalculationSchema):
        matching = StockProductsService.filtered(
            params.search_term, params.product_type, params.product_group
        )
        # plain queryset: the list one prefetches barcodes / prices we do not need
        return StockProduct.objects.filter(
            pk__in=matching.order_by().values("pk")
        ).order_by("code")

    def preview(
        self, params: ProductBasePriceRecalculationSchema
    ) -> ProductBasePricePreviewSchema:
        coefficient = self.resolve_coefficient(params)
        products = self._products(params)
        example = None
        sample = products.filter(purchase_price__gt=0).first()
        if sample is not None:
            example = ProductBasePriceExampleSchema(
                code=sample.code,
                name=sample.name,
                purchase_price=float(sample.purchase_price),
                old_base_price=float(sample.base_price),
                new_base_price=float(
                    suggested_base_price(sample.purchase_price, coefficient)
                ),
            )
        return ProductBasePricePreviewSchema(
            count=products.count(), coefficient=float(coefficient), example=example
        )

    def run(
        self,
        params: ProductBasePriceRecalculationSchema,
        progress: ImportProgress | None = None,
    ) -> ProductBasePriceResultSchema:
        progress = progress or ImportProgress()
        coefficient = self.resolve_coefficient(params)
        codes = list(self._products(params).values_list("code", flat=True))
        result = ProductBasePriceResultSchema(
            updated=0, unchanged=0, skipped=0, failed=0, errors=[]
        )
        progress.begin_stage("products", 1.0)
        progress.set_total(len(codes))
        for code in codes:
            try:
                outcome = self._recalculate(code, coefficient)
                setattr(result, outcome, getattr(result, outcome) + 1)
            except Exception as exc:
                result.failed += 1
                result.errors.append(
                    ProductBasePriceErrorSchema(
                        code=code, message=str(exc) or type(exc).__name__
                    )
                )
            progress.advance()
        progress.end_stage()
        progress.finish()
        return result

    @staticmethod
    @transaction.atomic
    def _recalculate(code: str, coefficient: Decimal) -> str:
        """Returns the outcome: updated / unchanged / skipped"""
        product = StockProduct.objects.select_for_update().filter(code=code).first()
        if product is None or product.purchase_price <= 0:
            return "skipped"
        new_price = suggested_base_price(product.purchase_price, coefficient)
        if new_price > MAX_PRICE:
            raise ValueError(f"Base price {new_price} exceeds the maximum {MAX_PRICE}")
        old_price = product.base_price
        if new_price == old_price:
            return "unchanged"
        product.base_price = new_price
        product.save()
        audit_service.add_entry(
            product,
            action=AuditAction.UPDATE,
            reason=AuditMessages.PRODUCT_UPDATED.CS,
            changes={
                "base_price": {
                    "old": str(float(old_price)),
                    "new": str(float(new_price)),
                }
            },
        )
        return "updated"


product_base_price_service = ProductBasePriceRecalculationService()
