import pytest

from apps.warehouse.core.services.data_import.progress import (
    ImportProgress,
    ProgressSnapshot,
)
from apps.warehouse.core.services.warehouse_purge import warehouse_purge_service
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.warehouse import (
    Batch,
    InventorySnapshotLine,
    OutboundWarehouseOrderItem,
    Warehouse,
    WarehouseItem,
    WarehouseLocation,
    WarehouseMovement,
)
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.packaging import BatchFactory
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    WarehouseFactory,
    WarehouseOrderOutFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseMovementFactory,
)

pytestmark = pytest.mark.django_db


def stock(warehouse: Warehouse, count: int = 1, **kwargs) -> list[WarehouseItem]:
    location = WarehouseLocationFactory(warehouse=warehouse)
    return [WarehouseItemFactory.it(location=location, **kwargs) for _ in range(count)]


def outbound_row(**kwargs) -> OutboundWarehouseOrderItem:
    order = OutboundOrderFactory()
    source = OutboundOrderItemFactory(
        order=order, desired_batch=kwargs.get("desired_batch")
    )
    return OutboundWarehouseOrderItemFactory.it(
        warehouse_order=WarehouseOrderOutFactory(order=order),
        source_order_item=source,
        **kwargs,
    )


@pytest.mark.parametrize("count", [0, 1, 7])
@pytest.mark.parametrize("chunk_size", [1, 3, 5000])
def test_purges_items_and_their_movements(count, chunk_size):
    warehouse = WarehouseFactory()
    items = stock(warehouse, count)
    for item in items:
        WarehouseMovementFactory(item=item, location_to=item.location)

    result = warehouse_purge_service.run(warehouse.pk, chunk_size=chunk_size)

    assert result.items_deleted == count
    assert result.movements_deleted == count
    assert not WarehouseItem.objects.exists()
    assert not WarehouseMovement.objects.exists()


def test_other_warehouses_locations_and_movements_stay():
    target, other = WarehouseFactory(), WarehouseFactory()
    stock(target, 2)
    (kept,) = stock(other)
    WarehouseMovementFactory(
        item=kept, location_from=kept.location, location_to=kept.location
    )

    warehouse_purge_service.run(target.pk)

    assert list(WarehouseItem.objects.all()) == [kept]
    assert WarehouseMovement.objects.count() == 1
    assert target.locations.count() == 1
    assert WarehouseLocation.objects.filter(warehouse=other).exists()


def test_item_less_movements_of_the_warehouse_are_deleted():
    warehouse = WarehouseFactory()
    location = WarehouseLocationFactory(warehouse=warehouse)
    WarehouseMovementFactory(item=None, location_to=location)

    result = warehouse_purge_service.run(warehouse.pk)

    assert result.movements_deleted == 1
    assert not WarehouseMovement.objects.exists()


def test_orphaned_batches_are_deleted_shared_ones_stay():
    target, other = WarehouseFactory(), WarehouseFactory()
    own, shared, required = BatchFactory(), BatchFactory(), BatchFactory()
    stock(target, 1, batch=own)
    stock(target, 1, batch=shared)
    stock(other, 1, batch=shared)
    stock(target, 1, batch=required)
    outbound_row(desired_batch=required)

    result = warehouse_purge_service.run(target.pk)

    assert result.batches_deleted == 1
    assert set(Batch.objects.all()) == {shared, required}


def test_order_rows_and_snapshot_lines_survive_with_null_links():
    from apps.warehouse.tests.factories.snapshot import InventorySnapshotFactory

    warehouse = WarehouseFactory()
    (item,) = stock(warehouse)
    row = outbound_row(warehouse_item=item)
    row.reserved_item = item
    row.save()
    snapshot = InventorySnapshotFactory()
    line = InventorySnapshotLine.objects.create(
        snapshot=snapshot,
        warehouse_item=item,
        warehouse_item_id_at_snapshot=item.pk,
        stock_product=item.stock_product,
        product_code="X",
        product_name="X",
        location=item.location,
        location_code="L",
        quantity=1,
        unit_of_measure="ks",
        tracking_level="FUNGIBLE",
        purchase_unit_price=1,
        purchase_line_value=1,
    )

    warehouse_purge_service.run(warehouse.pk)

    row = OutboundWarehouseOrderItem.objects.get(pk=row.pk)
    assert row.warehouse_item is None and row.reserved_item is None
    line.refresh_from_db()
    assert line.warehouse_item is None


def test_audit_entry_is_written_once():
    warehouse = WarehouseFactory()
    stock(warehouse, 2)
    user = UserFactory(superuser=True)

    warehouse_purge_service.run(warehouse.pk, user.pk)

    (log,) = AuditLog.objects.all()
    assert log.user == user
    assert log.object_id == warehouse.pk
    assert log.changes["items_deleted"] == 2


def test_progress_reaches_100():
    warehouse = WarehouseFactory()
    stock(warehouse, 4)
    snapshots: list[ProgressSnapshot] = []
    progress = ImportProgress(snapshots.append)

    warehouse_purge_service.run(warehouse.pk, progress=progress, chunk_size=2)

    assert snapshots[-1].percent == 100
    assert snapshots[-1].phase == "done"
    assert [s.percent for s in snapshots] == sorted(s.percent for s in snapshots)
