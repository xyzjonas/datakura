"""Resolving scanned location codes by primary code or `code_alias`."""

from decimal import Decimal
from urllib.parse import quote, urlencode

import pytest
from django.db import IntegrityError, transaction
from ninja.testing import TestClient

from apps.warehouse.api.routes.warehouse import routes
from apps.warehouse.core.schemas.code_finder import CodeEntityType
from apps.warehouse.core.services.warehouse_locations import (
    warehouse_location_service,
)
from apps.warehouse.models.warehouse import TrackingLevel, WarehouseLocation
from apps.warehouse.tests.factories.warehouse import (
    WarehouseFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


@pytest.fixture
def location() -> WarehouseLocation:
    return WarehouseLocationFactory.it(
        code="AA-00-01", warehouse=WarehouseFactory(name="C")
    )


@pytest.mark.parametrize(
    "scanned",
    [
        "AA-00-01",
        "aa-00-01",
        "  AA-00-01\n",
        "C-AA-00-01",
        "c-aa-00-01",
        "  c-AA-00-01 ",
    ],
)
def test_resolves_plain_and_prefixed(location, scanned) -> None:
    assert warehouse_location_service.resolve(scanned) == location


@pytest.mark.parametrize(
    "scanned",
    ["", "   ", "C-", "-AA-00-01", "X-AA-00-01", "C-ZZ-99-99", "ZZ-99-99", "C", "C--"],
)
def test_unknown_codes_not_found(location, scanned) -> None:
    assert warehouse_location_service.find(scanned) is None
    with pytest.raises(WarehouseLocation.DoesNotExist):
        warehouse_location_service.resolve(scanned)


def test_alias_autopopulated_on_create() -> None:
    loc = WarehouseLocationFactory.it(
        code="XY-12-99", warehouse=WarehouseFactory(name="foobar")
    )
    assert loc.code_alias == "F-XY-12-99"


def test_explicit_alias_not_overwritten() -> None:
    loc = WarehouseLocationFactory.it(code="A-1", code_alias="old-1 legacy_1")
    assert loc.code_alias == "old-1 legacy_1"


@pytest.mark.parametrize("scanned", ["old-1", "OLD-1", "legacy_1", " legacy_1 "])
@pytest.mark.parametrize("separator", [",", " ", ", "])
def test_alias_list_resolves_each_alias(separator, scanned) -> None:
    loc = WarehouseLocationFactory.it(
        code="A-1", code_alias=f"old-1{separator}legacy_1"
    )
    assert warehouse_location_service.resolve(scanned) == loc


@pytest.mark.parametrize("scanned", ["old", "-1", "old-1x", "legacy"])
def test_alias_requires_whole_token(scanned) -> None:
    WarehouseLocationFactory.it(code="A-1", code_alias="old-1 legacy_1")
    assert warehouse_location_service.find(scanned) is None


def test_alias_unique_within_warehouse() -> None:
    warehouse = WarehouseFactory(name="C")
    WarehouseLocationFactory.it(code="A-1", code_alias="X", warehouse=warehouse)
    with pytest.raises(IntegrityError), transaction.atomic():
        WarehouseLocationFactory.it(code="A-2", code_alias="X", warehouse=warehouse)


def test_same_alias_allowed_in_other_warehouse() -> None:
    WarehouseLocationFactory.it(code="A-1", code_alias="X")
    WarehouseLocationFactory.it(code="A-2", code_alias="X")


def test_exact_code_wins_over_alias(location) -> None:
    other = WarehouseLocationFactory.it(
        code="C-AA-00-01", warehouse=WarehouseFactory(name="D")
    )
    assert warehouse_location_service.resolve("C-AA-00-01") == other


def test_find_respects_given_queryset(location) -> None:
    qs = WarehouseLocation.objects.filter(is_putaway=True)
    assert warehouse_location_service.find("C-AA-00-01", qs) is None


# -- API ---------------------------------------------------------------------


@pytest.mark.parametrize("scanned", ["AA-00-01", "C-AA-00-01", "c-aa-00-01"])
def test_find_code_resolves_prefixed_location(client, location, scanned) -> None:
    response = client.get(f"find-code?{urlencode({'code': scanned})}")

    assert response.status_code == 200
    assert response.json()["data"]["matches"] == [
        {
            "entity_type": CodeEntityType.LOCATION,
            "identifier": None,
            "code": "AA-00-01",
            "title": "C",
            "subtitle": None,
        }
    ]


def test_find_code_prefix_of_wrong_warehouse(client, location) -> None:
    response = client.get(f"find-code?{urlencode({'code': 'D-AA-00-01'})}")

    assert response.json()["data"]["matches"] == []


@pytest.mark.parametrize("scanned", ["AA-00-01", "C-AA-00-01"])
def test_location_detail_accepts_prefixed_code(client, location, scanned) -> None:
    response = client.get(f"locations/{quote(scanned)}")

    assert response.status_code == 200
    assert response.json()["data"]["code"] == "AA-00-01"


def test_location_detail_unknown_prefix_not_found(client, location) -> None:
    with pytest.raises(WarehouseLocation.DoesNotExist):
        client.get("locations/D-AA-00-01")


@pytest.mark.parametrize("scanned", ["AA-00-01", "C-AA-00-01"])
def test_move_item_accepts_prefixed_code(client, location, scanned) -> None:
    item = WarehouseItemFactory.it(
        tracking_level=TrackingLevel.SERIALIZED_PIECE, amount=Decimal("1")
    )

    response = client.post(
        "movement", json={"item_id": item.pk, "location_to_code": scanned}
    )

    assert response.status_code == 200, response.json()
    item.refresh_from_db()
    assert item.location == location
