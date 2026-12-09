from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.packaging import routes as packaging_routes
from apps.warehouse.core.exceptions import ApiBaseException
from apps.warehouse.tests.factories.packaging import PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.units import UnitOfMeasureFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderItemFactory,
    WarehouseLocationFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(packaging_routes)


def _setup(package_amount: str):
    each = UnitOfMeasureFactory(name="KS", amount_of_base_uom=1)
    hundred = UnitOfMeasureFactory(name="100KS", amount_of_base_uom=100, base_uom=each)
    product = StockProductFactory(unit_of_measure=hundred)
    package = PackageTypeFactory(
        name="PKG", amount=Decimal(package_amount), unit_of_measure=each
    )
    order_item = InboundWarehouseOrderItemFactory(
        stock_product=product,
        warehouse_order__pickup_location=WarehouseLocationFactory(),
    )
    return product, package, order_item


def _preview(client, product, package, order_item, amount):
    return client.post(
        "/preview-package",
        json={
            "order_item_id": order_item.pk,
            "product_code": product.code,
            "package_name": package.name,
            "amount": amount,
        },
    )


@pytest.mark.parametrize(
    "package_amount, amount, expected_count, expected_item_amount",
    [
        ("15", 0.3, 2, 0.15),  # the reported case: 30 pcs = 0.3 x 100pcs, 15 pcs boxes
        ("10", 0.3, 3, 0.1),
        ("30", 0.3, 1, 0.3),
        ("15", 0.45, 3, 0.15),
        ("15", 0.30000000000000004, 2, 0.15),  # float noise on input
    ],
)
def test_preview_package_splits_without_float_dust(
    db, client, package_amount, amount, expected_count, expected_item_amount
):
    product, package, order_item = _setup(package_amount)

    res = _preview(client, product, package, order_item, amount)

    assert res.status_code == 200
    items = res.json()["data"]
    assert [i["amount"] for i in items] == [expected_item_amount] * expected_count


@pytest.mark.parametrize(
    "package_amount, amount",
    [
        ("15", 0.2),  # doesn't fit
        ("15", 0.1),
        ("10", 0.35),
    ],
)
def test_preview_package_rejects_non_fitting_amount(db, client, package_amount, amount):
    product, package, order_item = _setup(package_amount)

    with pytest.raises(ApiBaseException, match="doesn't fit evenly"):
        _preview(client, product, package, order_item, amount)
