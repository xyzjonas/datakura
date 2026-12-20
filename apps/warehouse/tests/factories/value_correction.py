from decimal import Decimal

import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.value_correction import (
    WarehouseValueCorrection,
    WarehouseValueCorrectionLine,
)


class WarehouseValueCorrectionFactory(DjangoModelFactory[WarehouseValueCorrection]):
    class Meta:
        model = WarehouseValueCorrection

    currency = "CZK"
    target_value = Decimal("800.00")


class WarehouseValueCorrectionLineFactory(
    DjangoModelFactory[WarehouseValueCorrectionLine]
):
    class Meta:
        model = WarehouseValueCorrectionLine

    correction = factory.SubFactory(WarehouseValueCorrectionFactory)
    product_code = factory.Sequence(lambda n: f"PRD-{n:05d}")
    product_name = factory.Sequence(lambda n: f"Product {n}")
    currency = "CZK"
    amount = Decimal("1.0000")
    old_price = Decimal("10.00")
    new_price = Decimal("8.00")
