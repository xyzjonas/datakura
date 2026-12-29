from datetime import timedelta

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState as S
from apps.warehouse.tests.factories.order import OutboundOrderFactory
from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory

ALL_STATES = [S.DRAFT, S.PENDING, S.STARTED, S.COMPLETED, S.CANCELLED]


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def _codes(res) -> list[str]:
    assert res.status_code == 200, res.content
    return [o["code"] for o in res.json()["data"]]


@pytest.fixture
def by_state(db) -> dict[S, str]:
    return {s: WarehouseOrderOutFactory.it(state=s).code for s in ALL_STATES}


@pytest.mark.parametrize(
    ("query", "visible"),
    [
        ("", {S.DRAFT, S.PENDING, S.STARTED}),
        ("?show_completed=false", {S.DRAFT, S.PENDING, S.STARTED}),
        ("?show_completed=true", {S.DRAFT, S.PENDING, S.STARTED, S.COMPLETED}),
        ("?include_all=true", set(ALL_STATES)),
        ("?include_all=true&show_completed=true", set(ALL_STATES)),
    ],
)
def test_visibility_by_toggles(client, by_state, query, visible) -> None:
    assert set(_codes(client.get(f"orders-outgoing{query}"))) == {
        by_state[s] for s in visible
    }


@pytest.mark.parametrize("query", ["", "&show_completed=true"])
def test_search_ignores_state_filter(client, by_state, query) -> None:
    code = by_state[S.CANCELLED]
    assert _codes(client.get(f"orders-outgoing?search_term={code}{query}")) == [code]


@pytest.mark.parametrize("parent_state", list(OutboundOrderState))
def test_filter_uses_own_state_not_parent_order_state(
    client, db, parent_state
) -> None:
    order = OutboundOrderFactory.it(state=parent_state)
    open_wo = WarehouseOrderOutFactory.it(order=order, state=S.PENDING)
    done_wo = WarehouseOrderOutFactory.it(order=order, state=S.COMPLETED)

    assert open_wo.code in _codes(client.get("orders-outgoing"))
    assert done_wo.code not in _codes(client.get("orders-outgoing"))
    assert done_wo.code in _codes(client.get("orders-outgoing?show_completed=true"))


@pytest.mark.parametrize("descending", [False, True], ids=["asc", "desc"])
def test_ordering_by_completed_date(client, db, descending) -> None:
    now = timezone.now()
    older = WarehouseOrderOutFactory.it(
        state=S.COMPLETED, completed_date=now - timedelta(days=2)
    ).code
    newer = WarehouseOrderOutFactory.it(
        state=S.COMPLETED, completed_date=now - timedelta(days=1)
    ).code
    ordering = "-completed_date" if descending else "completed_date"

    got = _codes(
        client.get(f"orders-outgoing?show_completed=true&ordering={ordering}")
    )

    assert got == ([newer, older] if descending else [older, newer])


def test_completed_date_is_exposed(client, db) -> None:
    done = timezone.now()
    WarehouseOrderOutFactory.it(state=S.COMPLETED, completed_date=done)
    WarehouseOrderOutFactory.it(state=S.PENDING)

    rows = client.get("orders-outgoing?show_completed=true").json()["data"]

    assert sorted(r["completed_date"] is None for r in rows) == [False, True]
