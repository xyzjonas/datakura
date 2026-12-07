"""`ordering` query param on all paginated list endpoints."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from ninja import Router
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.api.routes import customer, inbound_orders, invoices
from apps.warehouse.api.routes import outbound_calculations, outbound_orders
from apps.warehouse.api.routes import product, warehouse
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    OutboundCalculationFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.product import (
    ProductGroupFactory,
    ProductTypeFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseOrderOutFactory,
)

# values are deliberately unsorted and mixed-case (text sort is case-insensitive
# for names, plain for codes -> codes are lowercase)
VALUES = ["bravo", "Alpha", "charlie", "Delta"]
CODES = ["c-2", "a-3", "d-1", "b-4"]


@dataclass
class Resource:
    router: Router
    path: str
    # (key, values) -> row codes in creation order
    make: Callable[[str, list[str]], list[str]]
    keys: list[str]
    api_path: str = ""  # full path on the global `api` (has the error handler)


def _outbound_orders(key: str, values: list[str]) -> list[str]:
    if key == "code":
        return [OutboundOrderFactory.it(code=v).code for v in values]
    return [
        OutboundOrderFactory.it(customer=CustomerFactory.it(name=v)).code
        for v in values
    ]


def _outbound_calculations(key: str, values: list[str]) -> list[str]:
    if key == "code":
        return [OutboundCalculationFactory.it(code=v).code for v in values]
    return [
        OutboundCalculationFactory.it(customer=CustomerFactory.it(name=v)).code
        for v in values
    ]


def _inbound_orders(key: str, values: list[str]) -> list[str]:
    if key == "code":
        return [InboundOrderFactory.it(code=v).code for v in values]
    return [
        InboundOrderFactory.it(supplier=CustomerFactory.it(name=v)).code for v in values
    ]


def _invoices(key: str, values: list[str]) -> list[str]:
    codes = []
    for i, v in enumerate(values):
        customer_ = CustomerFactory.it(name=v if key == "customer" else f"cust-{i}")
        inv = InvoiceFactory.it(
            customer=customer_, code=v if key == "code" else f"inv-{i}"
        )
        OutboundOrderFactory.it(customer=customer_, invoice=inv)
        codes.append(inv.code)
    return codes


def _products(key: str, values: list[str]) -> list[str]:
    codes = []
    for i, v in enumerate(values):
        kwargs: dict[str, Any] = {"code": f"p-{i}"}
        if key == "code":
            kwargs["code"] = v
        elif key == "name":
            kwargs["name"] = v
        elif key == "type":
            kwargs["type"] = ProductTypeFactory(name=v)
        elif key == "group":
            kwargs["group"] = ProductGroupFactory(name=v)
        codes.append(StockProductFactory.it(**kwargs).code)
    return codes


def _customers(key: str, values: list[str]) -> list[str]:
    return [
        CustomerFactory.it(**{"code": v} if key == "code" else {"name": v}).code
        for v in values
    ]


def _outbound_warehouse_orders(key: str, values: list[str]) -> list[str]:
    return [WarehouseOrderOutFactory.it(code=v).code for v in values]


def _inbound_warehouse_orders(key: str, values: list[str]) -> list[str]:
    return [InboundWarehouseOrderFactory.it(code=v).code for v in values]


RESOURCES = {
    "outbound_orders": Resource(
        outbound_orders.routes,
        "/",
        _outbound_orders,
        ["code", "customer"],
        "/orders-outgoing",
    ),
    "outbound_calculations": Resource(
        outbound_calculations.routes,
        "/",
        _outbound_calculations,
        ["code", "customer"],
        "/calculations-outgoing",
    ),
    "inbound_orders": Resource(
        inbound_orders.routes, "/", _inbound_orders, ["code", "supplier"], "/orders"
    ),
    "outbound_invoices": Resource(
        invoices.routes,
        "/outbound",
        _invoices,
        ["code", "customer"],
        "/invoices/outbound",
    ),
    "products": Resource(
        product.routes, "/", _products, ["code", "name", "type", "group"], "/products"
    ),
    "customers": Resource(
        customer.routes, "/", _customers, ["code", "name"], "/customers"
    ),
    "outbound_warehouse_orders": Resource(
        warehouse.routes,
        "/orders-outgoing",
        _outbound_warehouse_orders,
        ["code"],
        "/warehouse/orders-outgoing",
    ),
    "inbound_warehouse_orders": Resource(
        warehouse.routes,
        "/orders-incoming",
        _inbound_warehouse_orders,
        ["code"],
        "/warehouse/orders-incoming",
    ),
}

# plain-text keys sort by a lowercase code value, the rest by name
PARAMS = [(name, key) for name, r in RESOURCES.items() for key in r.keys]


def _codes(response) -> list[str]:
    assert response.status_code == 200, response.content
    return [row["code"] for row in response.json()["data"]]


def _values_for(key: str) -> list[str]:
    return CODES if key == "code" else VALUES


@pytest.mark.parametrize("descending", [False, True], ids=["asc", "desc"])
@pytest.mark.parametrize(("name", "key"), PARAMS)
def test_ordering_by_each_whitelisted_key(db, name, key, descending) -> None:
    resource = RESOURCES[name]
    values = _values_for(key)
    created = resource.make(key, values)
    expected = [
        code
        for _, code in sorted(
            zip(values, created, strict=True), key=lambda p: p[0].lower()
        )
    ]
    if descending:
        expected.reverse()

    client = TestClient(resource.router)
    ordering = f"-{key}" if descending else key
    got = _codes(client.get(f"{resource.path}?ordering={ordering}"))

    # products/customers may contain seeded rows -> compare only our rows
    assert [c for c in got if c in created] == expected


@pytest.mark.parametrize("name", list(RESOURCES))
@pytest.mark.parametrize(
    "ordering",
    ["nonexistent", "-nonexistent", "code,nonexistent", "-", "customer__name", "pk"],
)
def test_unknown_ordering_field_is_422(db, name, ordering) -> None:
    resource = RESOURCES[name]
    client = TestClient(api)

    response = client.get(f"{resource.api_path}?ordering={ordering}")

    assert response.status_code == 422


@pytest.mark.parametrize("name", list(RESOURCES))
@pytest.mark.parametrize("ordering", ["", None], ids=["empty", "missing"])
def test_empty_ordering_keeps_default_order(db, name, ordering) -> None:
    resource = RESOURCES[name]
    resource.make("code", CODES)
    client = TestClient(resource.router)
    suffix = "" if ordering is None else f"?ordering={ordering}"
    baseline = _codes(client.get(resource.path))

    assert _codes(client.get(f"{resource.path}{suffix}")) == baseline
    assert len(baseline) == len(CODES)


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("outbound_orders", "customer"),
        ("outbound_calculations", "customer"),
        ("inbound_orders", "supplier"),
        ("customers", "name"),
        ("products", "group"),
    ],
)
def test_pagination_is_stable_with_equal_sort_values(db, name, key) -> None:
    resource = RESOURCES[name]
    resource.make(key, ["same"] * 5)
    client = TestClient(resource.router)
    seen: list[str] = []
    for page in (1, 2, 3):
        seen += _codes(
            client.get(f"{resource.path}?ordering={key}&page={page}&page_size=2")
        )
    assert len(seen) == 5
    assert len(set(seen)) == 5


def test_multiple_keys_and_whitespace(db) -> None:
    a = OutboundOrderFactory.it(customer=CustomerFactory.it(name="same"), code="m-1")
    b = OutboundOrderFactory.it(customer=CustomerFactory.it(name="same"), code="m-2")
    c = OutboundOrderFactory.it(customer=CustomerFactory.it(name="aaa"), code="m-3")
    client = TestClient(outbound_orders.routes)

    got = _codes(client.get("/?ordering=-customer,%20code"))
    # customer desc ("same" first), then code asc
    assert got == [a.code, b.code, c.code]

    got = _codes(client.get("/?ordering=customer,-code"))
    assert got == [c.code, b.code, a.code]


def test_ordering_combines_with_filters(db) -> None:
    keep_customer = CustomerFactory.it(name="Keep")
    OutboundOrderFactory.it(customer=keep_customer, code="k-2")
    OutboundOrderFactory.it(customer=keep_customer, code="k-1")
    OutboundOrderFactory.it(customer=CustomerFactory.it(name="Other"), code="o-1")
    client = TestClient(outbound_orders.routes)

    got = _codes(client.get(f"/?customer_code={keep_customer.code}&ordering=code"))

    assert got == ["k-1", "k-2"]


def test_products_ordering_overrides_search_rank(db) -> None:
    StockProductFactory.it(code="zzz", name="widget exact")
    StockProductFactory.it(code="aaa-widget", name="other")
    client = TestClient(product.routes)

    assert _codes(client.get("/?search_term=widget")) == ["aaa-widget", "zzz"]
    assert _codes(client.get("/?search_term=widget&ordering=-code")) == [
        "zzz",
        "aaa-widget",
    ]


def test_invoices_ordering_has_no_duplicates(db) -> None:
    customer_ = CustomerFactory.it()
    inv = InvoiceFactory.it(customer=customer_, code="inv-x")
    for _ in range(3):
        OutboundOrderFactory.it(customer=customer_, invoice=inv)
    client = TestClient(invoices.routes)

    assert _codes(client.get("/outbound?ordering=customer")) == ["inv-x"]
