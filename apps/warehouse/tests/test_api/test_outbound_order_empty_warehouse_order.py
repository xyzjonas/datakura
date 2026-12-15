import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.outbound_orders import routes
from apps.warehouse.core.services.outbound_common import has_completed_warehouse_order
from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState as VState
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseOrderOutFactory,
)


def _row(order, v_order, *, picked=False, amount=4):
    product = StockProductFactory()
    item = OutboundOrderItemFactory.it(
        order=order, stock_product=product, amount=amount, total_price=40
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=v_order,
        source_order_item=item,
        stock_product=product,
        amount=amount,
        warehouse_item=(
            WarehouseItemFactory.it(stock_product=product, amount=amount)
            if picked
            else None
        ),
    )
    return item


def _payload(item, amount):
    return {
        "product_code": item.stock_product.code,
        "product_name": item.stock_product.name,
        "amount": amount,
        "total_price": 10,
        "index": item.index,
    }


def _remove(client, order, item):
    return client.delete(f"/{order.code}/items/{item.index}")


@pytest.mark.parametrize(
    "state, expected",
    [
        (VState.PENDING, VState.CANCELLED),
        (VState.STARTED, VState.CANCELLED),
        (VState.DRAFT, VState.CANCELLED),
    ],
)
def test_last_row_removed_cancels_warehouse_order(db, state, expected) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=state)
    item = _row(order, v_order)

    assert _remove(client, order, item).status_code == 200

    v_order.refresh_from_db()
    order.refresh_from_db()
    assert v_order.state == expected
    assert order.state == OutboundOrderState.PICKING


def test_one_of_several_rows_removed_keeps_warehouse_order(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=VState.PENDING)
    first = _row(order, v_order)
    _row(order, v_order)

    assert _remove(client, order, first).status_code == 200

    v_order.refresh_from_db()
    assert v_order.state == VState.PENDING
    assert v_order.order_items.count() == 1


def test_remaining_rows_all_picked_completes_warehouse_order(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=VState.STARTED)
    _row(order, v_order, picked=True)
    pending = _row(order, v_order)

    assert _remove(client, order, pending).status_code == 200

    v_order.refresh_from_db()
    assert v_order.state == VState.COMPLETED


def test_lowering_amount_to_picked_quantity_completes_warehouse_order(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=VState.STARTED)
    product = StockProductFactory()
    item = OutboundOrderItemFactory.it(
        order=order, stock_product=product, amount=4, total_price=40
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=v_order,
        source_order_item=item,
        stock_product=product,
        amount=2,
        warehouse_item=WarehouseItemFactory.it(stock_product=product, amount=2),
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=v_order,
        source_order_item=item,
        stock_product=product,
        amount=2,
    )

    response = client.put(f"/{order.code}/items/{item.index}", json=_payload(item, 2))

    assert response.status_code == 200
    v_order.refresh_from_db()
    assert v_order.state == VState.COMPLETED
    assert v_order.order_items.count() == 1


def test_emptied_child_warehouse_order_is_cancelled(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    parent = WarehouseOrderOutFactory.it(order=order, state=VState.COMPLETED)
    _row(order, parent, picked=True)
    child = WarehouseOrderOutFactory.it(
        order=order, state=VState.PENDING, primary_order=parent
    )
    item = _row(order, child)

    assert _remove(client, order, item).status_code == 200

    child.refresh_from_db()
    parent.refresh_from_db()
    assert child.state == VState.CANCELLED
    assert parent.state == VState.COMPLETED


@pytest.mark.parametrize("state", [VState.COMPLETED, VState.CANCELLED])
def test_finished_warehouse_order_is_never_touched(db, state) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=state)
    item = _row(order, v_order)

    assert _remove(client, order, item).status_code == 200

    v_order.refresh_from_db()
    assert v_order.state == state


def test_readd_item_after_cancelled_warehouse_order_creates_new_one(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=VState.PENDING)
    item = _row(order, v_order)
    assert _remove(client, order, item).status_code == 200
    product = StockProductFactory.it()

    response = client.post(
        f"/{order.code}/items",
        json={
            "product_code": product.code,
            "product_name": product.name,
            "amount": 2,
            "total_price": 20,
            "index": 0,
        },
    )

    assert response.status_code == 200
    v_order.refresh_from_db()
    assert v_order.state == VState.CANCELLED
    open_orders = order.warehouse_orders.exclude(state=VState.CANCELLED)
    assert open_orders.count() == 1
    assert open_orders.get().order_items.count() == 1


def test_removing_non_physical_item_does_not_touch_warehouse_order(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    v_order = WarehouseOrderOutFactory.it(order=order, state=VState.PENDING)
    _row(order, v_order)
    service = StockProductFactory.it(type__non_physical=True)
    fee = OutboundOrderItemFactory.it(order=order, stock_product=service, amount=1)

    assert _remove(client, order, fee).status_code == 200

    v_order.refresh_from_db()
    assert v_order.state == VState.PENDING


def test_removing_item_of_order_without_warehouse_order(db) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.SUBMITTED)
    item = OutboundOrderItemFactory.it(order=order, amount=1)

    assert _remove(client, order, item).status_code == 200
    assert order.warehouse_orders.count() == 0


def test_cancelled_warehouse_order_does_not_block_invoicing(db) -> None:
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    WarehouseOrderOutFactory.it(order=order, state=VState.CANCELLED)
    done = WarehouseOrderOutFactory.it(order=order, state=VState.COMPLETED)
    _row(order, done, picked=True)

    assert has_completed_warehouse_order(order) is True


def test_only_cancelled_warehouse_orders_do_not_count_as_completed(db) -> None:
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    WarehouseOrderOutFactory.it(order=order, state=VState.CANCELLED)

    assert has_completed_warehouse_order(order) is False


@pytest.mark.parametrize(
    "sibling_states, expected",
    [
        ([VState.COMPLETED], OutboundOrderState.SENT),
        ([VState.COMPLETED, VState.CANCELLED], OutboundOrderState.SENT),
        ([VState.COMPLETED, VState.COMPLETED], OutboundOrderState.SENT),
        ([VState.PENDING], OutboundOrderState.PICKING),
        ([VState.STARTED, VState.COMPLETED], OutboundOrderState.PICKING),
        ([VState.CANCELLED], OutboundOrderState.PICKING),
        ([], OutboundOrderState.PICKING),
    ],
)
def test_emptied_warehouse_order_syncs_order_state(
    db, sibling_states, expected
) -> None:
    client = TestClient(routes)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    for state in sibling_states:
        sibling = WarehouseOrderOutFactory.it(order=order, state=state)
        _row(order, sibling, picked=state == VState.COMPLETED)
    open_v = WarehouseOrderOutFactory.it(order=order, state=VState.PENDING)
    item = _row(order, open_v)

    assert _remove(client, order, item).status_code == 200

    open_v.refresh_from_db()
    order.refresh_from_db()
    assert open_v.state == VState.CANCELLED
    assert order.state == expected
