import uuid
from decimal import Decimal

import pytest
from django.test import Client

from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.settings import GlobalSettings
from apps.warehouse.tests.factories.product import (
    ProductGroupFactory,
    ProductTypeFactory,
    StockProductFactory,
)

URL = "/api/v1/products/base-price-recalculation"


@pytest.fixture
def client(user, celery_inline) -> Client:
    client = Client()
    client.force_login(user)
    return client


def set_coefficient(value: str) -> None:
    GlobalSettings.objects.update_or_create(
        pk=1, defaults={"selling_price_coefficient": Decimal(value)}
    )


def product(purchase: str, base: str = "1.00", **kwargs) -> StockProduct:
    return StockProductFactory.it(
        purchase_price=Decimal(purchase), base_price=Decimal(base), **kwargs
    )


def run(client: Client, **body) -> dict:
    response = client.post(URL, body, content_type="application/json")
    assert response.status_code == 202, response.content
    job_id = response.json()["data"]["job_id"]
    status = client.get(f"{URL}/jobs/{job_id}")
    assert status.status_code == 200, status.content
    return status.json()["data"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "purchase, coefficient, expected",
    [
        ("10.00", "1.5", "15.00"),
        ("0.01", "1.5", "0.02"),  # 0.015 -> half up
        ("0.01", "0.5", "0.01"),  # 0.005 -> half up
        ("0.03", "0.5", "0.02"),  # 0.015 -> half up
        ("33.33", "1.333", "44.43"),
        ("1.00", "1000", "1000.00"),
    ],
)
def test_rounding_half_up(client, purchase, coefficient, expected):
    item = product(purchase)

    status = run(client, coefficient=float(coefficient))

    assert status["state"] == "succeeded"
    item.refresh_from_db()
    assert item.base_price == Decimal(expected)


@pytest.mark.django_db
def test_uses_global_coefficient_by_default_and_does_not_persist_override(client):
    set_coefficient("2")
    first = product("10.00")

    run(client)
    first.refresh_from_db()
    assert first.base_price == Decimal("20.00")

    run(client, coefficient=3)
    first.refresh_from_db()
    assert first.base_price == Decimal("30.00")
    assert GlobalSettings.load().selling_price_coefficient == Decimal("2")


@pytest.mark.django_db
def test_outcome_counters_and_audit(client):
    set_coefficient("2")
    changed = product("10.00", "1.00")
    same = product("5.00", "10.00")
    free = product("0.00", "7.00")
    before = same.base_price_changed

    result = run(client)["result"]

    assert result == {
        "updated": 1,
        "unchanged": 1,
        "skipped": 1,
        "failed": 0,
        "errors": [],
    }
    free.refresh_from_db()
    assert free.base_price == Decimal("7.00")  # never zeroed
    same.refresh_from_db()
    assert same.base_price_changed == before
    changed.refresh_from_db()
    assert changed.base_price_changed > before
    entries = AuditLog.objects.filter(object_id=changed.pk)
    assert entries.count() == 1
    assert entries.get().changes == {"base_price": {"old": "1.0", "new": "20.0"}}
    assert not AuditLog.objects.filter(object_id__in=[same.pk, free.pk]).exists()


@pytest.mark.django_db
def test_overflowing_price_fails_only_that_product(client):
    big = product("99999999.00", "1.00", code="BIG")
    fine = product("1.00", "1.00")

    result = run(client, coefficient=2)["result"]

    assert (result["updated"], result["failed"]) == (1, 1)
    assert result["errors"][0]["code"] == "BIG"
    big.refresh_from_db()
    fine.refresh_from_db()
    assert big.base_price == Decimal("1.00")
    assert fine.base_price == Decimal("2.00")


@pytest.mark.django_db
def test_only_filtered_products_are_repriced(client):
    group = ProductGroupFactory(name="Bolts")
    product_type = ProductTypeFactory(name="Fasteners")
    hit = product("10.00", group=group, type=product_type, name="Hex bolt")
    other_group = product("10.00", type=product_type)
    other_type = product("10.00", group=group)
    other_name = product("10.00", group=group, type=product_type, name="Washer")

    result = run(
        client,
        coefficient=2,
        search_term="hex",
        product_type="Fasteners",
        product_group="Bolts",
    )["result"]

    assert result["updated"] == 1
    for untouched in (other_group, other_type, other_name):
        untouched.refresh_from_db()
        assert untouched.base_price == Decimal("1.00")
    hit.refresh_from_db()
    assert hit.base_price == Decimal("20.00")


@pytest.mark.django_db
def test_empty_selection_succeeds_with_zero_counts(client):
    result = run(client, coefficient=2)["result"]

    assert result == {
        "updated": 0,
        "unchanged": 0,
        "skipped": 0,
        "failed": 0,
        "errors": [],
    }


@pytest.mark.django_db
def test_preview_reports_count_and_example(client):
    set_coefficient("1.5")
    product("0.00", "1.00", code="A-ZERO")
    product("10.00", "11.00", code="B-FIRST", name="First")
    product("20.00", "1.00", code="C-SECOND")

    response = client.post(f"{URL}/preview", {}, content_type="application/json")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "count": 3,
        "coefficient": 1.5,
        "example": {
            "code": "B-FIRST",
            "name": "First",
            "purchase_price": 10.0,
            "old_base_price": 11.0,
            "new_base_price": 15.0,
        },
    }
    assert StockProduct.objects.get(code="B-FIRST").base_price == Decimal("11.00")


@pytest.mark.django_db
def test_preview_without_example_when_no_purchase_prices(client):
    product("0.00")

    data = client.post(
        f"{URL}/preview", {"coefficient": 2}, content_type="application/json"
    ).json()["data"]

    assert data["count"] == 1
    assert data["example"] is None


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["", "/preview"])
@pytest.mark.parametrize("coefficient", [0, -1, 1000.01])
def test_coefficient_out_of_range_is_rejected(client, path, coefficient):
    response = client.post(
        f"{URL}{path}", {"coefficient": coefficient}, content_type="application/json"
    )

    assert response.status_code == 422


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["", "/preview"])
def test_unconfigured_coefficient_is_rejected(client, path):
    set_coefficient("0")
    item = product("10.00")

    response = client.post(f"{URL}{path}", {}, content_type="application/json")

    assert response.status_code == 400
    item.refresh_from_db()
    assert item.base_price == Decimal("1.00")


@pytest.mark.django_db
def test_progress_is_reported_per_product():
    from apps.warehouse.core.schemas.product_base_price import (
        ProductBasePriceRecalculationSchema,
    )
    from apps.warehouse.core.services.data_import.progress import ImportProgress
    from apps.warehouse.core.services.product_base_price import (
        product_base_price_service,
    )

    for _ in range(3):
        product("10.00")
    snapshots = []

    product_base_price_service.run(
        ProductBasePriceRecalculationSchema(coefficient=2),
        ImportProgress(snapshots.append, min_interval=0),
    )

    assert [s.stage_done for s in snapshots if s.phase == "importing"] == [
        0,
        1,
        2,
        3,
        3,
    ]
    assert snapshots[-1].percent == 100


@pytest.mark.django_db
def test_job_status_of_unknown_or_malformed_id(client):
    assert client.get(f"{URL}/jobs/not-a-uuid").status_code == 404
    status = client.get(f"{URL}/jobs/{uuid.uuid4()}").json()["data"]
    assert status["state"] == "pending"


@pytest.mark.django_db
def test_requires_authentication(celery_inline):
    anonymous = Client()

    assert anonymous.post(URL, {}, content_type="application/json").status_code == 401
    assert (
        anonymous.post(
            f"{URL}/preview", {}, content_type="application/json"
        ).status_code
        == 401
    )
    assert anonymous.get(f"{URL}/jobs/{uuid.uuid4()}").status_code == 401
