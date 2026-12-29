"""Picking itinerary planner: preference order, splitting, requirements, reservations"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.warehouse.core.services.picking_planner import (
    StockLine,
    load_stock,
    plan,
    plan_for_order_item,
)
from apps.warehouse.models.warehouse import (
    Batch,
    InboundWarehouseOrderState,
    OutboundWarehouseOrderState,
    TrackingLevel,
    WarehouseItem,
)
from apps.warehouse.tests.factories.order import OutboundOrderItemFactory
from apps.warehouse.tests.factories.packaging import PackageTypeFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)


@pytest.fixture
def product(db):
    return StockProductFactory()


@pytest.fixture
def inbound(db):
    return InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING)


def stock(product, inbound, amount, *, age_days=0, location_code=None, **kwargs):
    location = WarehouseLocationFactory(
        is_putaway=False, **({"code": location_code} if location_code else {})
    )
    item = WarehouseItemFactory(
        stock_product=product,
        order_in=inbound,
        amount=amount,
        location=location,
        **kwargs,
    )
    WarehouseItem.objects.filter(pk=item.pk).update(
        created=timezone.now() - timedelta(days=age_days)
    )
    item.refresh_from_db()
    return item


def lines(items, free=None):
    return [
        StockLine(item=i, free=Decimal(str((free or {}).get(i.pk, i.amount))))
        for i in items
    ]


def picks(result):
    return [(p.item.pk, p.amount) for p in result.proposals]


@pytest.mark.parametrize(
    ("amounts", "wanted", "expected", "missing"),
    [
        # smaller stock first: 25 pcs come from the 320 pc location, not the 1000 pc one
        ([1000, 320], 25, [(1, 25)], 0),
        # smaller stock is emptied first, then the bigger one
        ([10, 5], 10, [(1, 5), (0, 5)], 0),
        # spills over to the next item
        ([5, 10], 12, [(0, 5), (1, 7)], 0),
        # insufficient stock -> the rest is missing
        ([5], 8, [(0, 5)], 3),
        # nothing in stock
        ([], 8, [], 8),
    ],
)
def test_plan_prefers_smaller_stock_and_reports_missing(
    product, inbound, amounts, wanted, expected, missing
):
    items = [stock(product, inbound, a, age_days=i) for i, a in enumerate(amounts)]

    result = plan(Decimal(wanted), lines(items))

    assert [(items[i].pk, Decimal(a)) for i, a in expected] == picks(result)
    assert result.missing == Decimal(missing)


def test_plan_fifo_when_stock_is_equal(product, inbound):
    newer = stock(product, inbound, 10, age_days=1)
    older = stock(product, inbound, 10, age_days=9)

    result = plan(Decimal(4), lines([newer, older]))

    assert picks(result) == [(older.pk, Decimal(4))]


def test_plan_location_code_breaks_the_last_tie(product, inbound):
    age = timezone.now() - timedelta(days=3)
    b = stock(product, inbound, 10, location_code="BB-01")
    a = stock(product, inbound, 10, location_code="AA-01")
    WarehouseItem.objects.filter(pk__in=[a.pk, b.pk]).update(created=age)
    a.refresh_from_db()
    b.refresh_from_db()

    result = plan(Decimal(4), lines([b, a]))

    assert picks(result) == [(a.pk, Decimal(4))]


def test_plan_uses_goods_without_batch_before_batched(product, inbound):
    batch = Batch.objects.create()
    batched = stock(product, inbound, 5, age_days=9, batch=batch)
    plain = stock(product, inbound, 50, age_days=1)

    result = plan(Decimal(4), lines([batched, plain]))

    assert picks(result) == [(plain.pk, Decimal(4))]


def test_plan_uses_opened_package_before_sealed_one(product, inbound):
    package = PackageTypeFactory(
        name="PLAN-20", unit_of_measure=product.unit_of_measure, amount=20
    )
    sealed = stock(
        product,
        inbound,
        20,
        age_days=9,
        package_type=package,
        tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
    )
    opened = stock(
        product,
        inbound,
        12,
        age_days=1,
        package_type=package,
        tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
    )

    result = plan(Decimal(5), lines([sealed, opened]))

    assert picks(result) == [(opened.pk, Decimal(5))]


def test_plan_whole_box_plus_remainder_from_another_box(product, inbound):
    package = PackageTypeFactory(
        name="PLAN-20B", unit_of_measure=product.unit_of_measure, amount=20
    )
    boxes = [
        stock(
            product,
            inbound,
            20,
            age_days=i,
            package_type=package,
            tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
        )
        for i in (5, 4)
    ]

    result = plan(Decimal(21), lines(boxes))

    assert picks(result) == [(boxes[0].pk, Decimal(20)), (boxes[1].pk, Decimal(1))]
    assert result.missing == 0


def test_plan_does_not_split_boxes_of_products_that_cannot_be_unpacked(
    product, inbound
):
    product.disallow_unpacking = True
    product.save()
    package = PackageTypeFactory(
        name="PLAN-20C", unit_of_measure=product.unit_of_measure, amount=20
    )
    box = stock(
        product,
        inbound,
        20,
        package_type=package,
        tracking_level=TrackingLevel.SERIALIZED_PACKAGE,
    )

    result = plan(Decimal(5), lines([box]))

    assert result.proposals == []
    assert result.missing == 5


def test_plan_never_splits_serialized_pieces(product, inbound):
    piece = stock(product, inbound, 1, tracking_level=TrackingLevel.SERIALIZED_PIECE)

    assert plan(Decimal(1), lines([piece])).proposals[0].amount == 1


def test_plan_skips_stock_that_is_fully_reserved_and_uses_the_free_rest(
    product, inbound
):
    reserved = stock(product, inbound, 10, age_days=9)
    partly = stock(product, inbound, 10, age_days=5)

    result = plan(
        Decimal(8),
        lines([reserved, partly], free={reserved.pk: 0, partly.pk: 3}),
    )

    assert picks(result) == [(partly.pk, Decimal(3))]
    assert result.missing == 5


def _reserve(item, amount, *, state=OutboundWarehouseOrderState.PENDING, picked=None):
    warehouse_order = WarehouseOrderOutFactory(state=state)
    source = OutboundOrderItemFactory(
        order=warehouse_order.order, stock_product=item.stock_product, amount=amount
    )
    return OutboundWarehouseOrderItemFactory(
        warehouse_order=warehouse_order,
        source_order_item=source,
        amount=amount,
        reserved_item=item,
        reserved_amount=amount,
        warehouse_item=picked,
    )


def test_load_stock_subtracts_live_reservations_only(product, inbound):
    item = stock(product, inbound, 20)
    _reserve(item, 5)
    _reserve(item, 7, state=OutboundWarehouseOrderState.CANCELLED)

    (line,) = load_stock(
        stock_product_id=product.pk, package_type_id=None, batch_id=None
    )

    assert line.free == 15
    assert item.reserved_amount == 5
    assert item.free_amount == 15


def test_load_stock_can_ignore_given_reservations(product, inbound):
    item = stock(product, inbound, 20)
    own = _reserve(item, 5)

    result = plan_for_order_item(
        stock_product_id=product.pk,
        package_type_id=None,
        batch_id=None,
        amount=Decimal(20),
        exclude_reservations_of=[own.pk],
    )

    assert picks(result) == [(item.pk, Decimal(20))]


@pytest.mark.parametrize("requirement", ["package", "batch", "product"])
def test_plan_never_proposes_items_violating_requirements(
    product, inbound, requirement
):
    package = PackageTypeFactory(
        name="PLAN-REQ", unit_of_measure=product.unit_of_measure, amount=2
    )
    batch = Batch.objects.create()
    good = stock(product, inbound, 10, package_type=package, batch=batch)
    stock(product, inbound, 10, age_days=9)  # no package, no batch
    stock(StockProductFactory(), inbound, 10, age_days=9)  # other product
    wanted = {
        "package": {"package_type_id": package.pk, "batch_id": None},
        "batch": {"package_type_id": None, "batch_id": batch.pk},
        "product": {"package_type_id": package.pk, "batch_id": batch.pk},
    }[requirement]

    result = plan_for_order_item(
        stock_product_id=product.pk, amount=Decimal(4), **wanted
    )

    assert picks(result) == [(good.pk, Decimal(4))]


# --- warehouse priority ---------------------------------------------------


def stock_in(product, inbound, priority, amount, **kwargs):
    """Stock in a fresh warehouse with the given priority (None = factory default)."""
    warehouse = WarehouseFactory(**({} if priority is None else {"priority": priority}))
    location = WarehouseLocationFactory(warehouse=warehouse, is_putaway=False)
    return WarehouseItemFactory(
        stock_product=product,
        order_in=inbound,
        amount=amount,
        location=location,
        **kwargs,
    )


@pytest.mark.parametrize(
    "priorities",
    [(1, 2, 3), (3, 2, 1), (2, 3, 1), (None, 5, 1)],
)
def test_plan_picks_from_lowest_priority_number_first(product, inbound, priorities):
    items = [stock_in(product, inbound, p, 10) for p in priorities]
    best = (
        items[priorities.index(min(p if p is not None else 100 for p in priorities))]
        if None not in priorities
        else items[priorities.index(1)]
    )

    result = plan(Decimal(4), lines(items))

    assert picks(result) == [(best.pk, Decimal(4))]


def test_plan_spills_over_warehouses_by_priority(product, inbound):
    n = stock_in(product, inbound, 3, 10)
    c = stock_in(product, inbound, 1, 4)
    p = stock_in(product, inbound, 2, 3)

    result = plan(Decimal(12), lines([n, c, p]))

    assert picks(result) == [(c.pk, Decimal(4)), (p.pk, Decimal(3)), (n.pk, Decimal(5))]
    assert result.missing == 0


def test_plan_priority_outranks_batch_sealed_and_fifo_rules(product, inbound):
    batch = Batch.objects.create()
    prioritised = stock_in(product, inbound, 1, 50, batch=batch)
    other = stock_in(product, inbound, 2, 5)
    WarehouseItem.objects.filter(pk=other.pk).update(
        created=timezone.now() - timedelta(days=30)
    )
    prioritised.refresh_from_db()
    other.refresh_from_db()

    result = plan(Decimal(4), lines([other, prioritised]))

    assert picks(result) == [(prioritised.pk, Decimal(4))]


def test_plan_equal_priorities_fall_back_to_old_order(product, inbound):
    big = stock_in(product, inbound, 1, 100)
    small = stock_in(product, inbound, 1, 10)

    result = plan(Decimal(4), lines([big, small]))

    assert picks(result) == [(small.pk, Decimal(4))]


def test_plan_old_order_applies_within_one_priority_warehouse(product, inbound):
    warehouse = WarehouseFactory(priority=1)
    items = [
        WarehouseItemFactory(
            stock_product=product,
            order_in=inbound,
            amount=a,
            location=WarehouseLocationFactory(warehouse=warehouse, is_putaway=False),
        )
        for a in (30, 10)
    ]

    result = plan(Decimal(4), lines(items))

    assert picks(result) == [(items[1].pk, Decimal(4))]


def test_plan_item_without_location_sorts_with_default_priority(product, inbound):
    located = stock_in(product, inbound, 5, 10)
    loose = stock(product, inbound, 10)
    WarehouseItem.objects.filter(pk=loose.pk).update(location=None)
    loose.refresh_from_db()

    result = plan(Decimal(4), lines([loose, located]))

    assert picks(result) == [(located.pk, Decimal(4))]


def test_plan_for_order_item_skips_reserved_stock_in_priority_warehouse(
    product, inbound
):
    first = stock_in(product, inbound, 1, 10)
    second = stock_in(product, inbound, 2, 10)
    _reserve(first, 10)

    result = plan_for_order_item(
        stock_product_id=product.pk,
        package_type_id=None,
        batch_id=None,
        amount=Decimal(4),
    )

    assert picks(result) == [(second.pk, Decimal(4))]
