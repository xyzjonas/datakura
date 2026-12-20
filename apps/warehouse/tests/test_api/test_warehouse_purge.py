import uuid
from typing import cast

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.warehouse.models.warehouse import WarehouseItem
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import (
    WarehouseFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)

pytestmark = pytest.mark.django_db

URL = "/api/v1/warehouse-purge"


def logged_in(**kwargs) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(**kwargs)))
    return client


@pytest.fixture
def http(celery_inline) -> Client:
    return logged_in(superuser=True)


@pytest.fixture
def warehouse():
    warehouse = WarehouseFactory(name="Main")
    WarehouseItemFactory.create_batch(
        2, location=WarehouseLocationFactory(warehouse=warehouse)
    )
    return warehouse


def post(client: Client, warehouse_id: int, name: str):
    return client.post(
        f"{URL}/{warehouse_id}", {"confirm_name": name}, content_type="application/json"
    )


def test_anonymous_is_rejected(celery_inline, warehouse):
    anonymous = Client()

    assert post(anonymous, warehouse.pk, "Main").status_code == 401
    assert anonymous.get(f"{URL}/jobs/{uuid.uuid4()}").status_code == 401
    assert WarehouseItem.objects.count() == 2


def test_non_superuser_is_forbidden(celery_inline, warehouse):
    client = logged_in()

    assert post(client, warehouse.pk, "Main").status_code == 403
    assert client.get(f"{URL}/jobs/{uuid.uuid4()}").status_code == 403
    assert WarehouseItem.objects.count() == 2


def test_purge_job_deletes_stock_and_reports_counts(http, warehouse):
    started = post(http, warehouse.pk, "Main")
    assert started.status_code == 202
    job_id = started.json()["data"]["job_id"]

    status = http.get(f"{URL}/jobs/{job_id}").json()["data"]

    assert status["state"] == "succeeded"
    assert status["percent"] == 100
    assert status["result"]["items_deleted"] == 2
    assert not WarehouseItem.objects.exists()


def test_unknown_warehouse_is_404(http):
    assert post(http, 9999, "Main").status_code == 404


@pytest.mark.parametrize("name", ["", "main", "Main ", "Other"])
def test_wrong_confirmation_does_not_purge(http, warehouse, name):
    response = post(http, warehouse.pk, name)

    # surrounding whitespace is stripped, so "Main " is still a match
    if name.strip() == "Main":
        assert response.status_code == 202
    else:
        assert response.status_code == 400
        assert WarehouseItem.objects.count() == 2


@pytest.mark.parametrize("job_id", ["nope", "123"])
def test_malformed_job_id_is_404(http, job_id):
    assert http.get(f"{URL}/jobs/{job_id}").status_code == 404


def test_unknown_job_is_pending(http):
    status = http.get(f"{URL}/jobs/{uuid.uuid4()}").json()["data"]

    assert status["state"] == "pending"
    assert status["result"] is None


def test_warehouse_list_exposes_ids_for_the_purge_select(http, warehouse):
    data = http.get("/api/v1/warehouse/warehouses").json()["data"]

    assert [(w["id"], w["name"]) for w in data] == [(warehouse.pk, "Main")]
