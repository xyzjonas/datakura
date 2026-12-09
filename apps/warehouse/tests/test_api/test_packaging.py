from typing import cast

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.packaging import routes
from apps.warehouse.core.exceptions import ApiBaseException, ErrorCode
from apps.warehouse.models.packaging import PackageType, UnitOfMeasure
from apps.warehouse.models.warehouse import Batch, TrackingLevel
from django.core.exceptions import ObjectDoesNotExist

from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.packaging import BatchFactory, PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    InboundWarehouseOrderItemFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def test_get_package_types_with_search(db, client) -> None:
    matching_unit = UnitOfMeasure.objects.create(name="kg", amount_of_base_uom=1000)
    PackageType.objects.create(
        name="BOX-KG",
        description="Heavy goods",
        unit_of_measure=matching_unit,
        amount=10,
    )
    PackageType.objects.create(name="PALLET", description="Bulk transport", amount=100)

    res = client.get("/?search_term=heavy")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    assert data[0]["name"] == "BOX-KG"
    assert data[0]["unit"] == "kg"


def test_create_package_type(db, client) -> None:
    UnitOfMeasure.objects.create(name="KS", amount_of_base_uom=1)

    res = client.post(
        "/",
        json={
            "name": "BOX-10",
            "description": "Ten pieces box",
            "amount": 10,
            "unit": "KS",
        },
    )

    assert res.status_code == 200
    assert res.json()["data"]["name"] == "BOX-10"
    assert res.json()["data"]["description"] == "Ten pieces box"
    assert res.json()["data"]["amount"] == 10.0
    assert res.json()["data"]["unit"] == "KS"


def test_update_package_type(db, client) -> None:
    old_unit = UnitOfMeasure.objects.create(name="KS", amount_of_base_uom=1)
    new_unit = UnitOfMeasure.objects.create(name="BAL", amount_of_base_uom=1)
    package_type = PackageType.objects.create(
        name="BOX-OLD",
        description="Old desc",
        amount=10,
        unit_of_measure=old_unit,
    )

    res = client.put(
        f"/{package_type.name}",
        json={
            "name": "BOX-NEW",
            "description": "New desc",
            "amount": 12,
            "unit": new_unit.name,
        },
    )

    assert res.status_code == 200
    package_type.refresh_from_db()
    assert package_type.name == "BOX-NEW"
    assert package_type.description == "New desc"
    assert float(package_type.amount) == 12
    assert package_type.unit_of_measure is not None
    assert package_type.unit_of_measure.name == "BAL"
    assert res.json()["data"]["name"] == "BOX-NEW"
    assert res.json()["data"]["unit"] == "BAL"


@pytest.mark.parametrize("amount", [0, 0.0001, 10])
def test_create_package_type_with_zero_or_positive_amount(db, client, amount) -> None:
    res = client.post("/", json={"name": "BARREL", "amount": amount})

    assert res.status_code == 200
    assert res.json()["data"]["amount"] == amount
    assert float(PackageType.objects.get(name="BARREL").amount) == amount


@pytest.mark.parametrize(("old_amount", "new_amount"), [(10, 0), (0, 10), (0, 0)])
def test_update_package_type_amount_zero_roundtrip(
    db, client, old_amount, new_amount
) -> None:
    package_type = cast(
        PackageType, PackageTypeFactory(name="BARREL", amount=old_amount)
    )

    res = client.put(
        f"/{package_type.name}", json={"name": "BARREL", "amount": new_amount}
    )

    assert res.status_code == 200
    package_type.refresh_from_db()
    assert float(package_type.amount) == new_amount
    assert res.json()["data"]["amount"] == new_amount


def test_delete_package_type(db, client) -> None:
    package_type = PackageTypeFactory()

    res = client.delete(f"/{package_type.name}")

    assert res.status_code == 200
    assert res.json()["success"] is True


def test_preview_serial_returns_one_item_per_amount(db, client) -> None:
    receiving_location = WarehouseLocationFactory()
    warehouse_order = InboundWarehouseOrderFactory.it(
        pickup_location=receiving_location,
    )
    order_item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        amount=10,
    )

    res = client.post(
        "/preview-serial",
        json={
            "order_item_id": order_item.pk,
            "product_code": order_item.stock_product.code,
            "amount": 4,
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 4
    for item in data:
        assert item["tracking_level"] == TrackingLevel.SERIALIZED_PIECE
        assert item["amount"] == 1.0
        assert item["package"] is None
        assert item["batch"] is None
        assert item["location"]["code"] == receiving_location.code
        assert item["product"]["code"] == order_item.stock_product.code
        assert item["primary_barcode"] is not None


@pytest.mark.parametrize("amount", [0, -2, 2.5])
def test_preview_serial_requires_positive_whole_amount(db, client, amount) -> None:
    receiving_location = WarehouseLocationFactory()
    warehouse_order = InboundWarehouseOrderFactory.it(
        pickup_location=receiving_location,
    )
    order_item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        amount=10,
    )

    with pytest.raises(ApiBaseException) as exc:
        client.post(
            "/preview-serial",
            json={
                "order_item_id": order_item.pk,
                "product_code": order_item.stock_product.code,
                "amount": amount,
            },
        )

    assert exc.value.code == ErrorCode.INVALID_CONVERSION


def test_create_batch_with_custom_barcode(db, client) -> None:
    res = client.post(
        "/batches",
        json={
            "barcode": "BATCH-2024-001",
            "description": "Fresh batch from 2024",
            "auto_generate_barcode": False,
        },
    )

    assert res.status_code == 200
    batch_data = res.json()["data"]
    assert batch_data["primary_barcode"]["code"] == "BATCH-2024-001"
    assert batch_data["description"] == "Fresh batch from 2024"
    assert batch_data["id"] is not None

    # Verify batch was created in DB
    batch = Batch.objects.get(id=batch_data["id"])
    assert batch.description == "Fresh batch from 2024"
    barcode = batch.get_primary_barcode()
    assert barcode is not None
    assert barcode.code == "BATCH-2024-001"


def test_create_batch_with_auto_generated_barcode(db, client) -> None:
    res = client.post(
        "/batches",
        json={
            "barcode": None,
            "description": "Auto-generated batch",
            "auto_generate_barcode": True,
        },
    )

    assert res.status_code == 200
    batch_data = res.json()["data"]
    assert batch_data["primary_barcode"] is not None
    assert batch_data["primary_barcode"]["code"].startswith("BAT")
    assert batch_data["description"] == "Auto-generated batch"


def test_get_batches_with_search(db, client) -> None:
    batch1 = Batch.objects.create(description="Fresh vegetables batch")
    batch1.attach_barcode("BATCH-VEG-001", is_primary=True)

    batch2 = Batch.objects.create(description="Frozen goods batch")
    batch2.attach_barcode("BATCH-FROZEN-001", is_primary=True)

    # Search by description
    res = client.get("/batches?search_term=vegetables")
    assert res.status_code == 200
    items = res.json()["data"]
    assert len(items) == 1
    assert items[0]["description"] == "Fresh vegetables batch"

    # Search by barcode
    res = client.get("/batches?search_term=FROZEN")
    assert res.status_code == 200
    items = res.json()["data"]
    assert len(items) == 1
    assert items[0]["primary_barcode"]["code"] == "BATCH-FROZEN-001"


def test_update_batch(db, client) -> None:
    batch = Batch.objects.create(description="Old description")
    batch.attach_barcode("OLD-BATCH-001")

    res = client.put(
        f"/batches/{batch.id}",
        json={
            "barcode": "NEW-BATCH-001",
            "description": "Updated description",
            "auto_generate_barcode": False,
        },
    )

    assert res.status_code == 200
    batch_data = res.json()["data"]
    assert batch_data["description"] == "Updated description"
    assert batch_data["primary_barcode"]["code"] == "NEW-BATCH-001"

    batch.refresh_from_db()
    assert batch.description == "Updated description"
    barcode = batch.get_primary_barcode()
    assert barcode is not None
    assert barcode.code == "NEW-BATCH-001"


def test_delete_batch(db, client) -> None:
    batch = Batch.objects.create(description="To be deleted")

    res = client.delete(f"/batches/{batch.pk}")

    assert res.status_code == 200
    assert res.json()["success"] is True
    assert not Batch.objects.filter(id=batch.pk).exists()


def test_batch_preview_returns_batch_tracking_item(db, client) -> None:
    """Bug #1: /preview-batch must return a BATCH-level item for a fungible order item."""
    pickup_location = WarehouseLocationFactory()
    order = InboundWarehouseOrderFactory(pickup_location=pickup_location)
    order_item = InboundWarehouseOrderItemFactory.it(warehouse_order=order, amount=7)

    batch = Batch.objects.create()
    batch_barcode_code = "API-BATCH-001"
    batch.attach_barcode(batch_barcode_code, is_primary=True)

    res = client.post(
        "/preview-batch",
        json={
            "order_item_id": order_item.pk,
            "product_code": order_item.stock_product.code,
            "amount": 7,
            "batch_code": batch_barcode_code,
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    item = data[0]
    assert item["tracking_level"] == TrackingLevel.BATCH
    assert item["amount"] == 7.0
    assert item["batch"] is not None
    assert item["batch"]["primary_barcode"]["code"] == batch_barcode_code
    assert item["package"] is None


def test_batch_preview_without_batch_code_uses_placeholder(db, client) -> None:
    """preview-batch without a batch code returns a placeholder batch barcode."""
    pickup_location = WarehouseLocationFactory()
    order = InboundWarehouseOrderFactory(pickup_location=pickup_location)
    order_item = InboundWarehouseOrderItemFactory.it(warehouse_order=order, amount=4)

    res = client.post(
        "/preview-batch",
        json={
            "order_item_id": order_item.pk,
            "product_code": order_item.stock_product.code,
            "amount": 4,
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    item = data[0]
    assert item["tracking_level"] == TrackingLevel.BATCH
    assert item["batch"]["primary_barcode"]["code"] == "autogen-batch-01234"


def test_batch_preview_without_pickup_location_returns_error(db, client) -> None:
    """preview-batch must fail when the order has no pickup location."""
    from apps.warehouse.core.exceptions import WarehouseGenericError

    order = InboundWarehouseOrderFactory(pickup_location=None)
    order_item = InboundWarehouseOrderItemFactory.it(warehouse_order=order, amount=3)

    with pytest.raises(WarehouseGenericError):
        client.post(
            "/preview-batch",
            json={
                "order_item_id": order_item.pk,
                "product_code": order_item.stock_product.code,
                "amount": 3,
            },
        )


# ── batch detail ─────────────────────────────────────────────────────────────


def _batch_stock(batch, product, amount, **kwargs):
    return WarehouseItemFactory.it(
        stock_product=product,
        batch=batch,
        amount=amount,
        tracking_level=TrackingLevel.BATCH,
        location=WarehouseLocationFactory.it(is_putaway=False),
        **kwargs,
    )


def test_get_batch_detail(db, client) -> None:
    batch = BatchFactory.it(description="Fresh")
    batch.attach_barcode("BAT-DETAIL", is_primary=True)

    res = client.get(f"/batches/{batch.pk}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["id"] == batch.pk
    assert data["description"] == "Fresh"
    assert data["primary_barcode"]["code"] == "BAT-DETAIL"


def test_get_batch_unknown(db, client) -> None:
    with pytest.raises(ObjectDoesNotExist):
        client.get("/batches/99999")
    with pytest.raises(ObjectDoesNotExist):
        client.get("/batches/99999/items")


def test_batch_items_lists_only_own_stock_with_location(db, client) -> None:
    batch = BatchFactory.it()
    other = BatchFactory.it()
    product_a = StockProductFactory.it()
    product_b = StockProductFactory.it()
    wanted = [
        _batch_stock(batch, product_a, 4),
        _batch_stock(batch, product_b, 6),
    ]
    _batch_stock(other, product_a, 9)
    WarehouseItemFactory.it(stock_product=product_a, amount=1, batch=None)

    res = client.get(f"/batches/{batch.pk}/items")

    assert res.status_code == 200
    data = res.json()["data"]
    assert sorted(i["id"] for i in data) == sorted(i.pk for i in wanted)
    assert all(i["location"]["code"] for i in data)
    assert {i["product"]["code"] for i in data} == {
        product_a.code,
        product_b.code,
    }


def test_batch_items_empty(db, client) -> None:
    batch = BatchFactory.it()

    res = client.get(f"/batches/{batch.pk}/items")

    assert res.status_code == 200
    assert res.json()["data"] == []


def test_batch_items_omit_expedited(db, client) -> None:
    batch = BatchFactory.it()
    product = StockProductFactory.it()
    kept = _batch_stock(batch, product, 3)
    picked = _batch_stock(batch, product, 5)
    outbound_order = OutboundOrderFactory.it()
    source = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=5
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=WarehouseOrderOutFactory.it(order=outbound_order),
        source_order_item=source,
        stock_product=product,
        warehouse_item=picked,
        amount=5,
    )

    ids = [i["id"] for i in client.get(f"/batches/{batch.pk}/items").json()["data"]]

    assert ids == [kept.pk]
