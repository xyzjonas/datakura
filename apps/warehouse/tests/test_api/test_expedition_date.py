from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.outbound_orders import routes
from apps.warehouse.api.routes.settings import routes as settings_routes
from apps.warehouse.api.routes.shipping_types import routes as shipping_type_routes
from apps.warehouse.models.orders import OutboundOrder, OutboundOrderState
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderShippingFactory,
    ShippingTypeFactory,
)
from apps.warehouse.tests.factories.settings import GlobalSettingsFactory

PRAGUE = ZoneInfo("Europe/Prague")


def _at(day: date, hour: int = 10) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=PRAGUE)


def _order(delivery: date | None, days: int | None = None, **kwargs) -> OutboundOrder:
    order = OutboundOrderFactory.it(
        requested_delivery_date=_at(delivery) if delivery else None, **kwargs
    )
    if days is not None:
        OutboundOrderShippingFactory.it(
            order=order, shipping_type=ShippingTypeFactory.it(delivery_days=days)
        )
    return order


def _get(code: str) -> dict:
    return TestClient(routes).get(f"/{code}").json()["data"]


# Mon 2026-03-16: 1 day -> Fri 13th, 3 days -> Wed 11th, 0 days -> the day itself
@pytest.mark.parametrize(
    ("type_days", "default_days", "expected"),
    [
        (None, 1, date(2026, 3, 13)),
        (None, 3, date(2026, 3, 11)),
        (0, 1, date(2026, 3, 16)),
        (3, 1, date(2026, 3, 11)),
        (3, 0, date(2026, 3, 11)),
    ],
)
def test_expedition_date_uses_type_days_or_global_default(
    db, type_days, default_days, expected
) -> None:
    GlobalSettingsFactory(default_delivery_days=default_days)
    order = _order(date(2026, 3, 16), days=0 if type_days == 0 else type_days)
    if type_days is None:
        OutboundOrderShippingFactory.it(
            order=order, shipping_type=ShippingTypeFactory.it()
        )

    data = _get(order.code)

    assert data["expedition_date"] == expected.isoformat()
    assert data["expedition_date_actual"] is False


def test_order_without_shipping_type_uses_global_default(db) -> None:
    GlobalSettingsFactory(default_delivery_days=2)
    order = _order(date(2026, 3, 16))
    order.requested_delivery_date = _at(date(2026, 3, 16))
    order.save()

    assert _get(order.code)["expedition_date"] == "2026-03-12"


def test_expedition_date_null_without_delivery_date(db) -> None:
    order = _order(None, days=1)

    data = _get(order.code)

    assert data["expedition_date"] is None
    assert data["expedition_date_actual"] is False


def test_expedition_date_uses_prague_local_date(db, settings) -> None:
    settings.TIME_ZONE = "Europe/Prague"  # the suite runs in UTC
    # 00:30 Prague on Tue 17th = 23:30 UTC on Mon 16th
    order = OutboundOrderFactory.it(
        requested_delivery_date=datetime(2026, 3, 17, 0, 30, tzinfo=PRAGUE)
    )
    OutboundOrderShippingFactory.it(
        order=order, shipping_type=ShippingTypeFactory.it(delivery_days=1)
    )

    assert _get(order.code)["expedition_date"] == "2026-03-16"


def test_fulfilled_order_shows_the_frozen_actual_date(db) -> None:
    order = _order(date(2026, 3, 16), days=1, state=OutboundOrderState.SENT)
    order.fulfilled_date = _at(date(2026, 3, 12), 15)
    order.save()

    data = _get(order.code)

    assert data["expedition_date"] == "2026-03-12"
    assert data["expedition_date_actual"] is True


def test_fulfilled_date_is_not_changed_by_later_setting_changes(db) -> None:
    order = _order(date(2026, 3, 16), days=1, state=OutboundOrderState.SENT)
    order.fulfilled_date = _at(date(2026, 3, 12), 15)
    order.save()

    TestClient(settings_routes).put("", json={"default_delivery_days": 5})

    assert _get(order.code)["expedition_date"] == "2026-03-12"


def test_cancelled_order_has_no_expedition_date(db) -> None:
    order = _order(date(2026, 3, 16), days=1, state=OutboundOrderState.CANCELLED)
    order.cancelled_date = timezone.now()
    order.save()

    data = _get(order.code)

    assert data["expedition_date"] is None
    assert data["expedition_date_actual"] is False
    order.refresh_from_db()
    assert order.planned_expedition_date is None


def test_changing_delivery_date_via_api_recomputes(db) -> None:
    client = TestClient(routes)
    order = _order(date(2026, 3, 16), days=1)

    res = client.put(
        f"/{order.code}",
        json={
            "customer_code": order.customer.code,
            "customer_name": order.customer.name,
            "currency": order.currency,
            "requested_delivery_date": _at(date(2026, 3, 23)).isoformat(),
        },
    )

    assert res.status_code == 200
    assert res.json()["data"]["expedition_date"] == "2026-03-20"
    order.refresh_from_db()
    assert order.planned_expedition_date == date(2026, 3, 20)


def test_clearing_delivery_date_clears_expedition_date(db) -> None:
    order = _order(date(2026, 3, 16), days=1)
    order.requested_delivery_date = None
    order.save()

    assert _get(order.code)["expedition_date"] is None


def test_changing_shipping_type_recomputes(db) -> None:
    order = _order(date(2026, 3, 16), days=1)
    OutboundOrderShippingFactory.it(
        order=order, shipping_type=ShippingTypeFactory.it(delivery_days=3)
    )

    assert _get(order.code)["expedition_date"] == "2026-03-11"


def test_changing_type_days_recomputes_open_orders_only(db) -> None:
    client = TestClient(shipping_type_routes)
    shipping_type = ShippingTypeFactory.it(name="PPL", delivery_days=1)
    open_order = _order(date(2026, 3, 16))
    done = _order(date(2026, 3, 16), state=OutboundOrderState.SENT)
    cancelled = _order(date(2026, 3, 16), state=OutboundOrderState.CANCELLED)
    for order in (open_order, done, cancelled):
        OutboundOrderShippingFactory.it(order=order, shipping_type=shipping_type)
    done.fulfilled_date = _at(date(2026, 3, 12))
    done.save()
    done.refresh_from_db()
    before = done.planned_expedition_date

    res = client.put("/%d" % shipping_type.pk, json={"name": "PPL", "delivery_days": 3})

    assert res.status_code == 200
    assert res.json()["data"]["delivery_days"] == 3
    open_order.refresh_from_db()
    done.refresh_from_db()
    cancelled.refresh_from_db()
    assert open_order.planned_expedition_date == date(2026, 3, 11)
    assert done.planned_expedition_date == before
    assert cancelled.planned_expedition_date is None


def test_changing_global_default_recomputes_open_orders(db) -> None:
    GlobalSettingsFactory(default_delivery_days=1)
    order = _order(date(2026, 3, 16))
    OutboundOrderShippingFactory.it(order=order, shipping_type=ShippingTypeFactory.it())

    res = TestClient(settings_routes).put("", json={"default_delivery_days": 3})

    assert res.status_code == 200
    assert res.json()["data"]["default_delivery_days"] == 3
    assert _get(order.code)["expedition_date"] == "2026-03-11"


def test_ordering_by_expedition_date(db) -> None:
    client = TestClient(routes)
    late = _order(date(2026, 5, 20), days=1)
    early = _order(date(2026, 3, 16), days=1)
    middle = _order(date(2026, 4, 20), days=1)
    undated = _order(None)

    def codes(ordering: str) -> list[str]:
        res = client.get(f"/?ordering={ordering}")
        assert res.status_code == 200
        return [item["code"] for item in res.json()["data"]]

    asc = codes("expedition_date")
    desc = codes("-expedition_date")

    dated = [early.code, middle.code, late.code]
    assert [c for c in asc if c != undated.code] == dated
    assert [c for c in desc if c != undated.code] == dated[::-1]
    assert undated.code in asc
    assert undated.code in desc


@pytest.mark.parametrize("days", [-1, 366])
def test_shipping_type_days_are_validated(db, days) -> None:
    client = TestClient(shipping_type_routes)

    res = client.post("", json={"name": "PPL", "delivery_days": days})

    assert res.status_code == 422


@pytest.mark.parametrize("days", [None, 0, 4])
def test_shipping_type_create_stores_days(db, days) -> None:
    client = TestClient(shipping_type_routes)

    res = client.post("", json={"name": "PPL", "delivery_days": days})

    assert res.status_code == 200
    assert res.json()["data"]["delivery_days"] == days


def test_shipping_type_days_can_be_cleared(db) -> None:
    client = TestClient(shipping_type_routes)
    shipping_type = ShippingTypeFactory.it(delivery_days=2)

    res = client.put(f"/{shipping_type.pk}", json={"name": shipping_type.name})

    assert res.status_code == 200
    assert res.json()["data"]["delivery_days"] is None


@pytest.mark.parametrize("days", [-1, 366])
def test_default_delivery_days_are_validated(db, days) -> None:
    res = TestClient(settings_routes).put("", json={"default_delivery_days": days})

    assert res.status_code == 422


def test_default_delivery_days_default_to_one(db) -> None:
    res = TestClient(settings_routes).get("")

    assert res.json()["data"]["default_delivery_days"] == 1
