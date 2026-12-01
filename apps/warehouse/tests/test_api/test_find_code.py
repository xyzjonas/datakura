"""The universal code finder: barcode / generic code -> entity (with its detail page)."""

from urllib.parse import urlencode

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.core.schemas.code_finder import CodeEntityType
from apps.warehouse.models.barcode import Barcode, BarcodeType, attach_barcode
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    OutboundCalculationFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.packaging import BatchFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def _find(client: TestClient, code: str) -> list[dict]:
    response = client.get(f"find-code?{urlencode({'code': code})}")
    assert response.status_code == 200
    return response.json()["data"]["matches"]


def test_warehouse_item_barcode_resolves_to_item_detail(client):
    product = StockProductFactory(name="Šroub M8")
    location = WarehouseLocationFactory(code="A-01")
    item = WarehouseItemFactory.it(stock_product=product, location=location)
    item.attach_barcode(code="PKG-123", barcode_type=BarcodeType.CUSTOM)

    (match,) = _find(client, "PKG-123")

    assert match == {
        "entity_type": CodeEntityType.WAREHOUSE_ITEM,
        "identifier": str(item.pk),
        "code": "PKG-123",
        "title": "Šroub M8",
        "subtitle": "A-01",
    }


def test_warehouse_item_without_location(client):
    item = WarehouseItemFactory.it(location=None)
    item.attach_barcode(code="LOOSE-1")

    (match,) = _find(client, "LOOSE-1")

    assert match["entity_type"] == CodeEntityType.WAREHOUSE_ITEM
    assert match["subtitle"] is None


def test_product_barcode_resolves_to_product(client):
    product = StockProductFactory()
    product.attach_barcode(code="8590000000017", is_primary=True)

    (match,) = _find(client, "8590000000017")

    assert match["entity_type"] == CodeEntityType.PRODUCT
    assert match["identifier"] == product.code


def test_batch_barcode_opens_batch_detail(client):
    batch = BatchFactory(description="Šarže 7")
    batch.attach_barcode(code="BATCH-7", barcode_type=BarcodeType.CUSTOM)

    (match,) = _find(client, "BATCH-7")

    assert match["entity_type"] == CodeEntityType.BATCH
    assert match["identifier"] == str(batch.pk)
    assert match["title"] == "Šarže 7"


def test_location_barcode_has_no_page(client):
    location = WarehouseLocationFactory()
    attach_barcode(location, "LOC-BARCODE", BarcodeType.CUSTOM)

    (match,) = _find(client, "LOC-BARCODE")

    assert match["entity_type"] == CodeEntityType.LOCATION
    assert match["code"] == location.code
    assert match["identifier"] is None


@pytest.mark.parametrize(
    ("factory", "entity_type"),
    [
        (StockProductFactory, CodeEntityType.PRODUCT),
        (CustomerFactory, CodeEntityType.CUSTOMER),
        (InboundOrderFactory, CodeEntityType.INBOUND_ORDER),
        (OutboundOrderFactory, CodeEntityType.OUTBOUND_ORDER),
        (OutboundCalculationFactory, CodeEntityType.OUTBOUND_CALCULATION),
        (InvoiceFactory, CodeEntityType.INVOICE),
        (ManufacturingOrderFactory, CodeEntityType.MANUFACTURING_ORDER),
        (WarehouseOrderOutFactory, CodeEntityType.WAREHOUSE_OUTBOUND_ORDER),
    ],
)
def test_entity_code_resolves_to_its_page(client, factory, entity_type):
    obj = factory()

    (match,) = _find(client, obj.code)

    assert match["entity_type"] == entity_type
    assert match["identifier"] == obj.code


def test_location_code_has_no_page(client):
    location = WarehouseLocationFactory(code="B-07")

    (match,) = _find(client, "B-07")

    assert match["entity_type"] == CodeEntityType.LOCATION
    assert match["code"] == location.code
    assert match["identifier"] is None


def test_code_match_is_case_insensitive_and_trimmed(client):
    order = OutboundOrderFactory(code="SO-2026-001")

    (match,) = _find(client, "  so-2026-001 ")

    assert match["identifier"] == order.code


def test_barcode_wins_over_generic_code(client):
    """A barcode that equals another entity's code resolves to the barcode owner only."""
    OutboundOrderFactory(code="DUP-1")
    item = WarehouseItemFactory.it()
    item.attach_barcode(code="DUP-1")

    (match,) = _find(client, "DUP-1")

    assert match["entity_type"] == CodeEntityType.WAREHOUSE_ITEM


def test_ambiguous_code_returns_all_matches(client):
    InboundOrderFactory(code="SAME-1")
    OutboundOrderFactory(code="SAME-1")

    matches = _find(client, "SAME-1")

    assert {m["entity_type"] for m in matches} == {
        CodeEntityType.INBOUND_ORDER,
        CodeEntityType.OUTBOUND_ORDER,
    }


def test_soft_deleted_entities_are_not_found(client):
    CustomerFactory(code="GONE-1", is_deleted=True)
    OutboundCalculationFactory(code="GONE-2", is_deleted=True)

    assert _find(client, "GONE-1") == []
    assert _find(client, "GONE-2") == []


def test_barcode_of_deleted_object_is_unknown(client):
    item = WarehouseItemFactory.it()
    item.attach_barcode(code="ORPHAN-1")
    Barcode.objects.filter(code="ORPHAN-1").update(object_id=item.pk + 9999)

    assert _find(client, "ORPHAN-1") == []


@pytest.mark.parametrize("code", ["", "   ", "does-not-exist", "x" * 101, "%", "_"])
def test_unknown_or_invalid_code_finds_nothing(client, code):
    StockProductFactory()

    assert _find(client, code) == []


def test_code_is_required(client):
    assert client.get("find-code").status_code == 422
