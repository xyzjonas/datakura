import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from typing import Any
from django.test import Client
from django.utils import timezone

from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.value_correction import (
    ValueCorrectionStatus,
    WarehouseValueCorrection,
    WarehouseValueCorrectionLine,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.settings import (
    CurrencyRateFactory,
    GlobalSettingsFactory,
)
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.value_correction import (
    WarehouseValueCorrectionFactory,
    WarehouseValueCorrectionLineFactory,
)
from apps.warehouse.tests.factories.warehouse import WarehouseItemFactory

URL = "/api/v1/warehouse-value-correction"


@pytest.fixture
def admin(db):
    return UserFactory(superuser=True)


@pytest.fixture
def client(admin, celery_inline) -> Client:
    client = Client()
    client.force_login(admin)
    return client


def stock(price: str, amount: str = "1", **product_kwargs) -> StockProduct:
    product = StockProductFactory.it(purchase_price=Decimal(price), **product_kwargs)
    WarehouseItemFactory.it(stock_product=product, amount=Decimal(amount))
    return product


def post(client: Client, path: str, target) -> Any:
    return client.post(
        f"{URL}{path}", {"target_value": target}, content_type="application/json"
    )


def run(client: Client, target) -> dict:
    response = post(client, "", target)
    assert response.status_code == 202, response.content
    job_id = response.json()["data"]["job_id"]
    status = client.get(f"{URL}/jobs/{job_id}")
    assert status.status_code == 200, status.content
    return status.json()["data"]


# ---------------------------------------------------------------- permissions

# Fixed (not uuid4()) so parametrize ids are identical across xdist workers.
UNKNOWN_JOB_ID = "6f1c2b5e-3a47-4c1e-9d0a-5b8e7f2a4c10"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "method, path",
    [("post", "/preview"), ("post", ""), ("get", f"/jobs/{UNKNOWN_JOB_ID}")],
)
def test_anonymous_is_rejected(method, path):
    response = getattr(Client(), method)(
        f"{URL}{path}", {"target_value": 1}, content_type="application/json"
    )
    assert response.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize(
    "method, path",
    [("post", "/preview"), ("post", ""), ("get", f"/jobs/{UNKNOWN_JOB_ID}")],
)
def test_regular_user_is_forbidden(method, path, user):
    stock("10.00")
    client = Client()
    client.force_login(user)
    response = getattr(client, method)(
        f"{URL}{path}", {"target_value": 1}, content_type="application/json"
    )
    assert response.status_code == 403


# -------------------------------------------------------------------- preview


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, factor, expected_price",
    [
        ("800", "0.8", "8.00"),  # decrease
        ("1000", "1", "10.00"),  # unchanged
        ("1500", "1.5", "15.00"),  # increase
    ],
)
def test_preview_happy_path(client, target, factor, expected_price):
    product = stock("10.00", "100")

    response = post(client, "/preview", target)

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["currency"] == "CZK"
    assert Decimal(data["current_value"]) == Decimal("1000")
    assert Decimal(data["factor"]) == Decimal(factor)
    assert Decimal(data["expected_value"]) == Decimal(target)
    assert Decimal(data["expected_residual"]) == 0
    assert data["affected_count"] == 1
    [row] = data["products"]
    assert row["code"] == product.code
    assert row["product_id"] == product.pk
    assert Decimal(row["old_price"]) == Decimal("10.00")
    assert Decimal(row["new_price"]) == Decimal(expected_price)
    # preview never writes
    product.refresh_from_db()
    assert product.purchase_price == Decimal("10.00")
    assert not WarehouseValueCorrection.objects.exists()


@pytest.mark.django_db
def test_preview_reports_rounding_residual(client):
    stock("0.03", "1000")  # value 30.00

    data = post(client, "/preview", "15").json()["data"]

    # 0.03 * 0.5 = 0.015 -> 0.02 (half up), value 20.00 instead of 15.00
    assert Decimal(data["expected_value"]) == Decimal("20.00")
    assert Decimal(data["expected_residual"]) == Decimal("5.00")


@pytest.mark.django_db
@pytest.mark.parametrize("target", ["-1", "-0.01"])
def test_negative_target_is_rejected(client, target):
    stock("10.00")
    assert post(client, "/preview", target).status_code == 422
    assert post(client, "", target).status_code == 422


@pytest.mark.django_db
def test_missing_target_is_rejected(client):
    response = client.post(f"{URL}/preview", {}, content_type="application/json")
    assert response.status_code == 422


@pytest.mark.django_db
def test_nothing_in_stock_is_rejected(client):
    assert post(client, "/preview", "100").status_code == 400
    assert post(client, "", "100").status_code == 400
    assert not WarehouseValueCorrection.objects.exists()


@pytest.mark.django_db
def test_unpriced_or_empty_stock_is_not_affected(client):
    priced = stock("10.00", "10")
    stock("0.00", "10")  # no price
    stock("5.00", "0")  # no stock
    StockProductFactory.it(purchase_price=Decimal("7.00"))  # never stocked

    data = post(client, "/preview", "50").json()["data"]

    assert data["affected_count"] == 1
    assert [p["code"] for p in data["products"]] == [priced.code]
    assert Decimal(data["current_value"]) == Decimal("100.00")


@pytest.mark.django_db
def test_preview_lists_only_the_biggest_products(client, monkeypatch):
    from apps.warehouse.core.services import warehouse_value_correction as module

    monkeypatch.setattr(module, "PREVIEW_LIMIT", 2)
    for price in ("1.00", "30.00", "20.00"):
        stock(price)

    data = post(client, "/preview", "100").json()["data"]

    assert data["affected_count"] == 3
    assert [Decimal(p["old_price"]) for p in data["products"]] == [
        Decimal("30.00"),
        Decimal("20.00"),
    ]


@pytest.mark.django_db
def test_non_base_currency_is_converted_with_exchange_rate(client):
    GlobalSettingsFactory()
    CurrencyRateFactory(currency="EUR", rate=Decimal("25"))
    czk = stock("100.00", "1")  # 100 CZK
    eur = stock("4.00", "1", currency="EUR")  # 100 CZK

    data = post(client, "/preview", "100").json()["data"]

    assert Decimal(data["current_value"]) == Decimal("200.00")
    assert Decimal(data["factor"]) == Decimal("0.5")
    prices = {p["code"]: Decimal(p["new_price"]) for p in data["products"]}
    # each price is scaled in its own currency
    assert prices == {czk.code: Decimal("50.00"), eur.code: Decimal("2.00")}


@pytest.mark.django_db
def test_missing_exchange_rate_is_rejected(client):
    stock("4.00", "1", currency="EUR")
    assert post(client, "/preview", "100").status_code == 400


# ------------------------------------------------------------------ the job


@pytest.mark.django_db
def test_run_rescales_prices_and_records_everything(client, admin):
    first = stock("10.00", "60")  # 600
    second = stock("20.00", "20")  # 400

    status = run(client, "800")

    assert status["state"] == "succeeded"
    result = status["result"]
    assert (result["updated"], result["skipped"], result["failed"]) == (2, 0, 0)
    assert Decimal(result["value_before"]) == Decimal("1000.00")
    assert Decimal(result["value_after"]) == Decimal("800.00")
    assert Decimal(result["residual"]) == 0
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.purchase_price, second.purchase_price) == (
        Decimal("8.00"),
        Decimal("16.00"),
    )

    correction = WarehouseValueCorrection.objects.get()
    assert correction.pk == result["correction_id"]
    assert correction.user == admin
    assert correction.status == ValueCorrectionStatus.SUCCEEDED
    assert correction.factor == Decimal("0.8")
    assert correction.target_value == Decimal("800.00")
    assert correction.value_before == Decimal("1000.00")
    lines = {
        line.product_code: line for line in WarehouseValueCorrectionLine.objects.all()
    }
    assert lines[first.code].old_price == Decimal("10.00")
    assert lines[first.code].new_price == Decimal("8.00")
    assert lines[first.code].amount == Decimal("60")
    assert lines[first.code].product == first
    assert lines[second.code].new_price == Decimal("16.00")

    entry = AuditLog.objects.filter(object_id=first.pk, action="update").latest("pk")
    assert entry.changes["purchase_price"] == {"old": "10.0", "new": "8.0"}
    assert entry.user == admin


@pytest.mark.django_db
def test_run_increases_value(client):
    product = stock("10.00", "10")

    status = run(client, "250")

    assert Decimal(status["result"]["value_after"]) == Decimal("250.00")
    product.refresh_from_db()
    assert product.purchase_price == Decimal("25.00")


@pytest.mark.django_db
def test_run_reports_rounding_residual(client):
    stock("0.03", "1000")

    status = run(client, "15")

    assert status["state"] == "succeeded"
    assert Decimal(status["result"]["value_after"]) == Decimal("20.00")
    assert Decimal(status["result"]["residual"]) == Decimal("5.00")
    assert WarehouseValueCorrection.objects.get().residual == Decimal("5.00")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "price, target, reason",
    [
        ("0.01", "1", "Price would round below 0.01"),  # 0.01 * 0.1 -> 0.00
        ("99999999.00", "199999998", "Price would exceed the maximum"),
    ],
)
def test_prices_out_of_range_are_skipped_and_reported(client, price, target, reason):
    # a cheap / expensive product next to a normal one providing the value
    edge = stock(price, "1")
    stock("10.00", "10")

    status = run(client, target)

    assert status["state"] == "succeeded"
    assert status["result"]["skipped"] == 1
    edge.refresh_from_db()
    assert edge.purchase_price == Decimal(price)
    line = WarehouseValueCorrectionLine.objects.get(product=edge)
    assert line.skipped_reason == reason
    assert line.new_price == line.old_price


@pytest.mark.django_db
def test_zero_target_skips_everything(client):
    product = stock("10.00", "10")

    status = run(client, "0")

    assert status["result"]["updated"] == 0
    assert status["result"]["skipped"] == 1
    product.refresh_from_db()
    assert product.purchase_price == Decimal("10.00")


@pytest.mark.django_db
def test_second_correction_is_rejected_while_one_runs(client):
    stock("10.00", "10")
    WarehouseValueCorrectionFactory(status=ValueCorrectionStatus.RUNNING)

    response = post(client, "", "50")

    assert response.status_code == 400
    assert WarehouseValueCorrection.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status, age_hours, allowed",
    [
        (ValueCorrectionStatus.RUNNING, 2, True),  # dead one, past the time limit
        (ValueCorrectionStatus.SUCCEEDED, 0, True),
        (ValueCorrectionStatus.FAILED, 0, True),
    ],
)
def test_finished_or_stale_corrections_do_not_block(client, status, age_hours, allowed):
    stock("10.00", "10")
    old = WarehouseValueCorrectionFactory(status=status)
    WarehouseValueCorrection.objects.filter(pk=old.pk).update(
        created=timezone.now() - timedelta(hours=age_hours)
    )

    assert (post(client, "", "50").status_code == 202) is allowed


@pytest.mark.django_db
def test_correction_survives_deleted_product():
    line = WarehouseValueCorrectionLineFactory()
    product = StockProductFactory.it()
    line.product = product
    line.save()

    product.delete()

    line.refresh_from_db()
    assert line.product is None
    assert line.product_code


@pytest.mark.django_db
def test_failing_product_does_not_abort_the_correction(client, monkeypatch):
    from apps.warehouse.core.services import warehouse_value_correction as module

    stock("10.00", "10")

    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(module.WarehouseValueCorrectionService, "_apply", boom)

    status = run(client, "50")

    assert status["result"]["failed"] == 1
    line = WarehouseValueCorrectionLine.objects.get()
    assert line.skipped_reason == "db down"


@pytest.mark.django_db
def test_job_unknown_or_malformed_id(client):
    unknown = client.get(f"{URL}/jobs/{uuid.uuid4()}")
    assert unknown.status_code == 200
    assert unknown.json()["data"]["state"] == "pending"
    assert client.get(f"{URL}/jobs/not-a-uuid").status_code == 404


@pytest.mark.django_db
def test_run_with_vanished_stock_marks_record_failed(client):
    from apps.warehouse.core.services.warehouse_value_correction import (
        warehouse_value_correction_service,
    )

    correction = WarehouseValueCorrectionFactory()  # nothing in stock

    with pytest.raises(Exception, match="no value to correct"):
        warehouse_value_correction_service.run(correction.pk)

    correction.refresh_from_db()
    assert correction.status == ValueCorrectionStatus.FAILED
    assert "no value to correct" in correction.error
