from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.inbound_orders import routes as order_routes
from apps.warehouse.api.routes.packaging import routes as packaging_routes
from apps.warehouse.api.routes.warehouse import routes as warehouse_routes
from apps.warehouse.core.schemas.orders import InboundOrderCreateOrUpdateSchema
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderState,
    InboundWarehouseOrder,
)
from apps.warehouse.models.orders import (
    CreditNoteState,
    InboundOrderState,
    InboundOrder,
)

from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.packaging import PackageTypeFactory
from apps.warehouse.tests.factories.warehouse import WarehouseLocationFactory
from apps.warehouse.tests.factories.order import StockProductFactory
from apps.warehouse.models.warehouse import Batch, TrackingLevel, WarehouseItem


@pytest.fixture
def order_client() -> TestClient:
    return TestClient(order_routes)


@pytest.fixture
def warehouse_client() -> TestClient:
    return TestClient(warehouse_routes)


def test_inbound_order_end_2_end(db, order_client, warehouse_client):
    # 1. Setup
    supplier = CustomerFactory()
    product_1 = StockProductFactory()
    product_2 = StockProductFactory()
    receiving_location = WarehouseLocationFactory(is_putaway=True)
    storage_location_1 = WarehouseLocationFactory(is_putaway=False)
    storage_location_2 = WarehouseLocationFactory(is_putaway=False)

    # 2. Create Inbound Order
    payload = InboundOrderCreateOrUpdateSchema(
        supplier_code=supplier.code,
        supplier_name=supplier.name,
        external_code="EXT-123",
        currency="CZK",
    )
    res = order_client.post("/", json=payload.model_dump())
    assert res.status_code == 200
    order_code = res.json()["data"]["code"]

    order_db = InboundOrder.objects.get(code=order_code)

    # Add items to the order
    item_1_data = {
        "product_code": product_1.code,
        "product_name": product_1.name,
        "amount": 100,
        "total_price": 1050,
    }
    res = order_client.post(f"/{order_code}/items", json=item_1_data)
    assert res.status_code == 200

    order_db.refresh_from_db()
    assert order_db.items.count() == 1

    item_2_data = {
        "product_code": product_2.code,
        "product_name": product_2.name,
        "amount": 50,
        "total_price": 1250,
    }
    res = order_client.post(f"/{order_code}/items", json=item_2_data)
    assert res.status_code == 200

    order_db.refresh_from_db()
    assert order_db.items.count() == 2
    assert order_db.state == InboundOrderState.DRAFT

    res = order_client.get(f"/{order_code}")
    assert res.json()["data"]["state"] == InboundOrderState.get_label(
        InboundOrderState.DRAFT
    )

    # 3. Submit Order
    res = order_client.post(f"/{order_code}/transition", json={"action": "next"})
    assert res.status_code == 200
    assert res.json()["data"]["state"] == InboundOrderState.get_label(
        InboundOrderState.SUBMITTED
    )

    order_db.refresh_from_db()
    assert order_db.state == InboundOrderState.SUBMITTED

    # 4. Create Inbound Warehouse Order (In Transit)
    res = warehouse_client.post(
        "/orders-incoming",
        json={
            "purchase_order_code": order_code,
        },
    )
    assert res.status_code == 200
    w_order_res = res.json()["data"]
    w_order_code = w_order_res["code"]
    assert w_order_res["state"] == InboundWarehouseOrderState.get_label(
        InboundWarehouseOrderState.IN_TRANSIT
    )
    assert w_order_res["order"]["state"] == InboundOrderState.get_label(
        InboundOrderState.RECEIVING
    )
    assert len(w_order_res["items"]) == 0

    order_db.refresh_from_db()
    w_order_db = InboundWarehouseOrder.objects.get(code=w_order_code)
    assert w_order_db.state == InboundWarehouseOrderState.IN_TRANSIT
    assert order_db.state == InboundOrderState.RECEIVING
    assert order_db.warehouse_orders.filter(code=w_order_code).exists()

    # 5. Confirm arrival (creates receiving items)
    res = warehouse_client.post(
        f"/orders-incoming/{w_order_code}/transition",
        json={"location_code": receiving_location.code},
    )
    assert res.status_code == 200
    w_order_res = res.json()["data"]
    assert w_order_res["state"] == InboundWarehouseOrderState.get_label(
        InboundWarehouseOrderState.DRAFT
    )
    assert len(w_order_res["order_items"]) == 2

    # 6. Create Credit Note
    item_to_return = next(
        item
        for item in w_order_res["order_items"]
        if item["product"]["code"] == product_1.code
    )
    return_amount = 20
    res = warehouse_client.post(
        f"/orders-incoming/{w_order_code}/credit",
        json={"item_id": item_to_return["id"], "amount": return_amount},
    )
    assert res.status_code == 200
    w_order_res = res.json()["data"]
    assert w_order_res["credit_note"] is not None
    assert w_order_res["credit_note"]["state"] == CreditNoteState.get_label(
        CreditNoteState.WAITING
    )
    updated_item = next(
        item
        for item in w_order_res["order_items"]
        if item["product"]["code"] == product_1.code
    )
    assert Decimal(str(updated_item["amount"])) == Decimal(
        str(item_to_return["amount"])
    ) - Decimal(return_amount)

    # 7. Confirm Warehouse Order
    res = warehouse_client.post(f"/orders-incoming/{w_order_code}/transition", json={})
    assert res.status_code == 200
    w_order_res = res.json()["data"]
    assert w_order_res["state"] == InboundWarehouseOrderState.get_label(
        InboundWarehouseOrderState.PENDING
    )
    assert w_order_res["order"]["state"] == InboundOrderState.get_label(
        InboundOrderState.PUTAWAY
    )
    # the credit note is a tax document, confirming the receipt leaves it alone
    assert w_order_res["credit_note"]["state"] == CreditNoteState.get_label(
        CreditNoteState.WAITING
    )

    # 8. Putaway Items
    items_to_putaway = w_order_res["items"]
    for i, item in enumerate(items_to_putaway):
        new_location = (
            storage_location_1
            if item["product"]["code"] == product_1.code
            else storage_location_2
        )
        res = warehouse_client.post(
            f"/orders-incoming/{w_order_code}/items/{item['id']}/putaway",
            json={"new_location_code": new_location.code},
        )
        assert res.status_code == 200
        w_order_res = res.json()["data"]

        # Verify state transitions during putaway
        if i < len(items_to_putaway) - 1:
            assert w_order_res["state"] == InboundWarehouseOrderState.get_label(
                InboundWarehouseOrderState.STARTED
            )
        else:
            # After last item is put away, orders should be completed
            assert w_order_res["state"] == InboundWarehouseOrderState.get_label(
                InboundWarehouseOrderState.COMPLETED
            )
            assert w_order_res["order"]["state"] == InboundOrderState.get_label(
                InboundOrderState.COMPLETED
            )

    # 9. Final Verification
    res = warehouse_client.get(f"/locations/{storage_location_1.code}")
    assert res.status_code == 200
    location_1_items = res.json()["data"]["items"]
    assert len(location_1_items) == 1
    assert location_1_items[0]["product"]["code"] == product_1.code
    assert (
        Decimal(str(location_1_items[0]["amount"]))
        == Decimal(str(item_to_return["amount"])) - return_amount
    )

    res = warehouse_client.get(f"/locations/{storage_location_2.code}")
    assert res.status_code == 200
    location_2_items = res.json()["data"]["items"]
    assert len(location_2_items) == 1
    assert location_2_items[0]["product"]["code"] == product_2.code

    order_db.refresh_from_db()
    w_order_db.refresh_from_db()
    assert order_db.state == InboundOrderState.COMPLETED
    assert w_order_db.state == InboundWarehouseOrderState.COMPLETED

    receiving_location.refresh_from_db()
    assert receiving_location.items.count() == 0


def test_inbound_order_with_package_and_batch(db, order_client, warehouse_client):
    """
    E2E test for the scenario: warehouse item with package type and batch attached.

    Scenario: 100 units of potato chips arrive. We want to:
    - Track them as packages of 10 units each (10 packages total)
    - Assign them to a fresh batch with barcode from supplier
    - Verify the warehouse items are created correctly with both package and batch info
    """
    # 1. Setup
    supplier = CustomerFactory()
    product = StockProductFactory(name="Potato Chips", unit_of_measure__name="KS")
    receiving_location = WarehouseLocationFactory(is_putaway=True)
    storage_location = WarehouseLocationFactory(is_putaway=False)

    # Create package type: 10 chips per bag
    package_type = PackageTypeFactory(
        name="BAG-10",
        amount=10,
        unit_of_measure=product.unit_of_measure,
    )

    # Create batch with supplier barcode
    batch = Batch.objects.create(description="fresh batch 18.5")
    batch.attach_barcode("SUPPLIER-BATCH-001", is_primary=True)

    # 2. Create and submit inbound order
    payload = InboundOrderCreateOrUpdateSchema(
        supplier_code=supplier.code,
        supplier_name=supplier.name,
        external_code="CHIPS-ORDER-001",
        currency="CZK",
    )
    res = order_client.post("/", json=payload.model_dump())
    assert res.status_code == 200
    order_code = res.json()["data"]["code"]

    # Add 100 units of potato chips to the order
    item_data = {
        "product_code": product.code,
        "product_name": product.name,
        "amount": 100,
        "total_price": 1000,
    }
    res = order_client.post(f"/{order_code}/items", json=item_data)
    assert res.status_code == 200

    # Submit order
    res = order_client.post(f"/{order_code}/transition", json={"action": "next"})
    assert res.status_code == 200

    # 3. Create warehouse order and confirm arrival
    res = warehouse_client.post(
        "/orders-incoming",
        json={"purchase_order_code": order_code},
    )
    assert res.status_code == 200
    w_order_code = res.json()["data"]["code"]

    res = warehouse_client.post(
        f"/orders-incoming/{w_order_code}/transition",
        json={"location_code": receiving_location.code},
    )
    assert res.status_code == 200
    w_order_res = res.json()["data"]
    order_item = w_order_res["order_items"][0]

    # 4. Track the item with package type and batch
    # Use preview endpoint to get properly formatted warehouse items
    packaging_client = TestClient(packaging_routes)
    res = packaging_client.post(
        "/preview-package",
        json={
            "order_item_id": order_item["id"],
            "product_code": product.code,
            "package_name": package_type.name,
            "amount": 100,
        },
    )
    assert res.status_code == 200
    warehouse_items_to_create = res.json()["data"]

    # Add batch to each warehouse item
    primary_barcode = batch.get_primary_barcode()
    batch_schema = {
        "id": batch.id,
        "created": batch.created.isoformat(),
        "changed": batch.changed.isoformat(),
        "primary_barcode": {
            "id": primary_barcode.id,
            "code": primary_barcode.code,
            "barcode_type": primary_barcode.barcode_type,
            "is_primary": primary_barcode.is_primary,
            "created": primary_barcode.created.isoformat(),
            "changed": primary_barcode.changed.isoformat(),
        }
        if primary_barcode
        else None,
        "description": batch.description,
    }

    for item in warehouse_items_to_create:
        item["batch"] = batch_schema

    res = warehouse_client.post(
        f"/orders-incoming/{w_order_code}/order-items/{order_item['id']}/track",
        json={"to_be_added": warehouse_items_to_create},
    )
    assert res.status_code == 200

    # 5. Confirm the warehouse order (moves items from putaway to storage)
    res = warehouse_client.post(
        f"/orders-incoming/{w_order_code}/transition",
        json={},
    )
    assert res.status_code == 200

    # Move all items to storage
    w_order_db = InboundWarehouseOrder.objects.get(code=w_order_code)
    for item in w_order_db.items.all():
        res = warehouse_client.post(
            f"/orders-incoming/{w_order_code}/items/{item.id}/putaway",
            json={"new_location_code": storage_location.code},
        )
        assert res.status_code == 200

    # 6. Verify final state
    # All items should be in storage location
    res = warehouse_client.get(f"/locations/{storage_location.code}")
    assert res.status_code == 200
    location_items = res.json()["data"]["items"]

    # Should have 10 packages
    assert len(location_items) == 10

    # Each package should have:
    for item in location_items:
        # - 10 units
        assert item["amount"] == 10.0
        # - Package type BAG-10
        assert item["package"] is not None
        assert item["package"]["type"] == "BAG-10"
        # - Batch with supplier barcode
        assert item["batch"] is not None
        assert item["batch"]["primary_barcode"]["code"] == "SUPPLIER-BATCH-001"
        assert item["batch"]["description"] == "fresh batch 18.5"
        # - Serialized package tracking level
        assert item["tracking_level"] == TrackingLevel.SERIALIZED_PACKAGE
        # - Product is potato chips
        assert item["product"]["code"] == product.code

    # Verify in database
    db_items = WarehouseItem.objects.filter(
        location=storage_location,
        stock_product=product,
    )
    assert db_items.count() == 10

    for db_item in db_items:
        assert db_item.amount == 10
        assert db_item.package_type == package_type
        assert db_item.batch == batch
        assert db_item.tracking_level == TrackingLevel.SERIALIZED_PACKAGE
