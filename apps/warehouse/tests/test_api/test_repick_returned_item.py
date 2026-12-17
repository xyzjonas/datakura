"""An item that was shipped and came back (return receipt) can be picked again."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderState,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    WarehouseItem,
)
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)
from apps.warehouse.tests.test_api.test_quick_sell import Api, start_quick  # noqa: F401

AMOUNT = 5


@pytest.fixture
def client(user) -> Api:
    return Api(user)


@pytest.fixture
def item(db) -> WarehouseItem:
    inbound = InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING)
    return WarehouseItemFactory.it(
        stock_product=StockProductFactory(),
        order_in=inbound,
        amount=AMOUNT,
        location=WarehouseLocationFactory(is_putaway=False),
    )


def quick_pick(client, item):
    _, v_code = start_quick(client)
    return client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": AMOUNT},
    )


def make_row(**kwargs) -> OutboundWarehouseOrderItem:
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    return OutboundWarehouseOrderItemFactory.it(
        warehouse_order=WarehouseOrderOutFactory(order=order),
        source_order_item=OutboundOrderItemFactory.it(order=order),
        **kwargs,
    )


def take_back(item: WarehouseItem) -> None:
    """What a confirmed return receipt does: row is marked returned, item is in stock."""
    OutboundWarehouseOrderItem.objects.filter(
        warehouse_item=item, returned_at__isnull=True
    ).update(returned_at=timezone.now())
    item.refresh_from_db()
    item.location = WarehouseLocationFactory.it(is_putaway=False)
    item.save(update_fields=["location"])


@pytest.mark.parametrize("cycles", [1, 2, 3])
def test_returned_item_can_be_quick_sold_again_with_history_kept(
    item, client, cycles
) -> None:
    for _ in range(cycles):
        response = quick_pick(client, item)
        assert response.status_code == 200, response.content
        take_back(item)

    response = quick_pick(client, item)

    assert response.status_code == 200, response.content
    rows = OutboundWarehouseOrderItem.objects.filter(warehouse_item=item)
    assert rows.count() == cycles + 1
    assert rows.filter(returned_at__isnull=False).count() == cycles
    assert all(r.price_at_shipment is not None for r in rows)
    item.refresh_from_db()
    live = item.live_outbound_assignment
    assert live is not None and live.returned_at is None
    assert not WarehouseItem.available.filter(pk=item.pk).exists()


def test_returned_item_can_be_picked_on_a_normal_v_again(item, client) -> None:
    assert quick_pick(client, item).status_code == 200
    take_back(item)
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)
    row = OutboundWarehouseOrderItemFactory.it(
        warehouse_order=WarehouseOrderOutFactory(
            order=order, state=OutboundWarehouseOrderState.PENDING
        ),
        source_order_item=OutboundOrderItemFactory.it(
            order=order, stock_product=item.stock_product, amount=Decimal(AMOUNT)
        ),
    )

    response = client.post(
        f"/warehouse/orders-outgoing/{row.warehouse_order.code}/order-items/{row.pk}/assign",
        {"warehouse_item_id": item.pk, "amount": AMOUNT},
    )

    assert response.status_code == 200, response.content
    assert OutboundWarehouseOrderItem.objects.filter(warehouse_item=item).count() == 2


def test_live_picked_item_cannot_be_picked_twice(item, client) -> None:
    assert quick_pick(client, item).status_code == 200

    response = quick_pick(client, item)

    assert 400 <= response.status_code < 500, response.content
    assert OutboundWarehouseOrderItem.objects.filter(warehouse_item=item).count() == 1


def test_db_allows_one_live_row_per_item_next_to_returned_ones(item) -> None:
    for _ in range(2):
        make_row(warehouse_item=item, returned_at=timezone.now())
    make_row(warehouse_item=item)

    with pytest.raises(IntegrityError), transaction.atomic():
        make_row(warehouse_item=item)

    assert OutboundWarehouseOrderItem.objects.filter(warehouse_item=item).count() == 3


def test_rows_without_item_are_not_constrained(db) -> None:
    make_row(warehouse_item=None)
    make_row(warehouse_item=None)
    assert OutboundWarehouseOrderItem.objects.filter(warehouse_item=None).count() == 2
