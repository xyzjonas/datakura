import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.models.orders import InboundOrderState, OutboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderState,
    OutboundWarehouseOrderState,
)
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseOrderOutFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def _codes(res) -> set[str]:
    assert res.status_code == 200
    return {o["code"] for o in res.json()["data"]}


@pytest.fixture
def outbound(db):
    mfg = ManufacturingOrderFactory.it()
    regular = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.PENDING)
    linked = WarehouseOrderOutFactory.it(
        order=None,
        manufacturing_order=mfg,
        state=OutboundWarehouseOrderState.PENDING,
    )
    return regular, linked


@pytest.fixture
def inbound(db):
    mfg = ManufacturingOrderFactory.it()
    regular = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.PENDING)
    linked = InboundWarehouseOrderFactory.it(
        order=None,
        manufacturing_order=mfg,
        state=InboundWarehouseOrderState.PENDING,
    )
    return regular, linked


@pytest.mark.parametrize("query", ["", "?hide_manufacturing=false"])
def test_outbound_list_includes_manufacturing_by_default(client, outbound, query):
    regular, linked = outbound

    assert _codes(client.get(f"orders-outgoing{query}")) == {regular.code, linked.code}


def test_outbound_list_hides_manufacturing(client, outbound):
    regular, _ = outbound

    res = client.get("orders-outgoing?hide_manufacturing=true")

    assert _codes(res) == {regular.code}
    assert res.json()["count"] == 1


@pytest.mark.parametrize("query", ["", "?hide_manufacturing=false"])
def test_inbound_list_includes_manufacturing_by_default(client, inbound, query):
    regular, linked = inbound

    assert _codes(client.get(f"orders-incoming{query}")) == {regular.code, linked.code}


def test_inbound_list_hides_manufacturing(client, inbound):
    regular, _ = inbound

    res = client.get("orders-incoming?hide_manufacturing=true")

    assert _codes(res) == {regular.code}
    assert res.json()["count"] == 1


def test_hide_manufacturing_combines_with_search(client, outbound):
    regular, linked = outbound

    hidden = client.get(
        f"orders-outgoing?hide_manufacturing=true&search_term={linked.code}"
    )
    shown = client.get(f"orders-outgoing?search_term={linked.code}")

    assert _codes(hidden) == set()
    assert _codes(shown) == {linked.code}


def test_hide_manufacturing_with_include_all(client, outbound):
    regular, _ = outbound

    res = client.get("orders-outgoing?hide_manufacturing=true&include_all=true")

    assert _codes(res) == {regular.code}


@pytest.mark.parametrize("hide", [False, True])
@pytest.mark.parametrize("include_all", [False, True])
@pytest.mark.parametrize(
    "parent_state", [OutboundOrderState.COMPLETED, OutboundOrderState.CANCELLED]
)
def test_outbound_include_all_combines_with_hide_manufacturing(
    client, outbound, parent_state, include_all, hide
):
    regular, linked = outbound
    finished = WarehouseOrderOutFactory.it(
        order=OutboundOrderFactory.it(state=parent_state),
        state=OutboundWarehouseOrderState.COMPLETED,
    )

    res = client.get(
        f"orders-outgoing?include_all={str(include_all).lower()}"
        f"&hide_manufacturing={str(hide).lower()}"
    )

    expected = {regular.code}
    if not hide:
        expected.add(linked.code)
    if include_all:
        expected.add(finished.code)
    assert _codes(res) == expected


@pytest.mark.parametrize("hide", [False, True])
@pytest.mark.parametrize("include_all", [False, True])
@pytest.mark.parametrize(
    "parent_state", [InboundOrderState.COMPLETED, InboundOrderState.CANCELLED]
)
def test_inbound_include_all_combines_with_hide_manufacturing(
    client, inbound, parent_state, include_all, hide
):
    regular, linked = inbound
    finished = InboundWarehouseOrderFactory.it(
        order=InboundOrderFactory.it(state=parent_state)
    )

    res = client.get(
        f"orders-incoming?include_all={str(include_all).lower()}"
        f"&hide_manufacturing={str(hide).lower()}"
    )

    expected = {regular.code}
    if not hide:
        expected.add(linked.code)
    if include_all:
        expected.add(finished.code)
    assert _codes(res) == expected


FINISHED_OUT = {
    OutboundWarehouseOrderState.COMPLETED,
    OutboundWarehouseOrderState.CANCELLED,
}
FINISHED_IN = {
    InboundWarehouseOrderState.COMPLETED,
    InboundWarehouseOrderState.CANCELLED,
}


@pytest.mark.parametrize("state", list(OutboundWarehouseOrderState))
@pytest.mark.parametrize("hide", [True, False, None])
def test_outbound_hide_finished_by_state(client, db, state, hide):
    wo = WarehouseOrderOutFactory.it(state=state)
    query = "" if hide is None else f"&hide_finished={str(hide).lower()}"

    codes = _codes(client.get(f"orders-outgoing?include_all=true{query}"))

    assert (wo.code in codes) is not (hide is True and state in FINISHED_OUT)


@pytest.mark.parametrize("state", list(InboundWarehouseOrderState))
@pytest.mark.parametrize("hide", [True, False, None])
def test_inbound_hide_finished_by_state(client, db, state, hide):
    wo = InboundWarehouseOrderFactory.it(state=state)
    query = "" if hide is None else f"&hide_finished={str(hide).lower()}"

    codes = _codes(client.get(f"orders-incoming?include_all=true{query}"))

    assert (wo.code in codes) is not (hide is True and state in FINISHED_IN)


def test_outbound_hide_finished_combines_with_filters(client, db):
    mfg = ManufacturingOrderFactory.it()
    active = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.STARTED)
    done = WarehouseOrderOutFactory.it(state=OutboundWarehouseOrderState.COMPLETED)
    linked = WarehouseOrderOutFactory.it(
        order=None,
        manufacturing_order=mfg,
        state=OutboundWarehouseOrderState.PENDING,
    )

    res = client.get("orders-outgoing?hide_finished=true&hide_manufacturing=true")
    assert _codes(res) == {active.code}
    assert res.json()["count"] == 1

    # search by exact code does not surface finished orders
    assert (
        _codes(
            client.get(f"orders-outgoing?hide_finished=true&search_term={done.code}")
        )
        == set()
    )
    assert _codes(client.get(f"orders-outgoing?search_term={done.code}")) == {done.code}
    assert linked.code in _codes(client.get("orders-outgoing?hide_finished=true"))


def test_inbound_hide_finished_combines_with_filters(client, db):
    active = InboundWarehouseOrderFactory.it(
        state=InboundWarehouseOrderState.IN_TRANSIT
    )
    done = InboundWarehouseOrderFactory.it(state=InboundWarehouseOrderState.CANCELLED)

    res = client.get("orders-incoming?hide_finished=true&hide_manufacturing=true")
    assert _codes(res) == {active.code}
    assert res.json()["count"] == 1
    assert (
        _codes(
            client.get(f"orders-incoming?hide_finished=true&search_term={done.code}")
        )
        == set()
    )
