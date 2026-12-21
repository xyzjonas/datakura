from decimal import Decimal

import pytest
from django.db.models import ProtectedError

from apps.warehouse.models.warehouse import (
    InventorySnapshotLine,
    Warehouse,
    WarehouseLocation,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.snapshot import InventorySnapshotFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)


@pytest.mark.parametrize("location_count", [0, 1, 3])
def test_delete_warehouse_with_empty_locations_cascades(db, location_count):
    warehouse = WarehouseFactory()
    other = WarehouseFactory()
    other_location = WarehouseLocationFactory(warehouse=other)
    for _ in range(location_count):
        WarehouseLocationFactory(warehouse=warehouse)

    warehouse.delete()

    assert not Warehouse.objects.filter(pk=warehouse.pk).exists()
    assert not WarehouseLocation.objects.filter(warehouse_id=warehouse.pk).exists()
    assert WarehouseLocation.objects.filter(pk=other_location.pk).exists()


@pytest.mark.parametrize("empty_locations", [0, 2])
def test_delete_warehouse_blocked_by_item_in_location(db, empty_locations):
    warehouse = WarehouseFactory()
    for _ in range(empty_locations):
        WarehouseLocationFactory(warehouse=warehouse)
    busy = WarehouseLocationFactory(warehouse=warehouse)
    WarehouseItemFactory(location=busy, amount=5)

    with pytest.raises(ProtectedError):
        warehouse.delete()

    assert Warehouse.objects.filter(pk=warehouse.pk).exists()
    assert warehouse.locations.count() == empty_locations + 1


def test_delete_warehouse_blocked_by_snapshot_line(db):
    warehouse = WarehouseFactory()
    location = WarehouseLocationFactory(warehouse=warehouse)
    InventorySnapshotLine.objects.create(
        snapshot=InventorySnapshotFactory(),
        warehouse_item_id_at_snapshot=1,
        stock_product=StockProductFactory(),
        product_code="P",
        product_name="Product",
        location=location,
        location_code=location.code,
        quantity=Decimal("1"),
        unit_of_measure="ks",
        tracking_level="FUNGIBLE",
        purchase_unit_price=Decimal("1"),
        purchase_line_value=Decimal("1"),
    )

    with pytest.raises(ProtectedError):
        warehouse.delete()

    assert WarehouseLocation.objects.filter(pk=location.pk).exists()


def test_delete_warehouse_nulls_inbound_pickup_location(db):
    warehouse = WarehouseFactory()
    location = WarehouseLocationFactory(warehouse=warehouse)
    order = InboundWarehouseOrderFactory(pickup_location=location)

    warehouse.delete()

    order.refresh_from_db()
    assert order.pickup_location is None
