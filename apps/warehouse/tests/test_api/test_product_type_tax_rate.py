"""VAT rate of the product type."""

from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.product import routes as product_routes
from apps.warehouse.models.product import ProductType
from apps.warehouse.tests.factories.product import (
    ProductTypeFactory,
    StockProductFactory,
)


@pytest.fixture
def product_client() -> TestClient:
    return TestClient(product_routes)


def test_tax_rate_defaults_to_21(db) -> None:
    assert ProductType.objects.create(name="Goods").tax_rate == Decimal("21")


@pytest.mark.parametrize(
    "payload, expected",
    [
        ({"name": "T"}, Decimal("21")),
        ({"name": "T", "tax_rate": 0}, Decimal("0")),
        ({"name": "T", "tax_rate": 12}, Decimal("12")),
        ({"name": "T", "tax_rate": 10.5}, Decimal("10.5")),
        ({"name": "T", "tax_rate": 100}, Decimal("100")),
    ],
)
def test_create_type_tax_rate(db, product_client, payload, expected) -> None:
    res = product_client.post("/types", json=payload)

    assert res.status_code == 200
    assert res.json()["data"]["tax_rate"] == float(expected)
    assert ProductType.objects.get(name="T").tax_rate == expected


@pytest.mark.parametrize("tax_rate", [-1, -0.01, 100.01, 1000])
def test_create_type_rejects_tax_rate_out_of_range(
    db, product_client, tax_rate
) -> None:
    res = product_client.post("/types", json={"name": "T", "tax_rate": tax_rate})

    assert res.status_code == 422
    assert not ProductType.objects.filter(name="T").exists()


@pytest.mark.parametrize("tax_rate", [-5, 101])
def test_update_type_rejects_tax_rate_out_of_range(
    db, product_client, tax_rate
) -> None:
    ProductTypeFactory(name="T")

    res = product_client.put("/types/T", json={"name": "T", "tax_rate": tax_rate})

    assert res.status_code == 422
    assert ProductType.objects.get(name="T").tax_rate == Decimal("21")


def test_update_type_tax_rate(db, product_client) -> None:
    ProductTypeFactory(name="T")

    res = product_client.put("/types/T", json={"name": "T", "tax_rate": 12})

    assert res.status_code == 200
    assert res.json()["data"]["tax_rate"] == 12.0
    assert ProductType.objects.get(name="T").tax_rate == Decimal("12")


def test_list_types_returns_tax_rate(db, product_client) -> None:
    ProductTypeFactory(name="T", tax_rate=Decimal("15"))

    res = product_client.get("/types")

    assert res.status_code == 200
    assert [t["tax_rate"] for t in res.json()["data"]] == [15.0]


def test_product_carries_the_tax_rate_of_its_type(db, product_client) -> None:
    product = StockProductFactory.it(
        type=ProductTypeFactory(name="Food", tax_rate=Decimal("12"))
    )

    res = product_client.get(f"/{product.code}")

    assert res.status_code == 200
    assert res.json()["data"]["tax_rate"] == 12.0


@pytest.mark.parametrize(
    "value, expected",
    [("604100", "604100"), ("  604 ", "604"), ("", None), ("   ", None), (None, None)],
)
def test_type_analytical_account_create_and_update(
    db, product_client, value, expected
) -> None:
    res = product_client.post("/types", json={"name": "T", "analytical_account": value})

    assert res.status_code == 200
    assert res.json()["data"]["analytical_account"] == expected
    assert ProductType.objects.get(name="T").analytical_account == expected

    res = product_client.put(
        "/types/T", json={"name": "T", "analytical_account": "999"}
    )
    assert res.json()["data"]["analytical_account"] == "999"
    res = product_client.put(
        "/types/T", json={"name": "T", "analytical_account": value}
    )
    assert res.json()["data"]["analytical_account"] == expected


def test_type_analytical_account_too_long_rejected(db, product_client) -> None:
    res = product_client.post(
        "/types", json={"name": "T", "analytical_account": "x" * 33}
    )

    assert res.status_code == 422
