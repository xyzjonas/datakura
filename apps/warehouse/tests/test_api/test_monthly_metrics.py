from datetime import datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.analytics import routes
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.warehouse import (
    OutboundWarehouseOrderItemFactory,
    WarehouseOrderOutFactory,
)

PRAGUE = ZoneInfo("Europe/Prague")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=PRAGUE)


@pytest.fixture(autouse=True)
def frozen_now():
    # the test settings run in UTC, month boundaries must follow the business timezone
    with (
        timezone.override(PRAGUE),
        mock.patch("django.utils.timezone.now", return_value=NOW),
    ):
        yield


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def ship(
    completed: datetime | None,
    *,
    amount: str = "2",
    unit_price: str = "100",
    cost: str | None = "120",
    state: int = OutboundWarehouseOrderState.COMPLETED,
    returned: bool = False,
    manufacturing: bool = False,
):
    """A výdejka line: sold for amount × unit_price, shipped for `cost` in total."""
    order = OutboundOrderFactory()
    source = OutboundOrderItemFactory(
        order=order, amount=Decimal(amount), unit_price=Decimal(unit_price)
    )
    warehouse_order = WarehouseOrderOutFactory(
        order=order, state=state, completed_date=completed
    )
    return OutboundWarehouseOrderItemFactory(
        warehouse_order=warehouse_order,
        source_order_item=None if manufacturing else source,
        stock_product=source.stock_product,
        amount=Decimal(amount),
        price_at_shipment=Decimal(cost) if cost is not None else None,
        returned_at=NOW if returned else None,
    )


def get(client: TestClient, metric: str) -> dict:
    response = client.get(f"monthly-{metric}")
    assert response.status_code == 200
    return response.json()["data"]


@pytest.mark.parametrize("metric", ["turnover", "profit"])
def test_empty_database_returns_twelve_zero_months(db, client, metric):
    data = get(client, metric)

    assert data["currency"] == "CZK"
    assert data["current"] == "0.00"
    assert data["previous"] == "0.00"
    assert len(data["series"]) == 12
    assert data["series"][0]["month"] == "2026-01-01"
    assert data["series"][-1]["month"] == "2026-12-01"
    assert {point["value"] for point in data["series"]} == {"0.00"}


@pytest.mark.parametrize(
    ("metric", "current", "previous"),
    [("turnover", "400.00", "300.00"), ("profit", "160.00", "60.00")],
)
def test_current_and_previous_month(db, client, metric, current, previous):
    ship(datetime(2026, 12, 1, 8, 0, tzinfo=PRAGUE))  # 200 sales, 120 cost
    ship(datetime(2026, 12, 14, 8, 0, tzinfo=PRAGUE))  # 200 sales, 120 cost
    ship(datetime(2026, 11, 30, 9, 0, tzinfo=PRAGUE), unit_price="150", cost="240")

    data = get(client, metric)

    assert data["current"] == current
    assert data["previous"] == previous
    assert data["series"][-1]["value"] == data["current"]
    assert data["series"][-2]["value"] == data["previous"]


def test_month_boundary_uses_local_time(db, client):
    # 23:30 UTC on 30.11. is already 00:30 on 1.12. in Prague
    ship(datetime(2026, 11, 30, 23, 30, tzinfo=ZoneInfo("UTC")))
    # 00:30 Prague on 1.12. = the very first moment of December
    ship(datetime(2026, 12, 1, 0, 30, tzinfo=PRAGUE))
    # last second of November
    ship(datetime(2026, 11, 30, 23, 59, 59, tzinfo=PRAGUE))

    data = get(client, "turnover")

    assert data["current"] == "400.00"
    assert data["previous"] == "200.00"


def test_trend_window_is_twelve_months(db, client):
    ship(datetime(2026, 1, 1, 0, 0, 1, tzinfo=PRAGUE))  # oldest month in the window
    ship(datetime(2025, 12, 31, 23, 59, tzinfo=PRAGUE))  # just outside

    series = get(client, "turnover")["series"]

    assert series[0] == {"month": "2026-01-01", "value": "200.00"}
    assert sum(Decimal(point["value"]) for point in series) == Decimal("200.00")


def test_window_spans_year_change(db, client):
    ship(datetime(2025, 12, 20, 10, 0, tzinfo=PRAGUE))
    with mock.patch(
        "django.utils.timezone.now",
        return_value=datetime(2026, 1, 5, tzinfo=PRAGUE),
    ):
        data = get(client, "turnover")

    assert [point["month"] for point in data["series"]][:2] == [
        "2025-02-01",
        "2025-03-01",
    ]
    assert data["previous"] == "200.00"
    assert data["current"] == "0.00"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"state": OutboundWarehouseOrderState.STARTED},
        {"state": OutboundWarehouseOrderState.CANCELLED},
        {"completed": None, "state": OutboundWarehouseOrderState.PENDING},
        {"returned": True},
        {"manufacturing": True},
    ],
    ids=["started", "cancelled", "not-finished", "returned", "manufacturing"],
)
def test_ignored_lines(db, client, kwargs):
    ship(kwargs.pop("completed", datetime(2026, 12, 2, tzinfo=PRAGUE)), **kwargs)

    assert get(client, "turnover")["current"] == "0.00"
    assert get(client, "profit")["current"] == "0.00"


def test_unpriced_cost_counts_as_zero_and_loss_is_negative(db, client):
    ship(datetime(2026, 12, 2, tzinfo=PRAGUE), cost=None)  # no cost frozen yet
    ship(datetime(2026, 12, 3, tzinfo=PRAGUE), cost="500")  # sold under cost

    assert get(client, "turnover")["current"] == "400.00"
    assert get(client, "profit")["current"] == "-100.00"
