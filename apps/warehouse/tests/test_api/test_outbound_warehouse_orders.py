from apps.warehouse.models.manufacturing import ManufacturingOrder
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory
import pytest
from decimal import Decimal
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.warehouse import WarehouseService
from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.warehouse import (
    Batch,
    InboundWarehouseOrderState,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    TrackingLevel,
    WarehouseItem,
    WarehouseMovement,
)
from apps.warehouse.tests.factories.certification import CertificationFactory
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.packaging import PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)


def test_get_outbound_warehouse_item_candidates_filters_by_package_and_batch(
    db,
) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    package = PackageTypeFactory(unit_of_measure=product.unit_of_measure, amount=2)
    good_batch = Batch.objects.create()
    good_batch.attach_barcode("CAND-BATCH-001", is_primary=True)
    other_batch = Batch.objects.create()
    other_batch.attach_barcode("CAND-BATCH-002", is_primary=True)

    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=4,
        desired_package_type=package,
        desired_batch=good_batch,
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
        desired_package_type=package,
        desired_batch=good_batch,
    )

    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)
    matching_item: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        package_type=package,
        batch=good_batch,
        location=location,
    )
    WarehouseItemFactory(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        package_type=package,
        batch=other_batch,
        location=location,
    )

    res = client.get(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/candidates"
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert [item["id"] for item in data] == [matching_item.pk]


def test_assign_outbound_warehouse_order_item_marks_order_completed(db) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=4,
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)
    matching_item: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        location=location,
    )

    res = client.post(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
        json={"warehouse_item_id": matching_item.pk},
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["state"] == "completed"
    assert data["order_items"][0]["warehouse_item_id"] == matching_item.pk
    assert (
        WarehouseMovement.objects.filter(outbound_order_code=warehouse_order).count()
        == 1
    )
    outbound_order.refresh_from_db()
    assert outbound_order.state == OutboundOrderState.SENT


def test_get_outbound_warehouse_item_candidates_include_pending_inbound_putaway_stock(
    db,
) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=4,
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order,
        state=OutboundWarehouseOrderState.PENDING,
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    putaway_location = WarehouseLocationFactory(is_putaway=True)
    matching_item: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        location=putaway_location,
    )

    res = client.get(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/candidates"
    )

    assert res.status_code == 200
    assert [item["id"] for item in res.json()["data"]] == [matching_item.pk]


def test_offload_outbound_items_to_child_order_moves_requirement(db) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=4,
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )

    res = client.post(
        f"/orders-outgoing/{warehouse_order.code}/offload",
        json={"items": [{"item_id": requirement.pk, "amount": 4}]},
    )

    assert res.status_code == 200
    requirement.refresh_from_db()
    assert requirement.warehouse_order.primary_order_id == warehouse_order.pk
    assert requirement.warehouse_order_id != warehouse_order.pk


def test_offload_outbound_items_from_manufacturing_order_to_child_order(db) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    mfg: ManufacturingOrder = ManufacturingOrderFactory()  # type: ignore[assignment]
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=None, manufacturing_order=mfg, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=None,
        stock_product=product,
        amount=4,
    )

    res = client.post(
        f"/orders-outgoing/{warehouse_order.code}/offload",
        json={"items": [{"item_id": requirement.pk, "amount": 4}]},
    )

    assert res.status_code == 200
    requirement.refresh_from_db()
    child = requirement.warehouse_order
    assert child.primary_order_id == warehouse_order.pk
    assert child.order_id is None
    assert child.manufacturing_order_id == mfg.pk


def test_assign_outbound_warehouse_order_item_freezes_price_at_shipment(db) -> None:
    """price_at_shipment = amount × product.purchase_price at time of picking"""
    client = TestClient(routes)

    product = StockProductFactory.it(purchase_price=Decimal("12.50"))
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=4,
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)
    matching_item: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        location=location,
    )

    res = client.post(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
        json={"warehouse_item_id": matching_item.pk},
    )

    assert res.status_code == 200
    requirement.refresh_from_db()
    # price_at_shipment must be frozen: amount(4) × purchase_price(12.50) = 50.00
    assert requirement.price_at_shipment == Decimal("50.00")

    data = res.json()["data"]
    order_item_data = next(i for i in data["order_items"] if i["id"] == requirement.pk)
    assert order_item_data["price_at_shipment"] is not None
    assert float(order_item_data["price_at_shipment"]) == pytest.approx(50.00)


def test_total_price_at_shipment_is_sum_of_assigned_items(db) -> None:
    """total_price_at_shipment on order = sum of price_at_shipment of assigned items"""
    client = TestClient(routes)

    product = StockProductFactory.it(purchase_price=Decimal("10.00"))
    outbound_order = OutboundOrderFactory.it()
    source_item_a = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=3
    )
    source_item_b = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=2
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    req_a: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_item_a,
        stock_product=product,
        amount=3,
    )
    req_b: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_item_b,
        stock_product=product,
        amount=2,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)
    item_a: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound, stock_product=product, amount=3, location=location
    )
    item_b: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound, stock_product=product, amount=2, location=location
    )

    # Assign only first item
    client.post(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{req_a.pk}/assign",
        json={"warehouse_item_id": item_a.pk},
    )
    res = client.post(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{req_b.pk}/assign",
        json={"warehouse_item_id": item_b.pk},
    )

    assert res.status_code == 200
    data = res.json()["data"]
    # 3×10 + 2×10 = 50
    assert float(data["total_price_at_shipment"]) == pytest.approx(50.00)


def test_price_at_shipment_is_null_for_unassigned_items(db) -> None:
    """Unassigned order items have price_at_shipment=null in API response"""
    client = TestClient(routes)
    product = StockProductFactory.it()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=4
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )

    res = client.get(f"/orders-outgoing/{warehouse_order.code}")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["order_items"][0]["price_at_shipment"] is None
    assert float(data["total_price_at_shipment"]) == 0.0


def test_pick_clears_warehouse_item_location(db) -> None:
    """Picking a warehouse item sets its location to None (bug #5 fix)."""
    client = TestClient(routes)
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=4
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)
    matching_item: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        location=location,
    )

    res = client.post(
        f"/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
        json={"warehouse_item_id": matching_item.pk},
    )

    assert res.status_code == 200
    matching_item.refresh_from_db()
    assert matching_item.location is None, (
        "Picked item must have location cleared to None"
    )

    # API response must expose location as null
    order_item_data = next(
        i for i in res.json()["data"]["order_items"] if i["id"] == requirement.pk
    )
    assert order_item_data["warehouse_item"]["location"] is None


def test_cancel_outbound_warehouse_order_restores_item_location(db) -> None:
    """Cancelling a warehouse order restores picked items to their original location."""
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=4
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    original_location = WarehouseLocationFactory(is_putaway=False)
    matching_item: WarehouseItem = WarehouseItemFactory.it(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        location=original_location,
    )

    # Pick the item (location becomes None)
    ctx = RequestContext(user_id=None)
    WarehouseService.assign_outbound_item(
        warehouse_order_code=warehouse_order.code,
        order_item_id=requirement.pk,
        warehouse_item_id=matching_item.pk,
        context=ctx,
    )
    matching_item.refresh_from_db()
    assert matching_item.location is None

    # Cancel the order — location must be restored
    WarehouseService.cancel_outbound_warehouse_order(warehouse_order, ctx)
    matching_item.refresh_from_db()
    assert matching_item.location == original_location, (
        "Cancelled pick must restore item location to original"
    )


@pytest.mark.parametrize("certified", [True, False])
def test_outbound_warehouse_order_item_exposes_certification_of_the_desired_batch(
    db, certified
) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    batch = Batch.objects.create(
        certification=CertificationFactory.it(code="ISO-W") if certified else None
    )
    batch.attach_barcode("BATCH-W-1", is_primary=True)
    source_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=1, desired_batch=batch
    )
    warehouse_order = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_item,
        stock_product=product,
        amount=1,
        desired_batch=batch,
    )

    res = client.get(f"/orders-outgoing/{warehouse_order.code}")

    assert res.status_code == 200
    (item,) = res.json()["data"]["order_items"]
    assert item["desired_batch_code"] == "BATCH-W-1"
    if certified:
        assert item["desired_batch_certification"]["code"] == "ISO-W"
    else:
        assert item["desired_batch_certification"] is None


@pytest.mark.parametrize(
    "picked, level, expected",
    [
        (False, None, "BATCH-X"),  # pending: the requested batch
        (True, TrackingLevel.BATCH, "BATCH-X"),
        (True, TrackingLevel.FUNGIBLE, "8590000000011"),  # no own barcode at all
        (True, TrackingLevel.SERIALIZED_PIECE, "SER-X"),
    ],
)
def test_outbound_warehouse_order_item_exposes_the_scan_barcode(
    db, picked, level, expected
) -> None:
    client = TestClient(routes)
    product = StockProductFactory.it()
    product.attach_barcode("8590000000011", is_primary=True)
    batch = Batch.objects.create()
    batch.attach_barcode("BATCH-X", is_primary=True)
    outbound_order = OutboundOrderFactory.it()
    source_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=1
    )
    warehouse_order = WarehouseOrderOutFactory.it(order=outbound_order)
    warehouse_item = None
    if picked:
        warehouse_item = WarehouseItemFactory.it(
            stock_product=product, tracking_level=level, amount=1, batch=batch
        )
        warehouse_item.attach_barcode("SER-X", is_primary=True)
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_item,
        stock_product=product,
        amount=1,
        desired_batch=None if picked else batch,
        warehouse_item=warehouse_item,
    )

    res = client.get(f"/orders-outgoing/{warehouse_order.code}")

    assert res.status_code == 200
    (item,) = res.json()["data"]["order_items"]
    assert item["item_barcode"] == expected


@pytest.mark.parametrize(
    "mismatch, expected_code",
    [
        ("product", "WAR_0005"),
        ("package", "WAR_0010"),
        ("batch", "WAR_0011"),
        ("not_found", "WAR_0000"),
        ("already_assigned", "WAR_0000"),  # the row itself is taken
    ],
)
def test_assign_outbound_item_mismatch_error_codes(
    db, mismatch: str, expected_code: str
) -> None:
    client = TestClient(api)
    product = StockProductFactory()
    package = PackageTypeFactory(unit_of_measure=product.unit_of_measure, amount=2)
    other_package = PackageTypeFactory(
        unit_of_measure=product.unit_of_measure, amount=3
    )
    batch = Batch.objects.create()
    batch.attach_barcode("MISM-BATCH-001", is_primary=True)
    other_batch = Batch.objects.create()
    other_batch.attach_barcode("MISM-BATCH-002", is_primary=True)

    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=4,
        desired_package_type=package,
        desired_batch=batch,
    )
    warehouse_order: OutboundWarehouseOrder = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement: OutboundWarehouseOrderItem = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=4,
        desired_package_type=package,
        desired_batch=batch,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)
    kwargs = dict(
        order_in=source_inbound,
        stock_product=product,
        amount=4,
        package_type=package,
        batch=batch,
        location=location,
    )
    if mismatch == "product":
        kwargs["stock_product"] = StockProductFactory()
    elif mismatch == "package":
        kwargs["package_type"] = other_package
    elif mismatch == "batch":
        kwargs["batch"] = other_batch
    item: WarehouseItem = WarehouseItemFactory.it(**kwargs)
    item_id = item.pk
    if mismatch == "not_found":
        item_id = 999_999_999
    elif mismatch == "already_assigned":
        first = client.post(
            f"/warehouse/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
            json={"warehouse_item_id": item.pk},
        )
        assert first.status_code == 200

    res = client.post(
        f"/warehouse/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
        json={"warehouse_item_id": item_id},
    )

    assert res.status_code == 400
    assert res.json()["error"]["error_code"] == expected_code


@pytest.mark.parametrize(
    "scenario, expected_code",
    [
        ("not_suggested", "WAR_0007"),
        ("reserved_elsewhere", "WAR_0008"),
        ("assigned_to_other_row", "WAR_0009"),
        # the most specific reason wins over "not the suggested item"
        ("wrong_batch_with_suggestion", "WAR_0011"),
        ("wrong_package_with_suggestion", "WAR_0010"),
    ],
)
def test_assign_outbound_item_specific_pick_errors(
    db, scenario: str, expected_code: str
) -> None:
    client = TestClient(api)
    product = StockProductFactory()
    package = PackageTypeFactory(unit_of_measure=product.unit_of_measure, amount=2)
    other_package = PackageTypeFactory(
        unit_of_measure=product.unit_of_measure, amount=3
    )
    batch = Batch.objects.create()
    other_batch = Batch.objects.create()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order,
        stock_product=product,
        amount=2,
        desired_package_type=package,
        desired_batch=batch,
    )
    warehouse_order = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=2,
        desired_package_type=package,
        desired_batch=batch,
    )
    source_inbound = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    location = WarehouseLocationFactory(is_putaway=False)

    def make_item(**overrides) -> WarehouseItem:
        kwargs = dict(
            order_in=source_inbound,
            stock_product=product,
            amount=2,
            package_type=package,
            batch=batch,
            location=location,
        )
        kwargs.update(overrides)
        return WarehouseItemFactory.it(**kwargs)

    if scenario == "reserved_elsewhere":
        scanned = make_item()
        other_order = OutboundOrderFactory.it()
        other_warehouse_order = WarehouseOrderOutFactory.it(
            order=other_order, state=OutboundWarehouseOrderState.PENDING
        )
        OutboundWarehouseOrderItemFactory.it(
            warehouse_order=other_warehouse_order,
            source_order_item=OutboundOrderItemFactory.it(
                order=other_order, stock_product=product, amount=2
            ),
            stock_product=product,
            amount=2,
            reserved_item=scanned,
            reserved_amount=2,
        )
    elif scenario == "assigned_to_other_row":
        scanned = make_item()
        OutboundWarehouseOrderItemFactory.it(
            warehouse_order=warehouse_order,
            source_order_item=OutboundOrderItemFactory.it(
                order=outbound_order, stock_product=product, amount=2
            ),
            stock_product=product,
            amount=2,
            warehouse_item=scanned,
        )
    else:
        suggested = make_item()
        requirement.reserved_item = suggested
        requirement.reserved_amount = 2
        requirement.save()
        if scenario == "not_suggested":
            # equivalent item, but too little stock for the reserved amount
            scanned = make_item(amount=1)
        elif scenario == "wrong_batch_with_suggestion":
            scanned = make_item(batch=other_batch)
        else:
            scanned = make_item(package_type=other_package)

    res = client.post(
        f"/warehouse/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
        json={"warehouse_item_id": scanned.pk},
    )

    assert res.status_code == 400
    assert res.json()["error"]["error_code"] == expected_code


@pytest.mark.parametrize(
    "requested, stock, pick, expected_status",
    [
        ("4", "10", "5", 400),  # more than requested, stock sufficient
        ("4", "10", "4.01", 400),  # boundary: requested + 0.01
        ("4", "10", "4", 200),  # exactly requested
        ("4", "10", "3", 200),  # partial pick stays valid
        ("4", "10", None, 200),  # omitted amount defaults to requested
        ("4", "4", "4", 200),  # stock == requested
        ("4", "2", "3", 400),  # more than stock still rejected
    ],
)
def test_assign_outbound_item_amount_capped_by_requested(
    db, requested, stock, pick, expected_status
) -> None:
    client = TestClient(routes)
    product = StockProductFactory()
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=Decimal(requested)
    )
    warehouse_order = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=Decimal(requested),
    )
    warehouse_item = WarehouseItemFactory.it(
        order_in=InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING),
        stock_product=product,
        amount=Decimal(stock),
        location=WarehouseLocationFactory(is_putaway=False),
    )
    body = {"warehouse_item_id": warehouse_item.pk}
    if pick is not None:
        body["amount"] = pick

    url = f"/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign"
    if expected_status == 200:
        assert client.post(url, json=body).status_code == 200
    else:
        with pytest.raises(WarehouseGenericError):
            client.post(url, json=body)
        requirement.refresh_from_db()
        assert requirement.warehouse_item is None
        warehouse_item.refresh_from_db()
        assert warehouse_item.amount == Decimal(stock)
        assert WarehouseItem.objects.count() == 1


@pytest.mark.parametrize(
    "disallow_unpacking, pick, expected_status, expected_code",
    [
        (True, "4", 400, "WAR_0006"),  # partial pick of a non-unpackable package
        (True, "1", 400, "WAR_0006"),  # smallest partial amount
        (True, "10", 200, None),  # full package needs no unpacking
        (True, "0", 400, "WAR_0000"),  # zero is rejected before unpacking
        (False, "4", 200, None),  # unpacking allowed
    ],
)
def test_assign_outbound_item_unpacking_disabled_error_code(
    db, disallow_unpacking, pick, expected_status, expected_code
) -> None:
    client = TestClient(api)
    product = StockProductFactory(disallow_unpacking=disallow_unpacking)
    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory.it(
        order=outbound_order, stock_product=product, amount=Decimal("10")
    )
    warehouse_order = WarehouseOrderOutFactory.it(
        order=outbound_order, state=OutboundWarehouseOrderState.PENDING
    )
    requirement = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=warehouse_order,
        source_order_item=source_order_item,
        stock_product=product,
        amount=Decimal("10"),
    )
    package = WarehouseItemFactory.it(
        order_in=InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING),
        stock_product=product,
        amount=Decimal("10"),
        tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
        location=WarehouseLocationFactory(is_putaway=False),
    )

    res = client.post(
        f"/warehouse/orders-outgoing/{warehouse_order.code}/order-items/{requirement.pk}/assign",
        json={"warehouse_item_id": package.pk, "amount": pick},
    )

    assert res.status_code == expected_status
    if expected_code:
        assert res.json()["error"]["error_code"] == expected_code
        package.refresh_from_db()
        assert package.amount == Decimal("10")
        assert WarehouseItem.objects.count() == 1
