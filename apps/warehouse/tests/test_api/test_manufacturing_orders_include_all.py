"""Manufacturing order list: finished orders are hidden unless `include_all`."""

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.manufacturing_orders import routes
from apps.warehouse.models.manufacturing import ManufacturingOrderState
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory

S = ManufacturingOrderState
ACTIVE = [S.DRAFT, S.CONFIRMED, S.IN_PROGRESS]
FINISHED = [S.COMPLETED, S.CANCELLED]


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def _codes(res) -> set[str]:
    assert res.status_code == 200
    return {o["code"] for o in res.json()["data"]}


@pytest.fixture
def orders(db):
    active = [ManufacturingOrderFactory.it(state=s) for s in ACTIVE]
    finished = [ManufacturingOrderFactory.it(state=s) for s in FINISHED]
    return active, finished


@pytest.mark.parametrize("query", ["", "?include_all=false"])
def test_finished_hidden_by_default(client, orders, query):
    active, _ = orders

    assert _codes(client.get(query)) == {o.code for o in active}


def test_include_all_shows_finished(client, orders):
    active, finished = orders

    res = client.get("?include_all=true")

    assert _codes(res) == {o.code for o in active + finished}
    assert res.json()["count"] == len(active) + len(finished)


@pytest.mark.parametrize("state", ["completed", "cancelled"])
def test_state_filter_still_reveals_finished(client, orders, state):
    _, finished = orders
    expected = {o.code for o in finished if S[state.upper()] == o.state}

    assert _codes(client.get(f"?state={state}")) == expected


def test_search_still_reveals_finished(client, orders):
    _, finished = orders

    assert _codes(client.get(f"?search_term={finished[0].code}")) == {finished[0].code}


@pytest.mark.parametrize("state", ["draft", "completed"])
def test_include_all_combines_with_state_filter(client, orders, state):
    active, finished = orders
    expected = {o.code for o in active + finished if S[state.upper()] == o.state}

    assert _codes(client.get(f"?include_all=true&state={state}")) == expected
