"""Undo pick: item returns to its location, row reopens, quick sell row disappears"""

from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.warehouse.core.services.outbound_orders import outbound_orders_service
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.orders import OutboundOrder, OutboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderState,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    WarehouseItem,
    WarehouseLocation,
    WarehouseMovement,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)

BASE = "/api/v1"


class Api:
    def __init__(self, user: User | None = None) -> None:
        self._client = Client()
        if user is not None:
            self._client.force_login(user)

    def get(self, path: str):
        return self._client.get(f"{BASE}{path}")

    def post(self, path: str, json: dict | None = None):
        return self._client.post(
            f"{BASE}{path}", data=json or {}, content_type="application/json"
        )


@pytest.fixture
def client(user) -> Api:
    return Api(user)


@pytest.fixture
def inbound(db):
    return InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING)


def stock(product, inbound, amount, **kwargs) -> WarehouseItem:
    return WarehouseItemFactory.it(
        stock_product=product,
        order_in=inbound,
        amount=amount,
        location=WarehouseLocationFactory(is_putaway=False),
        **kwargs,
    )


def make_v(products_amounts, context) -> OutboundWarehouseOrder:
    order = OutboundOrderFactory.it(state=OutboundOrderState.SUBMITTED)
    for product, amount in products_amounts:
        OutboundOrderItemFactory(order=order, stock_product=product, amount=amount)
    outbound_orders_service.transition_order(
        order.code, context, target_state=OutboundOrderState.PICKING
    )
    return OutboundWarehouseOrder.objects.get(order=order)


def row_of(v, product) -> OutboundWarehouseOrderItem:
    return v.order_items.get(stock_product=product)


def pick(client, v, row, item, **body):
    response = client.post(
        f"/warehouse/orders-outgoing/{v.code}/order-items/{row.pk}/assign",
        json={"warehouse_item_id": item.pk, **body},
    )
    assert response.status_code == 200, response.content
    return response


def undo(client, v, row_pk):
    return client.post(
        f"/warehouse/orders-outgoing/{v.code}/order-items/{row_pk}/unassign"
    )


def preview(client, v, row_pk):
    return client.get(
        f"/warehouse/orders-outgoing/{v.code}/order-items/{row_pk}/unassign"
    )


@pytest.fixture
def picked(inbound, client, context):
    """V with two rows (so it stays open), the first one picked."""
    p1, p2 = StockProductFactory(), StockProductFactory()
    item1 = stock(p1, inbound, 10)
    stock(p2, inbound, 10)
    v = make_v([(p1, 4), (p2, 3)], context)
    row = row_of(v, p1)
    location = item1.location
    pick(client, v, row, item1)
    return v, row, item1, location


# --- happy path -------------------------------------------------------------


def test_undo_returns_item_and_reopens_row(picked, client) -> None:
    v, row, _, location = picked
    row.refresh_from_db()
    assert row.warehouse_item is not None
    picked_item = row.warehouse_item
    assert picked_item.location is None
    v.refresh_from_db()
    assert v.state == OutboundWarehouseOrderState.STARTED

    response = undo(client, v, row.pk)

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["restored_location_code"] == location.code
    assert data["location_fallback"] is False
    api_row = next(r for r in data["order"]["order_items"] if r["id"] == row.pk)
    assert api_row["warehouse_item_id"] is None
    row.refresh_from_db()
    picked_item.refresh_from_db()
    assert row.warehouse_item is None
    assert row.price_at_shipment is None
    assert row.reserved_item is None
    assert row.reserved_amount == 0
    assert not row.unavailable
    assert picked_item.location == location
    v.refresh_from_db()
    assert v.state == OutboundWarehouseOrderState.PENDING


def test_undo_writes_reverse_movement_and_audits(picked, client) -> None:
    v, row, _, location = picked
    row.refresh_from_db()
    item = row.warehouse_item

    assert undo(client, v, row.pk).status_code == 200

    reverse = WarehouseMovement.objects.filter(
        item=item, location_from__isnull=True, location_to=location
    )
    assert reverse.count() == 1
    assert reverse.get().amount == Decimal("4")
    for obj in (row, item, v):
        assert (
            AuditLog.objects.for_object(obj).filter(reason__contains=v.code).exists()
        ), obj


def test_undo_keeps_split_items_separate(inbound, client, context) -> None:
    product, other = StockProductFactory(), StockProductFactory()
    big = stock(product, inbound, 10)
    stock(other, inbound, 5)
    v = make_v([(product, 4), (other, 1)], context)
    pick(client, v, row_of(v, product), big)
    row = row_of(v, product)
    row.refresh_from_db()
    picked_split = row.warehouse_item
    assert picked_split is not None and picked_split != big

    assert undo(client, v, row.pk).status_code == 200

    big.refresh_from_db()
    picked_split.refresh_from_db()
    assert big.amount == 6
    assert picked_split.location == big.location


def test_undo_then_pick_again(picked, client) -> None:
    v, row, item, _ = picked
    row.refresh_from_db()
    picked_item = row.warehouse_item
    assert undo(client, v, row.pk).status_code == 200
    assert picked_item is not None
    pick(client, v, row, picked_item)
    row.refresh_from_db()
    assert row.warehouse_item == picked_item


# --- location fallback -------------------------------------------------------


def test_undo_falls_back_to_putaway_location(picked, client) -> None:
    v, row, _, location = picked
    row.refresh_from_db()
    item = row.warehouse_item
    putaway = WarehouseLocationFactory(is_putaway=True)
    WarehouseMovement.objects.filter(item=item, location_to__isnull=True).update(
        location_from=None
    )

    response = undo(client, v, row.pk)

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["location_fallback"] is True
    assert data["restored_location_code"] == putaway.code
    item.refresh_from_db()
    assert item.location == putaway


def test_undo_without_any_target_location_fails_atomically(picked, client) -> None:
    v, row, _, _ = picked
    row.refresh_from_db()
    item = row.warehouse_item
    WarehouseMovement.objects.filter(item=item, location_to__isnull=True).update(
        location_from=None
    )
    WarehouseLocation.objects.filter(is_putaway=True).update(is_putaway=False)

    response = undo(client, v, row.pk)

    assert response.status_code == 400
    row.refresh_from_db()
    assert row.warehouse_item == item
    item.refresh_from_db()
    assert item.location is None


# --- preview ------------------------------------------------------------------


def test_preview_shows_target_location_without_changes(picked, client) -> None:
    v, row, _, location = picked

    response = preview(client, v, row.pk)

    assert response.status_code == 200, response.content
    assert response.json()["data"] == {
        "location_code": location.code,
        "location_fallback": False,
    }
    row.refresh_from_db()
    assert row.warehouse_item is not None
    assert row.warehouse_item.location is None


def test_preview_shows_putaway_fallback(picked, client) -> None:
    v, row, _, _ = picked
    row.refresh_from_db()
    putaway = WarehouseLocationFactory(is_putaway=True)
    WarehouseMovement.objects.filter(
        item=row.warehouse_item, location_to__isnull=True
    ).update(location_from=None)

    data = preview(client, v, row.pk).json()["data"]

    assert data == {"location_code": putaway.code, "location_fallback": True}


def test_preview_matches_actual_undo(picked, client) -> None:
    v, row, _, _ = picked

    expected = preview(client, v, row.pk).json()["data"]
    actual = undo(client, v, row.pk).json()["data"]

    assert actual["restored_location_code"] == expected["location_code"]


def test_preview_unpicked_row_rejected(picked, client) -> None:
    v, _, _, _ = picked
    other = v.order_items.filter(warehouse_item__isnull=True).get()

    assert preview(client, v, other.pk).status_code == 400


def test_preview_unknown_row_or_code(picked, client) -> None:
    v, _, _, _ = picked
    assert preview(client, v, 999999).status_code == 404
    assert (
        client.get("/warehouse/orders-outgoing/NOPE/order-items/1/unassign").status_code
        == 404
    )


def test_preview_requires_login(picked) -> None:
    v, row, _, _ = picked
    assert preview(Api(), v, row.pk).status_code in (401, 403)


# --- refusals ----------------------------------------------------------------


def test_undo_unpicked_row_rejected(picked, client) -> None:
    v, _, _, _ = picked
    other = v.order_items.filter(warehouse_item__isnull=True).get()

    assert undo(client, v, other.pk).status_code == 400


@pytest.mark.parametrize(
    "state",
    [OutboundWarehouseOrderState.COMPLETED, OutboundWarehouseOrderState.CANCELLED],
)
def test_undo_rejected_for_closed_v(picked, client, state) -> None:
    v, row, _, _ = picked
    OutboundWarehouseOrder.objects.filter(pk=v.pk).update(state=state)

    assert undo(client, v, row.pk).status_code == 400

    row.refresh_from_db()
    assert row.warehouse_item is not None


@pytest.mark.parametrize(
    "state",
    [
        OutboundOrderState.SENT,
        OutboundOrderState.INVOICED,
        OutboundOrderState.CANCELLED,
    ],
)
def test_undo_rejected_when_op_past_picking(picked, client, state) -> None:
    v, row, _, _ = picked
    OutboundOrder.objects.filter(pk=v.order_id).update(state=state)

    assert undo(client, v, row.pk).status_code == 400

    row.refresh_from_db()
    assert row.warehouse_item is not None


def test_undo_row_of_another_v_not_found(picked, client, context, inbound) -> None:
    _, row, _, _ = picked
    product = StockProductFactory()
    stock(product, inbound, 5)
    other_v = make_v([(product, 1)], context)

    assert undo(client, other_v, row.pk).status_code == 404


def test_undo_unknown_row_or_code(picked, client) -> None:
    v, _, _, _ = picked
    assert undo(client, v, 999999).status_code == 404
    assert (
        client.post(
            "/warehouse/orders-outgoing/NOPE/order-items/1/unassign"
        ).status_code
        == 404
    )


def test_undo_requires_login(picked) -> None:
    v, row, _, _ = picked
    assert undo(Api(), v, row.pk).status_code in (401, 403)


def test_undo_rolls_back_on_failure(picked) -> None:
    v, row, _, _ = picked
    row.refresh_from_db()
    item = row.warehouse_item
    with mock.patch.object(
        type(warehouse_service),
        "_sync_outbound_warehouse_order_state",
        side_effect=RuntimeError("boom"),
    ):
        with pytest.raises(RuntimeError):
            warehouse_service.unassign_outbound_item(
                v.code, row.pk, mock.Mock(user_id=None)
            )
    row.refresh_from_db()
    item.refresh_from_db()
    assert row.warehouse_item == item
    assert item.location is None


def test_undo_leaves_other_rows_reservations_alone(picked, client) -> None:
    v, row, _, _ = picked
    other = v.order_items.filter(warehouse_item__isnull=True).get()
    assert other.reserved_item is not None  # untouched by the undo
    assert undo(client, v, row.pk).status_code == 200
    other.refresh_from_db()
    assert other.reserved_item is not None


# --- quick sell --------------------------------------------------------------


def start_quick(client) -> tuple[str, str]:
    customer = CustomerFactory()
    response = client.post("/orders-outgoing/quick", {"customer_code": customer.code})
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    return data["order_code"], data["warehouse_order_code"]


def quick_pick(client, v_code, item, amount):
    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": amount},
    )
    assert response.status_code == 200, response.content
    return response


def test_quick_sell_undo_removes_row_from_v_and_op(inbound, client) -> None:
    p1, p2 = StockProductFactory(), StockProductFactory()
    i1, i2 = stock(p1, inbound, 10), stock(p2, inbound, 10)
    location = i1.location
    order_code, v_code = start_quick(client)
    quick_pick(client, v_code, i1, 4)
    quick_pick(client, v_code, i2, 2)
    order = OutboundOrder.objects.get(code=order_code)
    first = order.items.get(stock_product=i1.stock_product)
    row = OutboundWarehouseOrderItem.objects.get(source_order_item=first)
    picked_item = row.warehouse_item

    response = undo(client, OutboundWarehouseOrder.objects.get(code=v_code), row.pk)

    assert response.status_code == 200, response.content
    assert not OutboundWarehouseOrderItem.objects.filter(pk=row.pk).exists()
    (remaining,) = order.items.all()
    assert remaining.stock_product == p2
    assert remaining.index == 0
    assert picked_item is not None
    picked_item.refresh_from_db()
    assert picked_item.location == location
    v = OutboundWarehouseOrder.objects.get(code=v_code)
    assert v.state == OutboundWarehouseOrderState.STARTED


def test_quick_sell_undo_last_row_keeps_v_open(inbound, client) -> None:
    product = StockProductFactory()
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)
    quick_pick(client, v_code, item, 4)
    row = OutboundWarehouseOrderItem.objects.get(warehouse_order__code=v_code)

    response = undo(client, OutboundWarehouseOrder.objects.get(code=v_code), row.pk)

    assert response.status_code == 200, response.content
    assert not OutboundOrder.objects.get(code=order_code).items.exists()
    v = OutboundWarehouseOrder.objects.get(code=v_code)
    assert v.state == OutboundWarehouseOrderState.PENDING
    # still usable
    quick_pick(client, v_code, item, 4)


def test_quick_sell_undo_rejected_once_closed(inbound, client) -> None:
    product = StockProductFactory()
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)
    quick_pick(client, v_code, item, 4)
    row = OutboundWarehouseOrderItem.objects.get(warehouse_order__code=v_code)
    v = OutboundWarehouseOrder.objects.get(code=v_code)
    assert client.post(f"/orders-outgoing/{order_code}/quick/close").status_code == 200

    assert undo(client, v, row.pk).status_code == 400
    assert OutboundWarehouseOrderItem.objects.filter(pk=row.pk).exists()
