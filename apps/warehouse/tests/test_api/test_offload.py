"""Tests for the offload-to-child-order feature."""

from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.orders import InboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    InboundWarehouseOrderItem,
    InboundWarehouseOrderState,
    WarehouseItem,
)
from apps.warehouse.tests.factories.order import InboundOrderFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    InboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


# ---------------------------------------------------------------------------
# create_child_warehouse_order
# ---------------------------------------------------------------------------


def test_create_child_order_creates_new_order(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)

    child = warehouse_service.create_child_warehouse_order(parent.code, context)

    assert child.pk is not None
    assert child.primary_order == parent
    assert child.order == parent.order
    assert child.state == InboundWarehouseOrderState.DRAFT


def test_create_child_order_links_same_inbound_order(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)

    child = warehouse_service.create_child_warehouse_order(parent.code, context)

    assert child.order_id == parent.order_id


def test_create_child_order_generates_unique_code(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)

    child = warehouse_service.create_child_warehouse_order(parent.code, context)

    assert child.code != parent.code
    assert InboundWarehouseOrder.objects.filter(code=child.code).exists()


def test_create_child_order_inherits_pickup_location(db, context) -> None:
    from apps.warehouse.tests.factories.warehouse import WarehouseLocationFactory

    pickup = WarehouseLocationFactory()
    parent = InboundWarehouseOrderFactory.it(
        state=InboundWarehouseOrderState.DRAFT, pickup_location=pickup
    )

    child = warehouse_service.create_child_warehouse_order(parent.code, context)

    assert child.pickup_location == pickup


# ---------------------------------------------------------------------------
# offload_items_to_child_order (DRAFT mode — operates on InboundWarehouseOrderItem)
# ---------------------------------------------------------------------------


def test_offload_full_item_moves_to_child(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("10")
    )

    warehouse_service.offload_items_to_child_order(
        parent_code=parent.code,
        items=[(item.pk, Decimal("10"))],
        context=context,
    )

    item.refresh_from_db()
    assert item.warehouse_order != parent
    child = item.warehouse_order
    assert child is not None
    assert child.primary_order == parent


def test_offload_partial_amount_splits_item(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("10")
    )

    warehouse_service.offload_items_to_child_order(
        parent_code=parent.code,
        items=[(item.pk, Decimal("3"))],
        context=context,
    )

    item.refresh_from_db()
    assert item.amount == Decimal("7")
    assert item.warehouse_order == parent

    child_item = InboundWarehouseOrderItem.objects.get(
        stock_product=item.stock_product,
        amount=Decimal("3"),
        warehouse_order__primary_order=parent,
    )
    assert child_item.warehouse_order.primary_order == parent


def test_offload_reuses_existing_draft_child(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    child = InboundWarehouseOrderFactory.it(
        order=parent.order,
        primary_order=parent,
        state=InboundWarehouseOrderState.DRAFT,
    )
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("5")
    )

    warehouse_service.offload_items_to_child_order(
        parent_code=parent.code,
        items=[(item.pk, Decimal("5"))],
        context=context,
    )

    item.refresh_from_db()
    assert item.warehouse_order == child
    # No new child order was created
    assert parent.derived_orders.count() == 1


def test_offload_exceeds_amount_raises(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("5")
    )

    with pytest.raises(WarehouseGenericError):
        warehouse_service.offload_items_to_child_order(
            parent_code=parent.code,
            items=[(item.pk, Decimal("99"))],
            context=context,
        )


def test_offload_multiple_items(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item1 = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("4")
    )
    item2 = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("8")
    )

    warehouse_service.offload_items_to_child_order(
        parent_code=parent.code,
        items=[(item1.pk, Decimal("4")), (item2.pk, Decimal("2"))],
        context=context,
    )

    item1.refresh_from_db()
    item2.refresh_from_db()
    # item1 fully offloaded to child
    assert item1.warehouse_order != parent
    child = item1.warehouse_order
    # item2 partially offloaded – original row still in parent
    assert item2.warehouse_order == parent
    assert item2.amount == Decimal("6")
    # The split piece went to the same child
    offloaded2 = InboundWarehouseOrderItem.objects.get(
        stock_product=item2.stock_product,
        warehouse_order=child,
    )
    assert offloaded2.amount == Decimal("2")


# ---------------------------------------------------------------------------
# API endpoint
# ---------------------------------------------------------------------------


def test_api_offload_returns_updated_parent_order(db, client) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("10")
    )

    res = client.post(
        f"orders-incoming/{parent.code}/offload",
        json={"items": [{"item_id": item.pk, "amount": 10}]},
    )

    assert res.status_code == 200
    data = res.json()
    assert data["data"]["code"] == parent.code


def test_api_offload_partial(db, client) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("20")
    )

    res = client.post(
        f"orders-incoming/{parent.code}/offload",
        json={"items": [{"item_id": item.pk, "amount": 5}]},
    )

    assert res.status_code == 200
    item.refresh_from_db()
    assert item.amount == Decimal("15")


def test_api_offload_bad_amount_returns_error(db, client) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("5")
    )

    with pytest.raises(WarehouseGenericError):
        client.post(
            f"orders-incoming/{parent.code}/offload",
            json={"items": [{"item_id": item.pk, "amount": 999}]},
        )


# ---------------------------------------------------------------------------
# Schema: parent/child codes visible in responses
# ---------------------------------------------------------------------------


def test_warehouse_order_schema_includes_child_codes(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    child = warehouse_service.create_child_warehouse_order(parent.code, context)

    schema = warehouse_service.get_inbound_warehouse_order(parent.code)

    assert child.code in [o.code for o in schema.child_orders]
    assert schema.parent_order is None


def test_warehouse_order_schema_includes_parent_code(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    child = warehouse_service.create_child_warehouse_order(parent.code, context)

    child_schema = warehouse_service.get_inbound_warehouse_order(child.code)

    assert child_schema.parent_order
    assert child_schema.parent_order.code == parent.code


# ---------------------------------------------------------------------------
# Auto-completion of emptied warehouse orders
# ---------------------------------------------------------------------------


def _confirmed_parent(
    state: InboundWarehouseOrderState, amounts: list[int], **kwargs
) -> tuple[InboundWarehouseOrder, list[WarehouseItem]]:
    inbound = InboundOrderFactory.it(state=InboundOrderState.PUTAWAY)
    parent = InboundWarehouseOrderFactory.it(order=inbound, state=state, **kwargs)
    location = WarehouseLocationFactory(is_putaway=True)
    items = [
        WarehouseItemFactory.it(order_in=parent, amount=Decimal(a), location=location)
        for a in amounts
    ]
    return parent, items


@pytest.mark.parametrize(
    "state",
    [InboundWarehouseOrderState.PENDING, InboundWarehouseOrderState.STARTED],
)
def test_offload_all_items_completes_parent_and_inbound_order(
    db, context, state
) -> None:
    parent, items = _confirmed_parent(state, [5, 7])

    warehouse_service.offload_items_to_child_order(
        parent.code,
        [(items[0].pk, Decimal("5")), (items[1].pk, Decimal("7"))],
        context,
    )

    parent.refresh_from_db()
    assert parent.state == InboundWarehouseOrderState.COMPLETED
    # child stays open and carries the items -> inbound order is not completed
    child = parent.derived_orders.get()
    assert child.state == InboundWarehouseOrderState.PENDING
    assert child.items.count() == 2
    assert parent.order is not None
    parent.order.refresh_from_db()
    assert parent.order.state == InboundOrderState.PUTAWAY


def test_offload_partial_keeps_parent_open(db, context) -> None:
    parent, items = _confirmed_parent(InboundWarehouseOrderState.PENDING, [10, 4])

    warehouse_service.offload_items_to_child_order(
        parent.code,
        [(items[0].pk, Decimal("10")), (items[1].pk, Decimal("1"))],
        context,
    )

    parent.refresh_from_db()
    assert parent.state == InboundWarehouseOrderState.PENDING
    assert parent.items.count() == 1


def test_offload_draft_does_not_complete_parent(db, context) -> None:
    parent = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.DRAFT)
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("5")
    )

    warehouse_service.offload_items_to_child_order(
        parent.code, [(item.pk, Decimal("5"))], context
    )

    parent.refresh_from_db()
    assert parent.state == InboundWarehouseOrderState.DRAFT


def test_confirm_emptied_draft_completes_order(db, context) -> None:
    inbound = InboundOrderFactory.it(state=InboundOrderState.RECEIVING)
    parent = InboundWarehouseOrderFactory.it(
        order=inbound,
        state=InboundWarehouseOrderState.DRAFT,
        pickup_location=WarehouseLocationFactory(is_putaway=True),
    )
    item = InboundWarehouseOrderItemFactory.it(
        warehouse_order=parent, amount=Decimal("5")
    )
    warehouse_service.offload_items_to_child_order(
        parent.code, [(item.pk, Decimal("5"))], context
    )

    warehouse_service.confirm_draft(parent.code, context)

    parent.refresh_from_db()
    assert parent.state == InboundWarehouseOrderState.COMPLETED
    # the child draft is still open
    inbound.refresh_from_db()
    assert inbound.state == InboundOrderState.PUTAWAY


def test_confirm_emptied_draft_completes_inbound_order_without_open_siblings(
    db, context
) -> None:
    inbound = InboundOrderFactory.it(state=InboundOrderState.RECEIVING)
    parent = InboundWarehouseOrderFactory.it(
        order=inbound,
        state=InboundWarehouseOrderState.DRAFT,
        pickup_location=WarehouseLocationFactory(is_putaway=True),
    )

    warehouse_service.confirm_draft(parent.code, context)

    parent.refresh_from_db()
    inbound.refresh_from_db()
    assert parent.state == InboundWarehouseOrderState.COMPLETED
    assert inbound.state == InboundOrderState.COMPLETED


@pytest.mark.parametrize(
    "state",
    [
        InboundWarehouseOrderState.DRAFT,
        InboundWarehouseOrderState.COMPLETED,
        InboundWarehouseOrderState.CANCELLED,
    ],
)
def test_complete_if_empty_ignores_other_states(db, context, state) -> None:
    order = InboundWarehouseOrderFactory.it(state=state)

    assert (
        warehouse_service.complete_inbound_order_if_empty(order.code, context) is False
    )

    order.refresh_from_db()
    assert order.state == state


def test_complete_if_empty_is_idempotent(db, context) -> None:
    order = InboundWarehouseOrderFactory.it(
        order=InboundOrderFactory.it(state=InboundOrderState.PUTAWAY),
        state=InboundWarehouseOrderState.PENDING,
    )

    assert warehouse_service.complete_inbound_order_if_empty(order.code, context)
    assert not warehouse_service.complete_inbound_order_if_empty(order.code, context)


def test_complete_if_empty_keeps_order_with_items(db, context) -> None:
    order, _ = _confirmed_parent(InboundWarehouseOrderState.PENDING, [3])

    assert not warehouse_service.complete_inbound_order_if_empty(order.code, context)

    order.refresh_from_db()
    assert order.state == InboundWarehouseOrderState.PENDING


def test_api_offload_all_items_returns_completed_parent(db, client) -> None:
    parent, items = _confirmed_parent(InboundWarehouseOrderState.PENDING, [6])

    res = client.post(
        f"orders-incoming/{parent.code}/offload",
        json={"items": [{"item_id": items[0].pk, "amount": 6}]},
    )

    assert res.status_code == 200
    assert res.json()["data"]["state"] == "completed"


def test_api_offload_partial_returns_open_parent(db, client) -> None:
    parent, items = _confirmed_parent(InboundWarehouseOrderState.PENDING, [6])

    res = client.post(
        f"orders-incoming/{parent.code}/offload",
        json={"items": [{"item_id": items[0].pk, "amount": 2}]},
    )

    assert res.status_code == 200
    assert res.json()["data"]["state"] == "pending"
