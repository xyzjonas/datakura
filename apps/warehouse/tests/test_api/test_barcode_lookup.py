import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.models.barcode import Barcode, BarcodeType, attach_barcode
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    WarehouseItemFactory,
    WarehouseLocationFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def _lookup(client: TestClient, barcode: str, product_code: str | None = None) -> dict:
    response = client.post(
        "barcode-lookup", json={"barcode": barcode, "product_code": product_code}
    )
    assert response.status_code == 200
    return response.json()["data"]


@pytest.mark.parametrize(
    "scanned",
    ["AA-00-01", "aa-00-01", "C-A-00-01", "c-a-00-01", " C-A-00-01 "],
)
def test_lookup_location_by_code_or_alias(db, client, scanned):
    location = WarehouseLocationFactory.it(code="AA-00-01", code_alias="C-A-00-01")
    item = WarehouseItemFactory.it(location=location, amount=5)

    data = _lookup(client, scanned)

    assert data["found"] is True
    assert data["entity_type"] == "location"
    assert data["location"]["code"] == "AA-00-01"
    assert [i["id"] for i in data["matching_items"]] == [item.pk]


@pytest.mark.parametrize("separator", [",", ", ", " "])
def test_lookup_alias_in_multi_alias_string(db, client, separator):
    WarehouseLocationFactory.it(
        code="AA-00-01", code_alias=separator.join(["X-1", "C-A-00-01"])
    )

    data = _lookup(client, "C-A-00-01")

    assert data["found"] is True
    assert data["location"]["code"] == "AA-00-01"


@pytest.mark.parametrize("has_stock", [True, False])
def test_lookup_alias_filtered_by_product_code(db, client, has_stock):
    location = WarehouseLocationFactory.it(code="AA-00-01", code_alias="C-A-00-01")
    product = StockProductFactory.it()
    other = StockProductFactory.it()
    WarehouseItemFactory.it(
        location=location, stock_product=product if has_stock else other, amount=3
    )

    data = _lookup(client, "C-A-00-01", product_code=product.code)

    assert data["found"] is True
    assert data["entity_type"] == "location"
    assert len(data["matching_items"]) == (1 if has_stock else 0)


@pytest.mark.parametrize("scanned", ["NOPE-1", "C-A-00", "00-01", ""])
def test_lookup_unknown_code_not_found(db, client, scanned):
    WarehouseLocationFactory.it(code="AA-00-01", code_alias="C-A-00-01")

    data = _lookup(client, scanned)

    assert data["found"] is False
    assert data["location"] is None


def test_real_code_wins_over_alias(db, client):
    WarehouseLocationFactory.it(code="OTHER-1", code_alias="AA-00-01")
    real = WarehouseLocationFactory.it(code="AA-00-01")

    data = _lookup(client, "AA-00-01")

    assert data["location"]["code"] == real.code


def test_barcode_row_takes_precedence_over_alias(db, client):
    WarehouseLocationFactory.it(code="AA-00-01", code_alias="SHARED")
    product = StockProductFactory.it()
    attach_barcode(product, "SHARED", BarcodeType.CUSTOM)
    assert Barcode.objects.filter(code="SHARED").exists()

    data = _lookup(client, "SHARED")

    assert data["entity_type"] == "product"
