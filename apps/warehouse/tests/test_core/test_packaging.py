from decimal import Decimal
from typing import cast

import pytest

from apps.warehouse.core.amounts import quantize_amount
from apps.warehouse.core.packaging import get_package_amount_in_product_uom
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.product import StockProduct
from apps.warehouse.tests.factories.packaging import PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.units import UnitOfMeasureFactory


def test_get_package_amount_in_product_uom(db):
    each = UnitOfMeasureFactory(name="Each", amount_of_base_uom=1)
    hundred = UnitOfMeasureFactory(name="100", amount_of_base_uom=100, base_uom=each)
    package_type = PackageType(name="BOX500", amount=500, unit_of_measure=each)
    product = cast(StockProduct, StockProductFactory(unit_of_measure=hundred))

    assert get_package_amount_in_product_uom(package_type, product) == 5

    dozen = UnitOfMeasureFactory(name="dozen", amount_of_base_uom=12, base_uom=each)
    egg = StockProduct(name="egg", unit_of_measure=each)
    egg_box = PackageType(name="12 Eggs box", amount=1, unit_of_measure=dozen)

    assert get_package_amount_in_product_uom(egg_box, egg) == 12


@pytest.mark.parametrize(
    "value, expected",
    [
        (0.1400000000000007, Decimal("0.1400")),
        (0.00000000000006, Decimal("0")),
        (Decimal("0.00005"), Decimal("0.0001")),
        (Decimal("0.00004"), Decimal("0")),
        (0.15, Decimal("0.1500")),
        (1, Decimal("1.0000")),
    ],
)
def test_quantize_amount(value, expected):
    assert quantize_amount(value) == expected


@pytest.mark.parametrize(
    "package_amount, product_uom_amount, package_uom_amount, expected",
    [
        # package in "each", product in 100 pcs
        (Decimal("15"), 100, 1, Decimal("0.15")),
        (Decimal("30"), 100, 1, Decimal("0.3")),
        (Decimal("10"), 3, 1, Decimal("3.3333")),  # 1/3 style, quantized
        (Decimal("0"), 100, 1, Decimal("0")),
        # package in 100 pcs, product in each
        (Decimal("0.15"), 1, 100, Decimal("15")),
        (Decimal("0.1"), 1, 3, Decimal("0.3")),
    ],
)
def test_package_amount_is_exact_decimal(
    db, package_amount, product_uom_amount, package_uom_amount, expected
):
    each = UnitOfMeasureFactory(name="KS", amount_of_base_uom=1)
    big = UnitOfMeasureFactory(
        name="BIG",
        amount_of_base_uom=max(product_uom_amount, package_uom_amount),
        base_uom=each,
    )
    if product_uom_amount > package_uom_amount:
        product_uom, package_uom = big, each
    else:
        product_uom, package_uom = each, big
    big.amount_of_base_uom = max(product_uom_amount, package_uom_amount)
    big.save()
    package_type = PackageTypeFactory(
        name="PKG", amount=package_amount, unit_of_measure=package_uom
    )
    product = cast(StockProduct, StockProductFactory(unit_of_measure=product_uom))

    result = get_package_amount_in_product_uom(package_type, product)

    assert isinstance(result, Decimal)
    assert result == expected


def test_package_amount_none_for_incompatible_uoms(db):
    package_type = PackageTypeFactory(
        name="PKG", amount=5, unit_of_measure=UnitOfMeasureFactory(name="M")
    )
    product = cast(
        StockProduct,
        StockProductFactory(unit_of_measure=UnitOfMeasureFactory(name="g")),
    )

    assert get_package_amount_in_product_uom(package_type, product) is None
