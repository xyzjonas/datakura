from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from django.contrib.auth.models import Permission

from apps.warehouse.core.exceptions import (
    NotFoundException,
    StockAdjustmentConflictError,
    StockAdjustmentInvalidError,
)
from apps.warehouse.core.services.stock_adjustments import (
    can_confirm,
    stock_adjustment_service as service,
)
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.stock_adjustment import (
    StockAdjustment,
    StockAdjustmentSnapshot,
    StockAdjustmentStatus,
)
from apps.warehouse.models.warehouse import (
    OutboundWarehouseOrderState,
    WarehouseMovement,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.stock_adjustment import StockAdjustmentFactory
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseOrderOutFactory,
)
from apps.warehouse.tests.factories.order import OutboundOrderItemFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def item():
    return WarehouseItemFactory(amount=Decimal("10"))


@pytest.fixture
def plain_user():
    return UserFactory()


@pytest.fixture
def approver():
    user = UserFactory()
    user.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="warehouse", codename="confirm_stock_adjustment"
        )
    )
    return user


def test_can_confirm(plain_user, approver):
    assert not can_confirm(plain_user)
    assert can_confirm(approver)
    assert can_confirm(UserFactory(superuser=True))
    approver.is_active = False
    assert not can_confirm(approver)


@pytest.mark.parametrize(
    ("delta", "expected"), [("5", "15"), ("-4", "6"), ("-10", "0"), ("0.5", "10.5")]
)
def test_permitted_user_confirms_atomically(item, approver, delta, expected):
    adjustment = service.create(approver, item.pk, Decimal(delta), note=" recount ")

    item.refresh_from_db()
    assert item.amount == Decimal(expected)
    assert adjustment.status == StockAdjustmentStatus.CONFIRMED
    assert adjustment.decided_by == approver
    assert adjustment.decided_at is not None
    assert adjustment.note == "recount"
    assert adjustment.unit_price == item.stock_product.purchase_price
    movement = adjustment.movement
    assert movement is not None
    assert movement.amount == abs(Decimal(delta))
    assert movement.worker == approver
    assert (movement.location_to is not None) == (Decimal(delta) > 0)
    assert (movement.location_from is not None) == (Decimal(delta) < 0)
    assert AuditLog.objects.filter(object_id=item.pk).exists()


def test_plain_user_creates_pending_without_touching_stock(item, plain_user):
    adjustment = service.create(plain_user, item.pk, Decimal("-3"))

    item.refresh_from_db()
    assert item.amount == 10
    assert adjustment.status == StockAdjustmentStatus.PENDING
    assert adjustment.movement is None
    assert adjustment.decided_by is None
    assert WarehouseMovement.objects.count() == 0


def test_zero_delta_rejected(item, approver):
    with pytest.raises(StockAdjustmentInvalidError):
        service.create(approver, item.pk, Decimal("0"))
    assert StockAdjustment.objects.count() == 0


def test_unknown_item(approver):
    with pytest.raises(NotFoundException):
        service.create(approver, 999999, Decimal("1"))


@pytest.mark.parametrize("user_fixture", ["approver", "plain_user"])
def test_negative_result_blocked(item, request, user_fixture):
    user = request.getfixturevalue(user_fixture)
    with pytest.raises(StockAdjustmentConflictError):
        service.create(user, item.pk, Decimal("-10.0001"))
    item.refresh_from_db()
    assert item.amount == 10
    assert StockAdjustment.objects.count() == 0


def test_approve_applies_stored_delta_after_intermediate_change(
    item, plain_user, approver
):
    adjustment = service.create(plain_user, item.pk, Decimal("-3"))
    # stock changed in between
    item.amount = Decimal("20")
    item.save()

    approved = service.approve(adjustment.pk, approver, "ok")

    item.refresh_from_db()
    assert item.amount == 17
    assert approved.status == StockAdjustmentStatus.CONFIRMED
    assert approved.decided_by == approver
    assert approved.decision_note == "ok"
    assert approved.movement is not None


def test_approve_blocked_when_stock_dropped_meanwhile(item, plain_user, approver):
    adjustment = service.create(plain_user, item.pk, Decimal("-8"))
    item.amount = Decimal("5")
    item.save()

    with pytest.raises(StockAdjustmentConflictError):
        service.approve(adjustment.pk, approver)

    item.refresh_from_db()
    adjustment.refresh_from_db()
    assert item.amount == 5
    assert adjustment.status == StockAdjustmentStatus.PENDING
    # the admin can still reject it
    assert (
        service.reject(adjustment.pk, approver).status == StockAdjustmentStatus.REJECTED
    )


def test_reject_keeps_stock(item, plain_user, approver):
    adjustment = service.create(plain_user, item.pk, Decimal("-3"))

    rejected = service.reject(adjustment.pk, approver, "miscounted")

    item.refresh_from_db()
    assert item.amount == 10
    assert rejected.status == StockAdjustmentStatus.REJECTED
    assert rejected.decision_note == "miscounted"
    assert rejected.movement is None


@pytest.mark.parametrize("first", ["approve", "reject"])
@pytest.mark.parametrize("second", ["approve", "reject"])
def test_double_decision_conflicts(item, plain_user, approver, first, second):
    adjustment = service.create(plain_user, item.pk, Decimal("-1"))
    getattr(service, first)(adjustment.pk, approver)

    with pytest.raises(StockAdjustmentConflictError):
        getattr(service, second)(adjustment.pk, approver)
    item.refresh_from_db()
    assert item.amount == (9 if first == "approve" else 10)


def test_decision_of_unknown_adjustment(approver):
    with pytest.raises(NotFoundException):
        service.approve(999999, approver)
    with pytest.raises(NotFoundException):
        service.reject(999999, approver)


def _reserve(item, amount):
    warehouse_order = WarehouseOrderOutFactory(
        state=OutboundWarehouseOrderState.PENDING
    )
    source = OutboundOrderItemFactory(
        order=warehouse_order.order, stock_product=item.stock_product, amount=amount
    )
    return OutboundWarehouseOrderItemFactory(
        warehouse_order=warehouse_order,
        source_order_item=source,
        amount=amount,
        reserved_item=item,
        reserved_amount=amount,
    )


@pytest.mark.parametrize(
    ("delta", "ok"), [("-4", True), ("-4.0001", False), ("-10", False), ("3", True)]
)
def test_reserved_amount_conflict(item, approver, delta, ok):
    _reserve(item, Decimal("6"))

    if ok:
        service.create(approver, item.pk, Decimal(delta))
    else:
        with pytest.raises(StockAdjustmentConflictError):
            service.create(approver, item.pk, Decimal(delta))


def test_list_filters(item, plain_user):
    other = StockAdjustmentFactory(delta=Decimal("2"))
    mine = service.create(plain_user, item.pk, Decimal("-1"))
    service.reject(mine.pk, UserFactory(superuser=True))

    def ids(**kwargs):
        return {a.id for a in service.list_adjustments(**kwargs).items}

    assert ids() == {other.pk, mine.pk}
    assert ids(status=StockAdjustmentStatus.PENDING) == {other.pk}
    assert ids(status=StockAdjustmentStatus.REJECTED) == {mine.pk}
    assert ids(product_id=item.stock_product_id) == {mine.pk}
    assert ids(product_code=item.stock_product.code) == {mine.pk}
    assert ids(product_code="nope") == set()
    assert ids(user_id=plain_user.pk) == {mine.pk}
    assert ids(date_from=date(2999, 1, 1)) == set()
    assert ids(date_to=date(2000, 1, 1)) == set()
    assert service.list_adjustments(page=2, page_size=1).count == 2
    assert len(service.list_adjustments(page=2, page_size=1).items) == 1


def _confirmed(product, delta, day, price="10.00", **kwargs):
    adjustment = StockAdjustmentFactory(
        item__stock_product=product,
        delta=Decimal(delta),
        status=StockAdjustmentStatus.CONFIRMED,
        unit_price=Decimal(price),
        **kwargs,
    )
    adjustment.decided_at = datetime(2025, *day, 12, tzinfo=timezone.utc)
    adjustment.save()
    return adjustment


def test_snapshot_groups_per_product_within_period(approver):
    a, b = StockProductFactory(code="A"), StockProductFactory(code="B")
    in_1 = _confirmed(a, "5", (3, 1))
    in_2 = _confirmed(a, "-2", (12, 31), price="10.00")
    in_3 = _confirmed(b, "-1.5", (6, 6), price="4.00")
    before = _confirmed(a, "9", (1, 1))
    pending = StockAdjustmentFactory(item__stock_product=a)
    # from the very last day to the very first one are inclusive
    before.decided_at = datetime(2024, 12, 31, 23, tzinfo=timezone.utc)
    before.save()

    snapshot = service.create_snapshot(approver, date(2025, 1, 1), date(2025, 12, 31))

    lines = {line["code"]: line for line in snapshot.summary}
    assert lines["A"]["increase"] == "5.0000"
    assert lines["A"]["decrease"] == "2.0000"
    assert lines["A"]["net"] == "3.0000"
    assert lines["A"]["value"] == "30.00"
    assert lines["B"]["net"] == "-1.5000"
    assert lines["B"]["value"] == "-6.00"
    for adjustment in (in_1, in_2, in_3):
        adjustment.refresh_from_db()
        assert adjustment.snapshot == snapshot
    for adjustment in (before, pending):
        adjustment.refresh_from_db()
        assert adjustment.snapshot is None


def test_snapshot_invalid_period(approver):
    with pytest.raises(StockAdjustmentInvalidError):
        service.create_snapshot(approver, date(2025, 2, 1), date(2025, 1, 1))


def test_empty_snapshot(approver):
    snapshot = service.create_snapshot(approver, date(2025, 1, 1), date(2025, 1, 1))
    assert snapshot.summary == []


def test_only_latest_snapshot_deleted_and_recreated(approver):
    product = StockProductFactory()
    adjustment = _confirmed(product, "1", (2, 2))
    first = service.create_snapshot(approver, date(2025, 1, 1), date(2025, 12, 31))
    second = service.create_snapshot(approver, date(2026, 1, 1), date(2026, 12, 31))

    with pytest.raises(StockAdjustmentConflictError):
        service.delete_snapshot(first.pk)
    with pytest.raises(NotFoundException):
        service.delete_snapshot(999999)

    service.delete_snapshot(second.pk)
    service.delete_snapshot(first.pk)
    adjustment.refresh_from_db()
    assert adjustment.snapshot is None
    assert StockAdjustmentSnapshot.objects.count() == 0

    recreated = service.create_snapshot(approver, date(2025, 1, 1), date(2025, 12, 31))
    adjustment.refresh_from_db()
    assert adjustment.snapshot == recreated
