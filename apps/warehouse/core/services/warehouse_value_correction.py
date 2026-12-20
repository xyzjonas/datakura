"""
Hard correction of the total warehouse value: the purchase prices of all stocked
products are rescaled by one uniform factor so that the stock value hits the target.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.schemas.warehouse_value_correction import (
    WarehouseValueCorrectionPreviewSchema,
    WarehouseValueCorrectionProductSchema,
    WarehouseValueCorrectionResultSchema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.data_import.progress import ImportProgress
from apps.warehouse.core.services.exchange_rates import exchange_rates_service
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.value_correction import (
    ValueCorrectionStatus,
    WarehouseValueCorrection,
    WarehouseValueCorrectionLine,
)
from apps.warehouse.models.warehouse import WarehouseItem

CENT = Decimal("0.01")
MAX_PRICE = Decimal("99999999.99")  # Decimal(10, 2)
FACTOR_SCALE = Decimal("0.000000000001")
PREVIEW_LIMIT = 200
# a correction running longer is considered dead (the task time limit is 1h)
RUNNING_TIMEOUT = timedelta(hours=1)

SKIP_TOO_LOW = "Price would round below 0.01"
SKIP_TOO_HIGH = "Price would exceed the maximum"


@dataclass
class _StockRow:
    product_id: int
    code: str
    name: str
    currency: str
    rate: Decimal
    amount: Decimal
    price: Decimal

    @property
    def value(self) -> Decimal:
        return self.amount * self.price * self.rate


@dataclass
class _PlannedLine:
    row: _StockRow
    new_price: Decimal
    skipped_reason: str | None = None


@dataclass
class _Plan:
    currency: str
    current: Decimal
    target: Decimal
    factor: Decimal
    lines: list[_PlannedLine]

    @property
    def expected_value(self) -> Decimal:
        total = Decimal("0")
        for line in self.lines:
            price = line.row.price if line.skipped_reason else line.new_price
            total += line.row.amount * price * line.row.rate
        return round_money(total)


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def scale_price(price: Decimal, factor: Decimal) -> tuple[Decimal, str | None]:
    """New price and the reason it can not be applied (if any)"""
    new_price = round_money(price * factor)
    if new_price < CENT:
        return price, SKIP_TOO_LOW
    if new_price > MAX_PRICE:
        return price, SKIP_TOO_HIGH
    return new_price, None


class WarehouseValueCorrectionService:
    @staticmethod
    def _stock_rows(base_currency: str) -> list[_StockRow]:
        """Priced products physically in stock, with the stocked amount"""
        grouped = (
            WarehouseItem.physical_stock.filter(stock_product__purchase_price__gt=0)
            .order_by()
            .values(
                "stock_product_id",
                "stock_product__code",
                "stock_product__name",
                "stock_product__currency",
                "stock_product__purchase_price",
            )
            .annotate(total=Sum("amount"))
            .filter(total__gt=0)
            .order_by("stock_product__code")
        )
        rates: dict[str, Decimal] = {}
        rows = []
        for entry in grouped:
            currency = entry["stock_product__currency"]
            if currency not in rates:
                rates[currency] = exchange_rates_service.get_rate(
                    currency, base_currency
                )
            rows.append(
                _StockRow(
                    product_id=entry["stock_product_id"],
                    code=entry["stock_product__code"],
                    name=entry["stock_product__name"],
                    currency=currency,
                    rate=rates[currency],
                    amount=entry["total"],
                    price=entry["stock_product__purchase_price"],
                )
            )
        return rows

    @classmethod
    def current_value(cls, base_currency: str) -> Decimal:
        return round_money(sum((r.value for r in cls._stock_rows(base_currency)), 0))  # type: ignore[arg-type]

    @classmethod
    def _plan(cls, target: Decimal) -> _Plan:
        if target < 0:
            raise WarehouseGenericError("Target value must not be negative")
        currency = settings_service.get_base_currency()
        rows = cls._stock_rows(currency)
        current = sum((r.value for r in rows), Decimal("0"))
        if current <= 0:
            raise WarehouseGenericError(
                "The warehouse has no value to correct (nothing in stock or no prices)"
            )
        factor = (target / current).quantize(FACTOR_SCALE, rounding=ROUND_HALF_UP)
        lines = []
        for row in rows:
            new_price, reason = scale_price(row.price, factor)
            lines.append(_PlannedLine(row, new_price, reason))
        return _Plan(currency, round_money(current), target, factor, lines)

    @classmethod
    def preview(cls, target: Decimal) -> WarehouseValueCorrectionPreviewSchema:
        plan = cls._plan(target)
        expected = plan.expected_value
        biggest = sorted(plan.lines, key=lambda line: line.row.value, reverse=True)
        return WarehouseValueCorrectionPreviewSchema(
            currency=plan.currency,
            current_value=plan.current,
            target_value=plan.target,
            factor=plan.factor,
            expected_value=expected,
            expected_residual=expected - plan.target,
            affected_count=len(plan.lines),
            skipped_count=sum(1 for line in plan.lines if line.skipped_reason),
            products=[
                WarehouseValueCorrectionProductSchema(
                    product_id=line.row.product_id,
                    code=line.row.code,
                    name=line.row.name,
                    currency=line.row.currency,
                    amount=line.row.amount,
                    old_price=line.row.price,
                    new_price=line.new_price,
                    skipped_reason=line.skipped_reason,
                )
                for line in biggest[:PREVIEW_LIMIT]
            ],
        )

    @staticmethod
    def create_record(target: Decimal, user: User | None) -> WarehouseValueCorrection:
        """Registers a new running correction, only one may run at a time"""
        with transaction.atomic():
            running = WarehouseValueCorrection.objects.select_for_update().filter(
                status=ValueCorrectionStatus.RUNNING,
                created__gte=timezone.now() - RUNNING_TIMEOUT,
            )
            if running.exists():
                raise WarehouseGenericError(
                    "Another warehouse value correction is already running"
                )
            return WarehouseValueCorrection.objects.create(
                user=user,
                currency=settings_service.get_base_currency(),
                target_value=target,
            )

    def run(
        self,
        correction_id: int,
        progress: ImportProgress | None = None,
    ) -> WarehouseValueCorrectionResultSchema:
        progress = progress or ImportProgress()
        correction = WarehouseValueCorrection.objects.get(pk=correction_id)
        try:
            return self._run(correction, progress)
        except Exception as exc:
            correction.status = ValueCorrectionStatus.FAILED
            correction.error = str(exc) or type(exc).__name__
            correction.save(update_fields=["status", "error", "changed"])
            raise

    def _run(
        self, correction: WarehouseValueCorrection, progress: ImportProgress
    ) -> WarehouseValueCorrectionResultSchema:
        plan = self._plan(correction.target_value)
        correction.currency = plan.currency
        correction.value_before = plan.current
        correction.factor = plan.factor
        correction.save(update_fields=["currency", "value_before", "factor", "changed"])

        updated = skipped = failed = 0
        progress.begin_stage("products", 1.0)
        progress.set_total(len(plan.lines))
        for line in plan.lines:
            try:
                outcome = self._apply(correction, line, plan.factor)
            except Exception as exc:
                outcome = "failed"
                self._record_line(
                    correction, line.row, line.row.price, str(exc) or type(exc).__name__
                )
            if outcome == "updated":
                updated += 1
            elif outcome == "skipped":
                skipped += 1
            else:
                failed += 1
            progress.advance()
        progress.end_stage()

        correction.value_after = self.current_value(plan.currency)
        correction.residual = correction.value_after - correction.target_value
        correction.status = ValueCorrectionStatus.SUCCEEDED
        correction.save(update_fields=["value_after", "residual", "status", "changed"])
        progress.finish()
        return WarehouseValueCorrectionResultSchema(
            correction_id=correction.pk,
            currency=correction.currency,
            value_before=plan.current,
            target_value=correction.target_value,
            value_after=correction.value_after,
            factor=plan.factor,
            residual=correction.residual,
            updated=updated,
            skipped=skipped,
            failed=failed,
        )

    @staticmethod
    def _record_line(
        correction: WarehouseValueCorrection,
        row: _StockRow,
        new_price: Decimal,
        skipped_reason: str = "",
    ) -> None:
        WarehouseValueCorrectionLine.objects.create(
            correction=correction,
            product_id=row.product_id,
            product_code=row.code,
            product_name=row.name,
            currency=row.currency,
            amount=row.amount,
            old_price=row.price,
            new_price=new_price,
            skipped_reason=skipped_reason[:255],
        )

    @classmethod
    @transaction.atomic
    def _apply(
        cls, correction: WarehouseValueCorrection, line: _PlannedLine, factor: Decimal
    ) -> str:
        """Returns the outcome: updated / skipped"""
        row = line.row
        product = StockProduct.objects.select_for_update().get(pk=row.product_id)
        # the price may have been edited since the plan was made: scale the current one
        old_price = product.purchase_price
        new_price, reason = scale_price(old_price, factor)
        if reason or new_price == old_price:
            cls._record_line(
                correction,
                _StockRow(**{**row.__dict__, "price": old_price}),
                old_price,
                reason or "Price unchanged",
            )
            return "skipped"
        product.purchase_price = new_price
        product.save()
        cls._record_line(
            correction, _StockRow(**{**row.__dict__, "price": old_price}), new_price
        )
        audit_service.add_entry(
            product,
            action=AuditAction.UPDATE,
            user=correction.user,
            reason=AuditMessages.PRODUCT_PRICE_CORRECTED.CS,
            changes={
                "purchase_price": {
                    "old": str(float(old_price)),
                    "new": str(float(new_price)),
                }
            },
        )
        return "updated"


warehouse_value_correction_service = WarehouseValueCorrectionService()
