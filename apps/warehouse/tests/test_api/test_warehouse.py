import json
from datetime import timedelta
from decimal import Decimal
from typing import cast
from urllib.parse import quote

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.core.exceptions import (
    MissingProductWeightError,
    WarehouseGenericError,
    WarehouseItemBadRequestError,
    WarehouseItemNotFoundError,
)
from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.schemas.warehouse import WarehouseItemSchema
from apps.warehouse.core.transformation import (
    location_orm_to_schema,
    product_orm_to_schema,
)
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderItem,
    InboundWarehouseOrderState,
    OutboundWarehouseOrderState,
    TrackingLevel,
    WarehouseItem,
    WarehouseLocation,
    WarehouseMovement,
)
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InboundOrderItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderItemFactory,
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseOrderOutFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def test_putaway_item(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING
    )
    item = order.items.first()
    assert item
    new_location = WarehouseLocationFactory()

    res = client.post(
        f"orders-incoming/{order.code}/items/{item.pk}/putaway",
        json={"new_location_code": new_location.code},
    )

    assert res.status_code == 200
    item.refresh_from_db()
    assert item.location == new_location


def test_get_outbound_warehouse_orders(db, client) -> None:
    order = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.PENDING)

    res = client.get("orders-outgoing")

    assert res.status_code == 200
    rows = res.json()["data"]
    assert len([row for row in rows if row["code"] == order.code]) == 1


def test_get_outbound_warehouse_order(db, client) -> None:
    order = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.PENDING)
    linked_order = order.order
    assert linked_order is not None

    res = client.get(f"orders-outgoing/{order.code}")

    assert res.status_code == 200
    payload = res.json()["data"]
    assert payload["code"] == order.code
    assert payload["order"]["code"] == linked_order.code


def test_get_outbound_warehouse_order_audits(db, client) -> None:
    order = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.PENDING)
    source_order_item = OutboundOrderItemFactory.it(order=order.order)
    item = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=order,
        source_order_item=source_order_item,
        stock_product=source_order_item.stock_product,
        amount=source_order_item.amount,
    )
    location_a = WarehouseLocationFactory.it()
    location_b = WarehouseLocationFactory.it()

    audit_log = audit_service.add_entry(
        order,
        action=AuditAction.UPDATE,
        reason=AuditMessages.WAREHOUSE_ORDER_ADJUSTED.CS,
    )
    movement = WarehouseMovement.objects.create(
        location_from=location_a,
        location_to=location_b,
        outbound_order_code=order,
        stock_product=item.stock_product,
        amount=1,
        item=None,
    )

    now = timezone.now()
    AuditLog.objects.filter(pk=audit_log.pk).update(created=now - timedelta(hours=1))  # type: ignore
    WarehouseMovement.objects.filter(pk=movement.pk).update(moved_at=now)

    res = client.get(f"orders-outgoing/{order.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 2
    assert data[0]["source"] == "movement"
    assert data[0]["action"] == AuditAction.TRANSITION
    assert data[1]["source"] == "audit"
    assert data[1]["action"] == AuditAction.UPDATE


def test_get_outbound_warehouse_order_audits_formats_transition_state_labels(
    db, client
) -> None:
    order = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.DRAFT)

    audit_service.add_entry(
        order,
        action=AuditAction.TRANSITION,
        reason=AuditMessages.WAREHOUSE_ORDER_STATE_CHANGED.CS.format(
            old_state=OutboundWarehouseOrderState.DRAFT,
            new_state=OutboundWarehouseOrderState.STARTED,
        ),
        changes={
            "state": {
                "old": OutboundWarehouseOrderState.DRAFT,
                "new": OutboundWarehouseOrderState.STARTED,
            }
        },
    )

    res = client.get(f"orders-outgoing/{order.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert (
        data[0]["reason"] == "Stav skladové objednávky se změnil z 'Draft' na 'Started'"
    )
    assert data[0]["changes"]["state"] == {"old": "Draft", "new": "Started"}


def test_get_inbound_order_item_shows_outbound_link_and_done_when_assigned(
    db, client
) -> None:
    inbound_order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING
    )
    inbound_item = inbound_order.order_items.first()
    warehouse_item = inbound_order.items.first()
    assert inbound_item is not None
    assert warehouse_item is not None

    outbound_order = OutboundOrderFactory.it()
    source_order_item = OutboundOrderItemFactory(
        order=outbound_order,
        stock_product=warehouse_item.stock_product,
        amount=warehouse_item.amount,
    )
    outbound_warehouse_order = WarehouseOrderOutFactory(
        order=outbound_order,
        state=OutboundWarehouseOrderState.STARTED,
    )
    OutboundWarehouseOrderItemFactory(
        warehouse_order=outbound_warehouse_order,
        source_order_item=source_order_item,
        stock_product=warehouse_item.stock_product,
        amount=warehouse_item.amount,
        warehouse_item=warehouse_item,
    )

    res = client.get(f"orders-incoming/{inbound_order.code}")

    assert res.status_code == 200
    payload = res.json()["data"]
    row = next(i for i in payload["order_items"] if i["id"] == inbound_item.pk)
    assert row["outbound_order_code"] == outbound_warehouse_order.code
    assert row["pending"] is False


def test_putaway_item_partial_amount_splits_item(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING, amount=10, is_putaway=True
    )
    item = order.items.get()
    new_location = WarehouseLocationFactory(is_putaway=False)

    res = client.post(
        f"orders-incoming/{order.code}/items/{item.pk}/putaway",
        json={"new_location_code": new_location.code, "amount": "4"},
    )

    assert res.status_code == 200
    item.refresh_from_db()
    # the rest stays at the receiving location, so the order is not done yet
    assert item.amount == 6
    assert item.location and item.location.is_putaway
    moved = WarehouseItem.objects.get(location__code=new_location.code)
    assert moved.amount == 4
    order.refresh_from_db()
    assert order.state == InboundWarehouseOrderState.STARTED


def test_putaway_item_partial_then_rest_completes_order(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING, amount=10, is_putaway=True
    )
    item = order.items.get()
    location = WarehouseLocationFactory(is_putaway=False)

    for amount in ("4", "6"):
        res = client.post(
            f"orders-incoming/{order.code}/items/{item.pk}/putaway",
            json={"new_location_code": location.code, "amount": amount},
        )
        assert res.status_code == 200

    order.refresh_from_db()
    assert order.state == InboundWarehouseOrderState.COMPLETED


@pytest.mark.parametrize("amount", ["0", "-1", "10.01", "11"])
def test_putaway_item_invalid_amount(db, client, amount) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING, amount=10, is_putaway=True
    )
    item = order.items.get()
    new_location = WarehouseLocationFactory(is_putaway=False)

    with pytest.raises(WarehouseItemBadRequestError):
        client.post(
            f"orders-incoming/{order.code}/items/{item.pk}/putaway",
            json={"new_location_code": new_location.code, "amount": amount},
        )

    item.refresh_from_db()
    assert item.amount == 10
    assert item.location and item.location.is_putaway


def test_putaway_item_full_amount_moves_whole_item(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING, amount=10, is_putaway=True
    )
    item = order.items.get()
    new_location = WarehouseLocationFactory(is_putaway=False)

    res = client.post(
        f"orders-incoming/{order.code}/items/{item.pk}/putaway",
        json={"new_location_code": new_location.code, "amount": "10"},
    )

    assert res.status_code == 200
    item.refresh_from_db()
    assert item.location == new_location


def test_putaway_serialized_item_rejects_partial_amount(db, client) -> None:
    order = InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING)
    item: WarehouseItem = WarehouseItemFactory(  # type: ignore
        order_in=order,
        tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
        amount=10,
        location=WarehouseLocationFactory(is_putaway=True),
    )
    new_location = WarehouseLocationFactory(is_putaway=False)

    with pytest.raises(WarehouseItemBadRequestError):
        client.post(
            f"orders-incoming/{order.code}/items/{item.pk}/putaway",
            json={"new_location_code": new_location.code, "amount": "3"},
        )

    item.refresh_from_db()
    assert item.amount == 10


def test_putaway_item_invalid_state(db, client) -> None:
    order = InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.DRAFT)
    item: WarehouseItem = WarehouseItemFactory(order_in=order)  # type: ignore
    new_location = WarehouseLocationFactory()

    with pytest.raises(WarehouseGenericError):
        client.post(
            f"orders-incoming/{order.code}/items/{item.pk}/putaway",
            json={"new_location_code": new_location.code},
        )


def test_putaway_item_merge(db, client) -> None:
    order = InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING)
    item_to_move: WarehouseItem = WarehouseItemFactory(order_in=order)  # type: ignore
    InboundOrderItemFactory(order=order.order, stock_product=item_to_move.stock_product)
    original_amount = item_to_move.amount

    new_location = WarehouseLocationFactory()
    existing_item: WarehouseItem = WarehouseItemFactory(  # type: ignore
        location=new_location,
        stock_product=item_to_move.stock_product,
    )
    existing_amount = existing_item.amount

    res = client.post(
        f"orders-incoming/{order.code}/items/{item_to_move.pk}/putaway",
        json={"new_location_code": new_location.code},
    )

    assert res.status_code == 200

    with pytest.raises(WarehouseItem.DoesNotExist):
        WarehouseItem.objects.get(pk=item_to_move.pk)

    existing_item.refresh_from_db()
    assert existing_item.amount == existing_amount + original_amount


def test_get_locations_filter_by_stock_product(db, client) -> None:
    location_with_item = WarehouseLocationFactory()
    WarehouseLocationFactory()  # without item
    item = WarehouseItemFactory(location=location_with_item)
    stock_product = cast(StockProduct, item.stock_product)

    res = client.get(f"/locations?stock_product_code={stock_product.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    assert data[0]["code"] == location_with_item.code


def test_get_locations_stock_amount_sums_only_filtered_product(db, client) -> None:
    location = WarehouseLocationFactory()
    other_location = WarehouseLocationFactory()
    item = WarehouseItemFactory(location=location, amount=Decimal("3"))
    stock_product = cast(StockProduct, item.stock_product)
    WarehouseItemFactory(
        location=location, stock_product=stock_product, amount=Decimal("4")
    )
    WarehouseItemFactory(location=location, amount=Decimal("100"))  # other product
    WarehouseItemFactory(location=other_location, amount=Decimal("100"))

    res = client.get(f"/locations?stock_product_code={stock_product.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert [d["code"] for d in data] == [location.code]
    assert data[0]["stock_amount"] == 7
    assert data[0]["unit_of_measure"] == stock_product.unit_of_measure.name


@pytest.mark.parametrize("is_putaway", [True, False])
def test_get_locations_stock_includes_putaway_locations(db, client, is_putaway) -> None:
    location = WarehouseLocationFactory(is_putaway=is_putaway)
    item = WarehouseItemFactory(location=location)
    stock_product = cast(StockProduct, item.stock_product)

    res = client.get(f"/locations?stock_product_code={stock_product.code}")

    data = res.json()["data"]
    assert [(d["code"], d["is_putaway"]) for d in data] == [(location.code, is_putaway)]


def test_get_locations_without_stock_filter_has_no_amount(db, client) -> None:
    location = WarehouseLocationFactory()
    WarehouseItemFactory(location=location)

    data = client.get("/locations").json()["data"]

    assert data[0]["stock_amount"] is None


def test_get_locations_unknown_stock_product_is_empty(db, client) -> None:
    WarehouseItemFactory()

    res = client.get("/locations?stock_product_code=nope")

    assert res.json()["data"] == []


def test_get_warehouse_item_detail(db, client) -> None:
    item = WarehouseItemFactory.it()
    destination = WarehouseLocationFactory.it()

    created_log = audit_service.add_entry(
        obj=item,
        action=AuditAction.UPDATE,
        reason=AuditMessages.CORRECTED_QUANTITY.CS,
    )
    movement = WarehouseMovement.objects.create(
        location_from=item.location,
        location_to=destination,
        stock_product=item.stock_product,
        amount=item.amount,
        item=item,
    )
    now = timezone.now()
    WarehouseMovement.objects.filter(pk=movement.pk).update(moved_at=now)
    AuditLog.objects.filter(pk=created_log.pk).update(created=now - timedelta(hours=1))  # type: ignore

    res = client.get(f"items/{item.pk}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["id"] == item.pk
    assert data["product"]["code"] == item.stock_product.code
    assert item.location
    assert data["location"]["code"] == item.location.code
    assert len(data["audits"]) == 2
    assert data["audits"][0]["source"] == "movement"
    assert data["audits"][0]["action"] == AuditAction.TRANSITION
    assert data["audits"][1]["source"] == "audit"
    assert data["audits"][1]["action"] == AuditAction.UPDATE


def test_get_warehouse_item_detail_not_found(db, client) -> None:
    with pytest.raises(WarehouseItemNotFoundError):
        client.get("items/999999")


def test_get_inbound_warehouse_order_includes_movements_desc(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING
    )
    item = order.items.first()
    assert item
    location_a = WarehouseLocationFactory.it()
    location_b = WarehouseLocationFactory.it()

    older = WarehouseMovement.objects.create(
        location_from=location_a,
        location_to=location_b,
        inbound_order_code=order,
        stock_product=item.stock_product,
        amount=1,
        item=item,
    )
    newer = WarehouseMovement.objects.create(
        location_from=location_b,
        location_to=location_a,
        inbound_order_code=order,
        stock_product=item.stock_product,
        amount=2,
        item=item,
    )
    now = timezone.now()
    WarehouseMovement.objects.filter(pk=older.pk).update(
        moved_at=now - timedelta(hours=1)
    )
    WarehouseMovement.objects.filter(pk=newer.pk).update(moved_at=now)

    res = client.get(f"orders-incoming/{order.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    movements = data["movements"]
    assert len(movements) == 2
    assert movements[0]["amount"] == 2.0
    assert movements[1]["amount"] == 1.0
    assert movements[0]["stock_product"]["code"] == item.stock_product.code
    assert movements[0]["item"]["id"] == item.pk
    assert movements[0]["location_from_code"] == location_b.code
    assert movements[0]["location_to_code"] == location_a.code


def test_get_inbound_warehouse_order_audits(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING
    )
    item = order.items.first()
    assert item
    location_a = WarehouseLocationFactory.it()
    location_b = WarehouseLocationFactory.it()

    audit_log = audit_service.add_entry(
        order,
        action=AuditAction.UPDATE,
        reason=AuditMessages.WAREHOUSE_ORDER_ADJUSTED.CS,
    )
    movement = WarehouseMovement.objects.create(
        location_from=location_a,
        location_to=location_b,
        inbound_order_code=order,
        stock_product=item.stock_product,
        amount=1,
        item=item,
    )

    now = timezone.now()
    AuditLog.objects.filter(pk=audit_log.pk).update(created=now - timedelta(hours=1))  # type: ignore
    WarehouseMovement.objects.filter(pk=movement.pk).update(moved_at=now)

    res = client.get(f"orders-incoming/{order.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 2
    assert data[0]["source"] == "movement"
    assert data[0]["action"] == AuditAction.TRANSITION
    assert data[1]["source"] == "audit"
    assert data[1]["action"] == AuditAction.UPDATE


def test_get_inbound_warehouse_order_audits_formats_transition_state_labels(
    db, client
) -> None:
    order = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)

    audit_service.add_entry(
        order,
        action=AuditAction.TRANSITION,
        reason=AuditMessages.WAREHOUSE_ORDER_STATE_CHANGED.CS.format(
            old_state=InboundWarehouseOrderState.DRAFT,
            new_state=InboundWarehouseOrderState.PENDING,
        ),
        changes={
            "state": {
                "old": InboundWarehouseOrderState.DRAFT,
                "new": InboundWarehouseOrderState.PENDING,
            }
        },
    )

    res = client.get(f"orders-incoming/{order.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert (
        data[0]["reason"] == "Stav skladové objednávky se změnil z 'Draft' na 'Pending'"
    )
    assert data[0]["changes"]["state"] == {"old": "Draft", "new": "Pending"}


def test_get_inbound_warehouse_order_includes_total_and_remaining_amount(
    db, client, context
) -> None:
    putaway_location = WarehouseLocationFactory(is_putaway=True)
    order = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.PENDING)
    to_be_moved_1 = WarehouseItemFactory.it(
        order_in=order, location=putaway_location, amount=10
    )
    to_be_moved_2 = WarehouseItemFactory.it(
        order_in=order, location=putaway_location, amount=10
    )

    InboundOrderItemFactory(
        order=order.order, stock_product=to_be_moved_1.stock_product, amount=10
    )
    InboundOrderItemFactory(
        order=order.order, stock_product=to_be_moved_2.stock_product, amount=10
    )
    new_location = WarehouseLocationFactory.it(is_putaway=False)

    res = client.get(f"orders-incoming/{order.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total_amount"] == 20.0
    assert data["remaining_amount"] == 20.0

    warehouse_service.putaway_item(
        item_id=to_be_moved_1.pk,
        warehouse_order_code=order.code,
        new_location_code=new_location.code,
        context=context,
    )

    res = client.get(f"orders-incoming/{order.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total_amount"] == 20.0
    assert data["remaining_amount"] == 10.0


def test_get_inbound_warehouse_orders_list_includes_movements(db, client) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING
    )
    item = order.items.first()
    assert item
    src = WarehouseLocationFactory.it()
    dst = WarehouseLocationFactory.it()

    WarehouseMovement.objects.create(
        location_from=src,
        location_to=dst,
        inbound_order_code=order,
        stock_product=item.stock_product,
        amount=3,
        item=item,
    )

    res = client.get("orders-incoming")

    assert res.status_code == 200
    rows = res.json()["data"]
    matching = [row for row in rows if row["code"] == order.code]
    assert len(matching) == 1
    assert len(matching[0]["movements"]) == 1
    movement = matching[0]["movements"][0]
    assert movement["amount"] == 3


def test_transition_inbound_order_from_in_transit_to_draft_creates_items(db, client):
    receiving_location = WarehouseLocationFactory(is_putaway=True)
    inbound_order = InboundOrderFactory()
    InboundOrderItemFactory.create_batch(2, order=inbound_order)
    warehouse_order = InboundWarehouseOrderFactory(
        order=inbound_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
    )

    res = client.post(
        f"orders-incoming/{warehouse_order.code}/transition",
        json={"location_code": receiving_location.code},
    )

    assert res.status_code == 200
    warehouse_order.refresh_from_db()
    assert warehouse_order.state == InboundWarehouseOrderState.DRAFT
    assert warehouse_order.order_items.count() == 2
    assert warehouse_order.pickup_location.code == receiving_location.code


def test_transition_inbound_order_from_draft_to_pending_recalculates_purchase_price(
    db, client
):
    product = StockProductFactory.it(purchase_price=Decimal("10.00"))
    WarehouseItemFactory(
        stock_product=product,
        amount=Decimal("5.00"),
        order_in=InboundWarehouseOrderFactory(
            state=InboundWarehouseOrderState.COMPLETED
        ),
        location=WarehouseLocationFactory(is_putaway=False),
    )
    warehouse_order = InboundWarehouseOrderFactory.create_complete(
        product=product,
        amount=Decimal("3.00"),
        unit_price=Decimal("20.00"),
        state=InboundWarehouseOrderState.DRAFT,
    )

    res = client.post(
        f"orders-incoming/{warehouse_order.code}/transition",
        json={},
    )

    assert res.status_code == 200
    product.refresh_from_db()
    warehouse_order.refresh_from_db()
    assert product.purchase_price == Decimal("13.75")
    assert warehouse_order.state == InboundWarehouseOrderState.PENDING


def test_get_inbound_warehouse_order_marks_draft_order_items_pending(
    db, client
) -> None:
    order = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    order_item = InboundWarehouseOrderItemFactory.it(warehouse_order=order)

    res = client.get(f"orders-incoming/{order.code}")

    assert res.status_code == 200
    payload = res.json()["data"]
    returned_item = next(
        item for item in payload["order_items"] if item["id"] == order_item.pk
    )
    assert returned_item["pending"] is True


def test_get_inbound_warehouse_order_marks_tracked_stored_order_item_done(
    db, client
) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING,
        is_putaway=False,
    )
    order_item = order.order_items.first()
    warehouse_item = order.items.first()
    assert order_item is not None
    assert warehouse_item is not None

    order_item.tracking_level = TrackingLevel.BATCH
    order_item.save(update_fields=["tracking_level"])
    warehouse_item.tracking_level = TrackingLevel.BATCH
    warehouse_item.save(update_fields=["tracking_level"])

    res = client.get(f"orders-incoming/{order.code}")

    assert res.status_code == 200
    payload = res.json()["data"]
    returned_item = next(
        item for item in payload["order_items"] if item["id"] == order_item.pk
    )
    assert returned_item["pending"] is False


def test_get_inbound_warehouse_order_marks_fungible_order_item_without_live_link_done(
    db, client
) -> None:
    order = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.PENDING)
    order_item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=order,
        tracking_level=TrackingLevel.FUNGIBLE,
    )

    res = client.get(f"orders-incoming/{order.code}")

    assert res.status_code == 200
    payload = res.json()["data"]
    returned_item = next(
        item for item in payload["order_items"] if item["id"] == order_item.pk
    )
    assert returned_item["pending"] is False


@pytest.mark.parametrize(
    "tracking_level", [TrackingLevel.FUNGIBLE, TrackingLevel.BATCH]
)
@pytest.mark.parametrize("target_is_putaway", [True, False])
@pytest.mark.parametrize("partial", [True, False])
@pytest.mark.parametrize("merge", [True, False])
def test_inbound_order_item_pending_follows_putaway_location(
    db, client, tracking_level, target_is_putaway, partial, merge
) -> None:
    order = InboundWarehouseOrderFactory.create_complete(
        state=InboundWarehouseOrderState.PENDING, amount=10, is_putaway=True
    )
    order_item = order.order_items.get()
    warehouse_item = order.items.get()
    for obj in (order_item, warehouse_item):
        obj.tracking_level = tracking_level
        obj.save(update_fields=["tracking_level"])
    target = WarehouseLocationFactory(is_putaway=target_is_putaway)
    if merge:
        WarehouseItemFactory(
            location=target,
            stock_product=warehouse_item.stock_product,
            tracking_level=tracking_level,
            package_type=warehouse_item.package_type,
        )

    res = client.post(
        f"orders-incoming/{order.code}/items/{warehouse_item.pk}/putaway",
        json={"new_location_code": target.code, "amount": "4" if partial else "10"},
    )
    assert res.status_code == 200

    res = client.get(f"orders-incoming/{order.code}")
    rows = [i for i in res.json()["data"]["order_items"] if i["id"] == order_item.pk]
    assert rows
    # pending while the remainder or the (unmerged) moved goods sit in putaway;
    # a full merge deletes the source row, so no linked item is left
    expected = partial or (target_is_putaway and not merge)
    assert all(row["pending"] is expected for row in rows)


def test_transition_inbound_order_from_in_transit_to_draft_requires_location(
    db, client
):
    inbound_order = InboundOrderFactory()
    InboundOrderItemFactory.create_batch(1, order=inbound_order)
    warehouse_order = InboundWarehouseOrderFactory(
        order=inbound_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
    )

    with pytest.raises(WarehouseGenericError):
        client.post(
            f"orders-incoming/{warehouse_order.code}/transition",
            json={},
        )


def test_transition_inbound_order_arrival_with_unknown_location_changes_nothing(
    db, client
):
    inbound_order = InboundOrderFactory()
    InboundOrderItemFactory.create_batch(1, order=inbound_order)
    warehouse_order = InboundWarehouseOrderFactory(
        order=inbound_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
    )

    with pytest.raises(WarehouseLocation.DoesNotExist):
        client.post(
            f"orders-incoming/{warehouse_order.code}/transition",
            json={"location_code": "NOPE"},
        )

    warehouse_order.refresh_from_db()
    assert warehouse_order.state == InboundWarehouseOrderState.IN_TRANSIT
    assert warehouse_order.order_items.count() == 0


def test_transition_inbound_order_arrival_cannot_be_confirmed_twice(db, client):
    receiving_location = WarehouseLocationFactory(is_putaway=True)
    inbound_order = InboundOrderFactory()
    InboundOrderItemFactory.create_batch(1, order=inbound_order)
    warehouse_order = InboundWarehouseOrderFactory(
        order=inbound_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
    )
    url = f"orders-incoming/{warehouse_order.code}/transition"
    client.post(url, json={"location_code": receiving_location.code})

    # the order is already a draft now - a second tap on a stale screen is rejected
    with pytest.raises(WarehouseGenericError, match="already been confirmed"):
        client.post(url, json={"location_code": receiving_location.code})

    warehouse_order.refresh_from_db()
    assert warehouse_order.state == InboundWarehouseOrderState.DRAFT
    assert warehouse_order.order_items.count() == 1


def test_transition_inbound_order_from_pending_is_disallowed(db, client):
    warehouse_order = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )

    with pytest.raises(WarehouseGenericError, match="Unsupported transition"):
        client.post(
            f"orders-incoming/{warehouse_order.code}/transition",
            json={},
        )


def test_transition_inbound_order_from_draft_without_weight_returns_400(db, client):
    product = StockProductFactory.it(unit_weight=Decimal("0"))
    warehouse_order = InboundWarehouseOrderFactory.create_complete(
        product=product,
        amount=Decimal("3.00"),
        unit_price=Decimal("20.00"),
        state=InboundWarehouseOrderState.DRAFT,
    )

    # the 400 mapping lives in the global API exception handler
    with pytest.raises(MissingProductWeightError, match=product.code):
        client.post(f"orders-incoming/{warehouse_order.code}/transition", json={})

    warehouse_order.refresh_from_db()
    assert warehouse_order.state == InboundWarehouseOrderState.DRAFT


@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("AA-00", ["AA-00-01"]),  # code
        ("aa-00-01", ["AA-00-01"]),  # case-insensitive code
        ("C-AA", ["AA-00-01"]),  # alias prefix
        ("c-aa-00-01", ["AA-00-01"]),  # case-insensitive full alias
        ("  C-AA-00-01 ", ["AA-00-01"]),  # whitespace
        ("-00-", ["AA-00-01", "BB-00-02"]),  # matches both codes and aliases
        ("ZZ", []),
        ("", ["AA-00-01", "BB-00-02"]),
    ],
)
def test_get_locations_search_matches_code_and_alias(
    db, client, term, expected
) -> None:
    WarehouseLocationFactory.it(code="AA-00-01", code_alias="C-AA-00-01")
    WarehouseLocationFactory.it(code="BB-00-02", code_alias="legacy-BB-00-02")

    res = client.get(f"/locations?search_term={quote(term)}")

    assert res.status_code == 200
    assert sorted(loc["code"] for loc in res.json()["data"]) == expected


def test_get_locations_exposes_code_alias(db, client) -> None:
    WarehouseLocationFactory.it(code="AA-00-01", code_alias="C-AA-00-01 old")

    res = client.get("/locations")

    assert res.json()["data"][0]["code_alias"] == "C-AA-00-01 old"


@pytest.mark.parametrize("scanned", ["AA-00-01", "C-AA-00-01", "c-aa-00-01"])
def test_get_location_detail_by_code_or_alias(db, client, scanned) -> None:
    WarehouseLocationFactory.it(code="AA-00-01", code_alias="C-AA-00-01")

    res = client.get(f"/locations/{scanned}")

    assert res.status_code == 200
    assert res.json()["data"]["code"] == "AA-00-01"


@pytest.mark.parametrize("scanned", ["C-RCV-01", "c-rcv-01", " C-RCV-01 "])
def test_transition_inbound_order_arrival_by_location_alias(db, client, scanned):
    WarehouseLocationFactory.it(code="RCV-01", code_alias="C-RCV-01", is_putaway=True)
    inbound_order = InboundOrderFactory()
    InboundOrderItemFactory.create_batch(1, order=inbound_order)
    warehouse_order = InboundWarehouseOrderFactory(
        order=inbound_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
    )

    res = client.post(
        f"orders-incoming/{warehouse_order.code}/transition",
        json={"location_code": scanned},
    )

    assert res.status_code == 200
    warehouse_order.refresh_from_db()
    assert warehouse_order.state == InboundWarehouseOrderState.DRAFT
    assert warehouse_order.order_items.count() == 1


@pytest.mark.parametrize(
    ("source", "parts"),
    [
        ("0.3", [0.15, 0.15]),
        ("0.3", [0.1, 0.1, 0.1]),
    ],
)
def test_track_inbound_order_item_leaves_no_float_dust_row(
    db, client, source, parts
) -> None:
    order = InboundWarehouseOrderFactory.it()
    product = StockProductFactory.it()
    order_item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=order,
        stock_product=product,
        amount=Decimal(source),
        tracking_level=TrackingLevel.FUNGIBLE,
    )
    to_be_added = [
        json.loads(
            WarehouseItemSchema(
                id=-1,
                unit_of_measure=product.unit_of_measure.name,
                created=timezone.now(),
                changed=timezone.now(),
                product=product_orm_to_schema(product),
                location=location_orm_to_schema(WarehouseLocationFactory.it()),
                amount=amount,
                package=None,
                tracking_level=TrackingLevel.FUNGIBLE,
            ).model_dump_json()
        )
        for amount in parts
    ]

    res = client.post(
        f"orders-incoming/{order.code}/order-items/{order_item.pk}/track",
        json={"to_be_added": to_be_added},
    )

    assert res.status_code == 200, res.content
    items = res.json()["data"]["order_items"]
    assert len(items) == len(parts)
    assert all(Decimal(str(i["amount"])) > 0 for i in items)
    assert not InboundWarehouseOrderItem.objects.filter(pk=order_item.pk).exists()
