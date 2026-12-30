"""Picking itinerary: V rows carry reserved items, reservations follow the V lifecycle"""

from decimal import Decimal
from typing import Any, cast

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.warehouse.core.services.outbound_orders import outbound_orders_service
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.orders import OutboundOrder, OutboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderState,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    TrackingLevel,
    WarehouseItem,
    WarehouseLocation,
)
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.packaging import BatchFactory, PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)

BASE = "/api/v1/warehouse"


class Api:
    """Logged-in Django client speaking JSON against the real API (real error mapping)."""

    def __init__(self, user: User) -> None:
        self._client = Client()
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
def product(db):
    return StockProductFactory()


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


def make_v(product, amount, context) -> OutboundWarehouseOrder:
    """OP with one row, confirmed - the V is created with its itinerary."""
    order = OutboundOrderFactory.it(state=OutboundOrderState.SUBMITTED)
    OutboundOrderItemFactory(order=order, stock_product=product, amount=amount)
    outbound_orders_service.transition_order(
        order.code, context, target_state=OutboundOrderState.PICKING
    )
    return OutboundWarehouseOrder.objects.get(order=order)


def rows(v: OutboundWarehouseOrder) -> list[OutboundWarehouseOrderItem]:
    return list(v.order_items.order_by("index", "pk"))


def assign(client, v, row, item, **body):
    return client.post(
        f"/orders-outgoing/{v.code}/order-items/{row.pk}/assign",
        json={"warehouse_item_id": item.pk, **body},
    )


# --- creation -------------------------------------------------------------


def test_v_creation_reserves_items_in_preference_order(
    product, inbound, client, context
) -> None:
    big = stock(product, inbound, 1000)
    small = stock(product, inbound, 320)

    v = make_v(product, 25, context)

    (row,) = rows(v)
    assert row.reserved_item == small
    assert row.reserved_amount == 25
    assert not row.unavailable
    assert small.reserved_amount == 25
    assert small.free_amount == 295
    assert big.reserved_amount == 0

    data = client.get(f"/orders-outgoing/{v.code}").json()["data"]
    (api_row,) = data["order_items"]
    assert api_row["suggested_item"]["id"] == small.pk
    assert Decimal(api_row["reserved_amount"]) == 25
    assert api_row["unavailable"] is False


def test_v_creation_splits_rows_over_items(product, inbound, context) -> None:
    first = stock(product, inbound, 4)
    second = stock(product, inbound, 6)

    v = make_v(product, 8, context)

    assert [(r.reserved_item, r.amount) for r in rows(v)] == [
        (first, 4),
        (second, 4),
    ]


@pytest.mark.parametrize(
    ("in_stock", "wanted", "reserved", "missing"),
    [
        (5, 8, 5, 3),
        (0, 8, 0, 8),
    ],
)
def test_insufficient_stock_creates_unavailable_row(
    product, inbound, context, in_stock, wanted, reserved, missing
) -> None:
    if in_stock:
        stock(product, inbound, in_stock)

    v = make_v(product, wanted, context)

    assert v.state != OutboundWarehouseOrderState.CANCELLED
    orphan = rows(v)[-1]
    assert orphan.unavailable
    assert orphan.reserved_item is None
    assert orphan.reserved_amount == 0
    assert orphan.amount == missing
    assert sum(r.reserved_amount for r in rows(v)) == reserved


def test_second_v_cannot_reserve_what_is_reserved(product, inbound, context) -> None:
    item = stock(product, inbound, 10)

    first = make_v(product, 7, context)
    second = make_v(product, 7, context)

    assert [r.reserved_amount for r in rows(first)] == [7]
    assert [(r.reserved_amount, r.unavailable) for r in rows(second)] == [
        (3, False),
        (0, True),
    ]
    assert [r.amount for r in rows(second)] == [3, 4]
    assert item.reserved_amount == 10
    assert item.free_amount == 0


def test_reserved_fields_in_item_and_location_responses(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 10)
    make_v(product, 4, context)

    detail = client.get(f"/items/{item.pk}").json()["data"]
    assert detail["reserved_amount"] == 4
    assert detail["free_amount"] == 6

    location = client.get(
        f"/locations/{cast(WarehouseLocation, item.location).code}"
    ).json()["data"]
    assert location["items"][0]["reserved_amount"] == 4


# --- candidates / assign --------------------------------------------------


def test_candidates_of_reserved_row_list_interchangeable_items(
    product, inbound, client, context
) -> None:
    suggested = stock(product, inbound, 5)
    equivalent = stock(product, inbound, 50)
    stock(product, inbound, 50, batch=BatchFactory())
    v = make_v(product, 5, context)
    (row,) = rows(v)
    assert row.reserved_item == suggested

    res = client.get(f"/orders-outgoing/{v.code}/order-items/{row.pk}/candidates")

    assert {i["id"] for i in res.json()["data"]} == {suggested.pk, equivalent.pk}


def test_candidates_hide_stock_reserved_by_other_rows(
    product, inbound, client, context
) -> None:
    reserved = stock(product, inbound, 5)
    make_v(product, 5, context)
    v = make_v(product, 8, context)  # nothing left: unavailable row
    (row,) = rows(v)
    assert row.unavailable
    free = stock(product, inbound, 50)

    res = client.get(f"/orders-outgoing/{v.code}/order-items/{row.pk}/candidates")

    assert [i["id"] for i in res.json()["data"]] == [free.pk]
    assert reserved.pk not in [i["id"] for i in res.json()["data"]]


def test_assigning_the_suggested_item_clears_the_reservation(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 5)
    v = make_v(product, 5, context)
    (row,) = rows(v)

    res = assign(client, v, row, item)

    assert res.status_code == 200
    row.refresh_from_db()
    assert row.warehouse_item == item
    assert row.reserved_item is None
    assert row.reserved_amount == 0


def test_assigning_equivalent_item_moves_the_reservation(
    product, inbound, client, context
) -> None:
    suggested = stock(product, inbound, 5)
    other = stock(product, inbound, 50)
    v = make_v(product, 5, context)
    (row,) = rows(v)
    assert row.reserved_item == suggested

    res = assign(client, v, row, other)

    assert res.status_code == 200
    row.refresh_from_db()
    assert row.warehouse_item is not None
    assert row.warehouse_item.pk != suggested.pk  # taken from the scanned stock
    assert row.reserved_item is None
    suggested.refresh_from_db()
    assert suggested.amount == 5
    assert suggested.reserved_amount == 0
    assert sum(i.amount for i in WarehouseItem.physical_stock.all()) == 50


def test_equivalent_item_partial_pick_keeps_plan_for_the_remainder(
    product, inbound, client, context
) -> None:
    stock(product, inbound, 10)
    other = stock(product, inbound, 50)
    v = make_v(product, 10, context)
    (row,) = rows(v)

    res = assign(client, v, row, other, amount=4)

    assert res.status_code == 200
    remainder = OutboundWarehouseOrderItem.objects.get(pk=row.pk)
    assert remainder.amount == 6
    assert remainder.reserved_item == other
    assert remainder.reserved_amount == 6


def kwargs_of(spec: str, product) -> dict[str, Any]:
    """Item attributes for the interchangeability matrix."""
    package = PackageTypeFactory(
        name=f"ITIN-{spec}", unit_of_measure=product.unit_of_measure, amount=50
    )
    specs: dict[str, dict[str, Any]] = {
        "plain": {},
        "batch_a": {"batch_key": "a"},
        "batch_b": {"batch_key": "b"},
        "package": {"package_type": package},
        "package_sealed": {
            "package_type": package,
            "tracking_level": TrackingLevel.SERIALIZED_PACKAGE,
        },
    }
    return specs[spec]


def build(product, spec: str, batches: dict) -> dict[str, Any]:
    kwargs = kwargs_of(spec, product)
    key = kwargs.pop("batch_key", None)
    if key:
        batches.setdefault(key, BatchFactory())
        kwargs["batch"] = batches[key]
    return kwargs


@pytest.mark.parametrize(
    ("reserved_spec", "scanned_spec", "accepted"),
    [
        ("plain", "plain", True),
        ("batch_a", "batch_a", True),
        ("package", "package", True),
        ("package_sealed", "package_sealed", True),
        ("batch_a", "batch_b", False),
        ("plain", "batch_a", False),
        ("batch_a", "plain", False),
        ("plain", "package", False),
        ("package", "plain", False),
        ("package", "package_sealed", False),
    ],
)
def test_interchangeability_matrix(
    product, inbound, client, context, reserved_spec, scanned_spec, accepted
) -> None:
    batches: dict = {}
    reserved = stock(product, inbound, 50, **build(product, reserved_spec, batches))
    scanned = stock(product, inbound, 50, **build(product, scanned_spec, batches))
    v = make_v(product, 50, context)
    (row,) = rows(v)
    if row.reserved_item != reserved:  # planner preference, swap the roles
        reserved, scanned = scanned, reserved
        reserved_spec, scanned_spec = scanned_spec, reserved_spec
    assert row.reserved_item == reserved

    res = assign(client, v, row, scanned)

    row.refresh_from_db()
    if accepted:
        assert res.status_code == 200
        assert row.warehouse_item_id is not None
    else:
        assert res.status_code == 400
        assert row.warehouse_item_id is None
        assert row.reserved_item == reserved


def test_other_product_is_rejected(product, inbound, client, context) -> None:
    stock(product, inbound, 5)
    foreign = stock(StockProductFactory(), inbound, 50)
    v = make_v(product, 5, context)
    (row,) = rows(v)

    assert assign(client, v, row, foreign).status_code == 400


def test_assigning_item_reserved_by_other_v_is_rejected(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 10)
    make_v(product, 10, context)
    second = make_v(product, 4, context)
    (row,) = rows(second)

    res = assign(client, second, row, item)

    assert res.status_code == 400
    assert row.reserved_item is None
    assert item.reserved_amount == 10


def test_partial_pick_keeps_plan_for_the_remainder(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    (row,) = rows(v)

    res = assign(client, v, row, item, amount=4)

    assert res.status_code == 200
    remainder = OutboundWarehouseOrderItem.objects.get(pk=row.pk)
    assert remainder.amount == 6
    assert remainder.reserved_item == item
    assert remainder.reserved_amount == 6
    item.refresh_from_db()
    assert item.amount == 6
    assert item.reserved_amount == 6


def test_sealed_boxes_of_same_size_are_interchangeable(
    product, inbound, client, context
) -> None:
    package = PackageTypeFactory(
        name="ITIN-20", unit_of_measure=product.unit_of_measure, amount=20
    )
    boxes = [
        stock(
            product,
            inbound,
            20,
            package_type=package,
            tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
        )
        for _ in range(2)
    ]
    v = make_v(product, 20, context)
    (row,) = rows(v)
    suggested = row.reserved_item
    scanned = next(b for b in boxes if b != suggested)

    res = assign(client, v, row, scanned)

    assert res.status_code == 200
    row.refresh_from_db()
    assert row.warehouse_item == scanned
    assert suggested is not None and suggested.reserved_amount == 0


def test_box_is_interchangeable_when_picking_part_of_it(
    product, inbound, client, context
) -> None:
    package = PackageTypeFactory(
        name="ITIN-20B", unit_of_measure=product.unit_of_measure, amount=20
    )
    boxes = [
        stock(
            product,
            inbound,
            20,
            package_type=package,
            tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
        )
        for _ in range(2)
    ]
    v = make_v(product, 5, context)
    (row,) = rows(v)
    scanned = next(b for b in boxes if b != row.reserved_item)

    assert assign(client, v, row, scanned).status_code == 200


@pytest.mark.parametrize(("blocked", "accepted"), [(0, True), (15, True), (16, False)])
def test_free_stock_boundary_of_the_scanned_item(
    product, inbound, client, context, blocked, accepted
) -> None:
    other = stock(product, inbound, 20)
    suggested = stock(product, inbound, 5)
    v = make_v(product, 5, context)
    (row,) = rows(v)
    assert row.reserved_item == suggested
    if blocked:
        make_v(product, blocked, context)  # reserves `blocked` of `other`

    res = assign(client, v, row, other)

    assert (res.status_code == 200) is accepted


# --- release --------------------------------------------------------------


def test_cancelling_v_releases_reservations(product, inbound, context) -> None:
    from apps.warehouse.core.services.warehouse import warehouse_service

    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    assert item.reserved_amount == 10

    warehouse_service.cancel_outbound_warehouse_order(v, context)

    assert item.reserved_amount == 0
    assert all(r.reserved_item is None for r in rows(v))
    assert make_v(product, 10, context).order_items.get().reserved_item == item


def test_cancelling_op_releases_reservations(product, inbound, context) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)

    outbound_orders_service.transition_order(
        cast(OutboundOrder, v.order).code,
        context,
        target_state=OutboundOrderState.CANCELLED,
    )

    assert item.reserved_amount == 0


def test_partial_offload_moves_reservation_with_the_amount(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    (row,) = rows(v)

    res = client.post(
        f"/orders-outgoing/{v.code}/offload",
        json={"items": [{"item_id": row.pk, "amount": 3}]},
    )

    assert res.status_code == 200
    row.refresh_from_db()
    child = OutboundWarehouseOrderItem.objects.exclude(pk=row.pk).get(
        warehouse_order__primary_order=v
    )
    assert (row.amount, row.reserved_amount, row.reserved_item) == (7, 7, item)
    assert (child.amount, child.reserved_amount, child.reserved_item) == (3, 3, item)
    assert item.reserved_amount == 10


def unavailable_rows(v: OutboundWarehouseOrder) -> list[OutboundWarehouseOrderItem]:
    return [r for r in rows(v) if r.unavailable]


@pytest.mark.parametrize(
    ("stocked", "wanted", "moved"),
    [(0, 5, 5), (5, 8, 3), (2, 20, 18)],
)
def test_unavailable_rows_are_offloaded_whole_to_a_new_child(
    product, inbound, client, context, stocked, wanted, moved
) -> None:
    if stocked:
        stock(product, inbound, stocked)
    v = make_v(product, wanted, context)
    (gap,) = unavailable_rows(v)
    assert gap.amount == moved

    res = client.post(
        f"/orders-outgoing/{v.code}/offload",
        json={"items": [{"item_id": gap.pk, "amount": float(gap.amount)}]},
    )

    assert res.status_code == 200
    gap.refresh_from_db()
    child = v.derived_orders.get()
    assert gap.warehouse_order_id == child.pk
    assert gap.unavailable
    assert unavailable_rows(v) == []
    assert sum(r.amount for r in rows(v)) == wanted - moved


def test_offloading_unavailable_rows_reuses_the_open_child(
    product, inbound, client, context
) -> None:
    stock(product, inbound, 5)
    v = make_v(product, 8, context)
    (gap,) = unavailable_rows(v)
    first_pick = next(r for r in rows(v) if not r.unavailable)
    post = lambda row: client.post(  # noqa: E731
        f"/orders-outgoing/{v.code}/offload",
        json={"items": [{"item_id": row.pk, "amount": float(row.amount)}]},
    )
    # an open child already exists (a reserved row moved there first)
    assert post(first_pick).status_code == 200
    child = v.derived_orders.get()

    assert post(gap).status_code == 200

    assert v.derived_orders.count() == 1
    gap.refresh_from_db()
    assert gap.warehouse_order_id == child.pk


def test_offloading_part_of_unavailable_row_splits_it(
    product, inbound, client, context
) -> None:
    v = make_v(product, 6, context)
    (gap,) = unavailable_rows(v)

    res = client.post(
        f"/orders-outgoing/{v.code}/offload",
        json={"items": [{"item_id": gap.pk, "amount": 2}]},
    )

    assert res.status_code == 200
    gap.refresh_from_db()
    assert gap.amount == 4
    child_row = v.derived_orders.get().order_items.get()
    assert (child_row.amount, child_row.unavailable) == (2, True)


def test_offloading_more_than_the_row_amount_is_rejected(
    product, inbound, client, context
) -> None:
    v = make_v(product, 3, context)
    (gap,) = unavailable_rows(v)

    res = client.post(
        f"/orders-outgoing/{v.code}/offload",
        json={"items": [{"item_id": gap.pk, "amount": 4}]},
    )

    assert res.status_code == 400
    gap.refresh_from_db()
    assert gap.warehouse_order_id == v.pk


def test_lowering_op_amount_replans_reservation(product, inbound, context) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    order = cast(OutboundOrder, v.order)
    op_item = order.items.get()
    op_item.amount = 4
    op_item.save()

    outbound_orders_service._sync_order_item_to_warehouse_orders(
        order=order, order_item=op_item, context=context
    )

    (row,) = rows(v)
    assert (row.amount, row.reserved_amount, row.reserved_item) == (4, 4, item)


def stock_in(product, inbound, priority, amount) -> WarehouseItem:
    return WarehouseItemFactory.it(
        stock_product=product,
        order_in=inbound,
        amount=amount,
        location=WarehouseLocationFactory(
            warehouse=WarehouseFactory(priority=priority), is_putaway=False
        ),
    )


def test_v_creation_prefers_priority_warehouse_and_splits_over_warehouses(
    product, inbound, client, context
) -> None:
    n = stock_in(product, inbound, 3, 50)
    c = stock_in(product, inbound, 1, 4)
    p = stock_in(product, inbound, 2, 3)

    v = make_v(product, 9, context)

    assert [(r.reserved_item, r.amount) for r in rows(v)] == [(c, 4), (p, 3), (n, 2)]
    data = client.get(f"/orders-outgoing/{v.code}").json()["data"]
    assert data["order_items"][0]["suggested_item"]["id"] == c.pk


def test_v_creation_uses_next_warehouse_when_priority_one_is_empty(
    product, inbound, context
) -> None:
    stock_in(product, inbound, 1, 5)
    other = stock_in(product, inbound, 2, 20)
    first = WarehouseItem.objects.filter(location__warehouse__priority=1).get()
    first_row = make_v(product, 5, context)  # drains C by reservation

    v = make_v(product, 8, context)

    assert rows(first_row)[0].reserved_item == first
    assert [(r.reserved_item, r.amount) for r in rows(v)] == [(other, 8)]


def test_reoptimize_prefers_priority_warehouse_after_new_stock(
    product, inbound, client, context
) -> None:
    low = stock_in(product, inbound, 3, 5)
    v = make_v(product, 5, context)
    assert rows(v)[0].reserved_item == low
    best = stock_in(product, inbound, 1, 20)

    res = client.post(f"/orders-outgoing/{v.code}/reoptimize")

    assert res.status_code == 200
    assert rows(v)[0].reserved_item == best


def test_warehouse_list_exposes_priority(client) -> None:
    WarehouseFactory(name="PRIO", priority=7)

    data = client.get("/warehouses").json()["data"]

    assert {w["name"]: w["priority"] for w in data}["PRIO"] == 7


# --- reoptimize -----------------------------------------------------------


def test_reoptimize_fills_unavailable_row_after_new_stock(
    product, inbound, client, context
) -> None:
    stock(product, inbound, 5)
    v = make_v(product, 8, context)
    assert [r.unavailable for r in rows(v)] == [False, True]
    fresh = stock(product, inbound, 20)

    res = client.post(f"/orders-outgoing/{v.code}/reoptimize")

    assert res.status_code == 200
    assert [(r.amount, r.unavailable) for r in rows(v)] == [(5, False), (3, False)]
    assert rows(v)[1].reserved_item == fresh
    assert AuditLog.objects.for_object(v).filter(action=AuditAction.OTHER).exists()


def test_reoptimize_leaves_picked_rows_alone(product, inbound, client, context) -> None:
    first = stock(product, inbound, 4)
    stock(product, inbound, 6)
    v = make_v(product, 8, context)
    picked_row = rows(v)[0]
    assert assign(client, v, picked_row, first).status_code == 200
    fresh = stock(product, inbound, 1)

    res = client.post(f"/orders-outgoing/{v.code}/reoptimize")

    assert res.status_code == 200
    picked_row.refresh_from_db()
    assert picked_row.warehouse_item == first
    pending = [r for r in rows(v) if r.warehouse_item is None]
    assert sum(r.amount for r in pending) == 4
    assert fresh.reserved_amount == 1  # smallest stock is used first


@pytest.mark.parametrize(
    "state",
    [OutboundWarehouseOrderState.COMPLETED, OutboundWarehouseOrderState.CANCELLED],
)
def test_reoptimize_refuses_closed_orders(
    product, inbound, client, context, state
) -> None:
    stock(product, inbound, 10)
    v = make_v(product, 5, context)
    v.state = state
    v.save()

    assert client.post(f"/orders-outgoing/{v.code}/reoptimize").status_code == 400


# --- revoke ---------------------------------------------------------------


def admin_client(*, superuser: bool) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=superuser)))
    return client


def test_admin_can_revoke_reservation_and_it_is_audited(
    product, inbound, context
) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    (row,) = rows(v)

    res = admin_client(superuser=True).post(
        f"{BASE}/orders-outgoing/{v.code}/order-items/{row.pk}/revoke-reservation"
    )

    assert res.status_code == 200
    row.refresh_from_db()
    assert row.reserved_item is None and row.reserved_amount == 0
    assert not row.unavailable
    assert item.reserved_amount == 0
    entry = AuditLog.objects.for_object(row).get(action=AuditAction.UPDATE)
    assert entry.user == User.objects.get(pk=entry.user_id)
    assert entry.changes["reserved_item"] == {"old": item.pk, "new": None}
    body = res.json()["data"]["order_items"][0]
    assert body["suggested_item"] is None


def test_revoked_row_can_be_picked_from_any_free_item(
    product, inbound, client, context
) -> None:
    stock(product, inbound, 10)
    other = stock(product, inbound, 30)
    v = make_v(product, 10, context)
    (row,) = rows(v)
    admin_client(superuser=True).post(
        f"{BASE}/orders-outgoing/{v.code}/order-items/{row.pk}/revoke-reservation"
    )

    assert assign(client, v, row, other).status_code == 200


def test_non_admin_cannot_revoke(product, inbound, context) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    (row,) = rows(v)

    res = admin_client(superuser=False).post(
        f"{BASE}/orders-outgoing/{v.code}/order-items/{row.pk}/revoke-reservation"
    )

    assert res.status_code == 403
    row.refresh_from_db()
    assert row.reserved_item == item


def test_anonymous_cannot_revoke(product, inbound, context) -> None:
    stock(product, inbound, 10)
    v = make_v(product, 10, context)
    (row,) = rows(v)

    res = Client().post(
        f"{BASE}/orders-outgoing/{v.code}/order-items/{row.pk}/revoke-reservation"
    )

    assert res.status_code == 401


@pytest.mark.parametrize("picked", [False, True])
def test_revoke_rejects_rows_without_reservation(
    product, inbound, client, context, picked
) -> None:
    item = stock(product, inbound, 10)
    v = make_v(product, 10 if picked else 15, context)
    row = rows(v)[0] if picked else rows(v)[-1]  # unavailable orphan
    if picked:
        assert assign(client, v, row, item).status_code == 200

    res = admin_client(superuser=True).post(
        f"{BASE}/orders-outgoing/{v.code}/order-items/{row.pk}/revoke-reservation"
    )

    assert res.status_code == 400


# --- picking less than the row asks for ------------------------------------


def revoke(v, row) -> None:
    admin_client(superuser=True).post(
        f"{BASE}/orders-outgoing/{v.code}/order-items/{row.pk}/revoke-reservation"
    )


@pytest.mark.parametrize(
    ("item_amount", "picked", "remainder"),
    [(10, 10, 5), (14, 14, 1), (15, 15, 0), (30, 15, 0)],
)
def test_blank_row_picks_all_free_stock_when_item_is_smaller(
    product, inbound, client, context, item_amount, picked, remainder
) -> None:
    stock(product, inbound, 15)
    v = make_v(product, 15, context)
    (row,) = rows(v)
    revoke(v, row)
    other = stock(product, inbound, item_amount)

    res = assign(client, v, row, other)

    assert res.status_code == 200
    all_rows = rows(v)
    done = [r for r in all_rows if r.warehouse_item_id is not None]
    open_ = [r for r in all_rows if r.warehouse_item_id is None]
    assert [r.amount for r in done] == [picked]
    assert sum(r.amount for r in open_) == remainder
    assert len(open_) == (1 if remainder else 0)


def test_remainder_can_be_picked_from_second_item(
    product, inbound, client, context
) -> None:
    stock(product, inbound, 15)
    v = make_v(product, 15, context)
    (row,) = rows(v)
    revoke(v, row)
    small = stock(product, inbound, 10)
    big = stock(product, inbound, 20)
    assert assign(client, v, row, small).status_code == 200
    (remainder,) = [r for r in rows(v) if r.warehouse_item_id is None]

    res = assign(client, v, remainder, big)

    assert res.status_code == 200
    assert sorted(r.amount for r in rows(v)) == [5, 10]
    assert all(r.warehouse_item_id is not None for r in rows(v))


def test_serialized_item_smaller_than_row_gives_partial_pick(
    product, inbound, client, context
) -> None:
    package = PackageTypeFactory(
        name="ITIN-10", unit_of_measure=product.unit_of_measure, amount=10
    )
    stock(product, inbound, 15)
    v = make_v(product, 15, context)
    (row,) = rows(v)
    revoke(v, row)
    box = stock(
        product,
        inbound,
        10,
        package_type=package,
        tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
    )

    res = assign(client, v, row, box)

    assert res.status_code == 200
    assert sorted(r.amount for r in rows(v)) == [5, 10]


@pytest.mark.parametrize("amount", [16, 11, 0, -1])
def test_explicit_amount_stays_strict(
    product, inbound, client, context, amount
) -> None:
    stock(product, inbound, 15)
    v = make_v(product, 15, context)
    (row,) = rows(v)
    revoke(v, row)
    other = stock(product, inbound, 10)

    res = assign(client, v, row, other, amount=amount)

    assert res.status_code == 400
    assert all(r.warehouse_item_id is None for r in rows(v))


def test_default_amount_is_capped_by_stock_reserved_elsewhere(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 10)
    first = make_v(product, 6, context)
    second = make_v(product, 9, context)  # 4 reserved, 5 unavailable
    reserved_row, open_row = sorted(rows(second), key=lambda r: not r.reserved_item_id)
    revoke(second, reserved_row)

    res = assign(client, second, open_row, item)

    assert res.status_code == 200
    picked = OutboundWarehouseOrderItem.objects.get(
        warehouse_order=second, warehouse_item__isnull=False
    )
    assert picked.amount == 4
    (first_row,) = rows(first)
    assert first_row.reserved_item == item
    assert first_row.reserved_amount == 6


def test_default_amount_with_fully_reserved_item_is_rejected(
    product, inbound, client, context
) -> None:
    item = stock(product, inbound, 10)
    make_v(product, 10, context)
    second = make_v(product, 4, context)
    (row,) = rows(second)

    res = assign(client, second, row, item)

    assert res.status_code == 400
    assert row.warehouse_item_id is None


def test_reserved_row_still_rejects_other_item_when_smaller(
    product, inbound, client, context
) -> None:
    stock(product, inbound, 15)
    v = make_v(product, 15, context)
    (row,) = rows(v)
    small = stock(product, inbound, 10)

    res = assign(client, v, row, small)

    assert res.status_code == 400
    assert all(r.warehouse_item_id is None for r in rows(v))
