from decimal import Decimal
from typing import cast

import pytest
from django.contrib.auth.models import Permission, User
from django.test import Client

from apps.warehouse.models.stock_adjustment import (
    StockAdjustment,
    StockAdjustmentStatus,
)
from apps.warehouse.tests.factories.stock_adjustment import (
    StockAdjustmentFactory,
    StockAdjustmentSnapshotFactory,
)
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import WarehouseItemFactory

pytestmark = pytest.mark.django_db

PREFIX = "/api/v1/stock-adjustments"


def _client(user: User | None) -> Client:
    client = Client()
    if user is not None:
        client.force_login(user)
    return client


def _approver() -> User:
    user = cast(User, UserFactory())
    user.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="warehouse", codename="confirm_stock_adjustment"
        )
    )
    return user


USERS = {
    "anonymous": lambda: None,
    "plain": lambda: UserFactory(),
    "permitted": _approver,
    "superuser": lambda: UserFactory(superuser=True),
}

# (method, path, body) of routes open to every logged in user
OPEN_ROUTES = [
    ("get", "", None),
    ("get", "/permission", None),
]
# routes requiring the confirm permission
CONFIRM_ROUTES = [
    ("get", "/snapshots", None),
    ("post", "/snapshots", {"period_from": "2025-01-01", "period_to": "2025-12-31"}),
    ("post", "/1/approve", {}),
    ("post", "/1/reject", {}),
    ("delete", "/snapshots/1", None),
]


def _call(client, method, path, body):
    kwargs = (
        {"data": body, "content_type": "application/json"} if body is not None else {}
    )
    return getattr(client, method)(PREFIX + path, **kwargs)


@pytest.mark.parametrize(("method", "path", "body"), OPEN_ROUTES)
@pytest.mark.parametrize("who", list(USERS))
def test_open_routes_auth_matrix(method, path, body, who):
    status = _call(_client(USERS[who]()), method, path, body).status_code
    assert status == (401 if who == "anonymous" else 200)


@pytest.mark.parametrize(("method", "path", "body"), CONFIRM_ROUTES)
@pytest.mark.parametrize("who", list(USERS))
def test_confirm_routes_auth_matrix(method, path, body, who):
    status = _call(_client(USERS[who]()), method, path, body).status_code
    if who == "anonymous":
        assert status == 401
    elif who == "plain":
        assert status == 403
    else:
        # authorized: reaches the handler (id 1 does not exist => 404, snapshot => 200)
        assert status in (200, 404)


def test_create_requires_login():
    item = WarehouseItemFactory(amount=5)
    response = _call(_client(None), "post", "", {"item_id": item.pk, "delta": "1"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    ("who", "status", "amount"),
    [
        ("plain", "pending", "10"),
        ("permitted", "confirmed", "7"),
        ("superuser", "confirmed", "7"),
    ],
)
def test_create(who, status, amount):
    item = WarehouseItemFactory(amount=Decimal("10"))
    response = _call(
        _client(USERS[who]()),
        "post",
        "",
        {"item_id": item.pk, "delta": "-3", "note": "recount"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == status
    assert Decimal(data["delta"]) == -3
    assert data["reason"] == "inventory_correction"
    assert data["product_code"] == item.stock_product.code
    item.refresh_from_db()
    assert item.amount == Decimal(amount)


@pytest.mark.parametrize(
    ("body_extra", "status"),
    [
        ({"delta": "0"}, 400),
        ({"delta": "-10.5"}, 409),
        ({"delta": "abc"}, 422),
        ({"delta": "1", "reason": "nope"}, 422),
        ({"item_id": 999999, "delta": "1"}, 404),
    ],
)
def test_create_errors(body_extra, status):
    item = WarehouseItemFactory(amount=Decimal("10"))
    body = {"item_id": item.pk, **body_extra}
    assert _call(_client(_approver()), "post", "", body).status_code == status
    assert StockAdjustment.objects.count() == 0
    item.refresh_from_db()
    assert item.amount == 10


def test_list_and_filters():
    pending = StockAdjustmentFactory()
    done = StockAdjustmentFactory(status=StockAdjustmentStatus.CONFIRMED)
    client = _client(UserFactory())

    data = client.get(PREFIX).json()["data"]
    assert data["count"] == 2
    only = client.get(f"{PREFIX}?status=pending").json()["data"]
    assert [i["id"] for i in only["items"]] == [pending.pk]
    only = client.get(f"{PREFIX}?product_id={done.stock_product_id}").json()["data"]
    assert [i["id"] for i in only["items"]] == [done.pk]
    assert client.get(f"{PREFIX}?status=bogus").status_code == 422


def test_permission_endpoint():
    assert _client(UserFactory()).get(f"{PREFIX}/permission").json()["data"] == {
        "can_confirm": False
    }
    assert _client(_approver()).get(f"{PREFIX}/permission").json()["data"] == {
        "can_confirm": True
    }


def test_approve_and_reject_flow():
    item = WarehouseItemFactory(amount=Decimal("10"))
    plain = _client(UserFactory())
    admin = _client(UserFactory(superuser=True))
    first = _call(plain, "post", "", {"item_id": item.pk, "delta": "-2"}).json()["data"]
    second = _call(plain, "post", "", {"item_id": item.pk, "delta": "-1"}).json()[
        "data"
    ]

    approved = _call(admin, "post", f"/{first['id']}/approve", {"note": "ok"})
    rejected = _call(admin, "post", f"/{second['id']}/reject", {"note": "no"})

    assert approved.json()["data"]["status"] == "confirmed"
    assert approved.json()["data"]["decision_note"] == "ok"
    assert rejected.json()["data"]["status"] == "rejected"
    item.refresh_from_db()
    assert item.amount == 8
    # already decided
    assert _call(admin, "post", f"/{first['id']}/approve", {}).status_code == 409
    assert _call(admin, "post", f"/{second['id']}/reject", {}).status_code == 409
    assert _call(admin, "post", "/999999/approve", {}).status_code == 404


def test_snapshot_lifecycle():
    admin = _client(UserFactory(superuser=True))
    item = WarehouseItemFactory(amount=Decimal("10"))
    created = _call(admin, "post", "", {"item_id": item.pk, "delta": "4"}).json()[
        "data"
    ]
    today = StockAdjustment.objects.get(pk=created["id"]).decided_at.date().isoformat()

    snapshot = _call(
        admin, "post", "/snapshots", {"period_from": today, "period_to": today}
    )
    data = snapshot.json()["data"]
    assert snapshot.status_code == 200
    assert data["adjustments_count"] == 1
    assert data["lines"][0]["net"] == "4.0000"
    assert _call(admin, "get", "/snapshots", None).json()["data"][0]["id"] == data["id"]

    # period end before start
    bad = _call(
        admin, "post", "/snapshots", {"period_from": today, "period_to": "2000-01-01"}
    )
    assert bad.status_code == 400

    other = StockAdjustmentSnapshotFactory()
    assert _call(admin, "delete", f"/snapshots/{data['id']}", None).status_code == 409
    assert _call(admin, "delete", f"/snapshots/{other.pk}", None).status_code == 200
    assert _call(admin, "delete", f"/snapshots/{data['id']}", None).status_code == 200
    assert _call(admin, "delete", f"/snapshots/{data['id']}", None).status_code == 404
