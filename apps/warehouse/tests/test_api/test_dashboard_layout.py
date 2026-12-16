import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.warehouse.core.services.dashboard_layout import DASHBOARD_WIDGET_KEYS
from apps.warehouse.models.printer import UserAppSettings
from apps.warehouse.tests.factories.printer import UserAppSettingsFactory
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/auth/dashboard-layout"


def _item(key: str = "hero", x: int = 0, y: int = 0, w: int = 12, h: int = 3) -> dict:
    return {"key": key, "x": x, "y": y, "w": w, "h": h}


@pytest.fixture
def client(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _put(client: Client, items):
    return client.put(URL, data={"items": items}, content_type="application/json")


def test_get_returns_null_when_nothing_stored(client: Client) -> None:
    response = client.get(URL)

    assert response.status_code == 200
    assert response.json()["data"] == {"items": None}


def test_get_returns_stored_layout(client: Client, user: User) -> None:
    UserAppSettingsFactory(
        user=user,
        default_barcode_printer=None,
        dashboard_layout=[_item("activeOrders")],
    )

    response = client.get(URL)

    assert response.json()["data"]["items"] == [_item("activeOrders")]


def test_put_saves_layout_and_creates_settings(client: Client, user: User) -> None:
    items = [_item("hero"), _item("monthlyProfit", x=0, y=3, w=4, h=2)]

    response = _put(client, items)

    assert response.status_code == 200
    assert response.json()["data"]["items"] == items
    assert UserAppSettings.objects.get(user=user).dashboard_layout == items
    assert client.get(URL).json()["data"]["items"] == items


def test_put_keeps_other_settings(client: Client, user: User) -> None:
    settings_obj: UserAppSettings = UserAppSettingsFactory(user=user)  # type: ignore[assignment]

    _put(client, [_item()])

    settings_obj.refresh_from_db()
    assert settings_obj.default_barcode_printer is not None


def test_put_empty_layout_is_allowed(client: Client) -> None:
    response = _put(client, [])

    assert response.status_code == 200
    assert response.json()["data"]["items"] == []
    assert client.get(URL).json()["data"]["items"] == []


def test_put_replaces_previous_layout(client: Client) -> None:
    _put(client, [_item("hero"), _item("activeOrders", y=3, w=4, h=2)])
    _put(client, [_item("monthlyTurnover", w=6, h=2)])

    assert client.get(URL).json()["data"]["items"] == [
        _item("monthlyTurnover", w=6, h=2)
    ]


@pytest.mark.parametrize("key", sorted(DASHBOARD_WIDGET_KEYS))
def test_put_accepts_every_known_widget(client: Client, key: str) -> None:
    assert _put(client, [_item(key)]).status_code == 200


@pytest.mark.parametrize(
    "items",
    [
        pytest.param([_item("nope")], id="unknown-key"),
        pytest.param([_item("hero"), _item("hero", y=3)], id="duplicate-key"),
        pytest.param([_item(x=-1)], id="negative-x"),
        pytest.param([_item(y=-1)], id="negative-y"),
        pytest.param([_item(w=0)], id="zero-width"),
        pytest.param([_item(h=0)], id="zero-height"),
        pytest.param([_item(w=-2)], id="negative-width"),
        pytest.param([_item(x=1, w=12)], id="overflows-columns-by-one"),
        pytest.param([_item(x=12, w=1)], id="starts-outside-grid"),
        pytest.param([_item(w=13)], id="too-wide"),
        pytest.param([_item(h=51)], id="too-tall"),
        pytest.param([_item(y=1001)], id="too-far-down"),
    ],
)
def test_put_invalid_layout_rejected_and_not_stored(client: Client, items) -> None:
    _put(client, [_item("activeOrders", w=4)])

    response = _put(client, items)

    assert response.status_code == 422
    assert client.get(URL).json()["data"]["items"] == [_item("activeOrders", w=4)]


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param({"key": "hero", "x": 0, "y": 0, "w": 1.5, "h": 1}, id="float"),
        pytest.param({"key": "hero", "x": 0, "y": 0, "w": "abc", "h": 1}, id="string"),
        pytest.param({"key": "hero", "x": 0, "y": 0, "w": None, "h": 1}, id="null"),
        pytest.param({"key": "hero", "x": 0, "y": 0, "h": 1}, id="missing-field"),
    ],
)
def test_put_non_integer_or_missing_values_rejected(client: Client, bad) -> None:
    assert _put(client, [bad]).status_code == 422


def test_put_boundary_values_accepted(client: Client) -> None:
    response = _put(client, [_item("hero", x=11, y=1000, w=1, h=50)])

    assert response.status_code == 200


def test_delete_resets_to_default(client: Client, user: User) -> None:
    _put(client, [_item()])

    response = client.delete(URL)

    assert response.status_code == 200
    assert response.json()["data"] == {"items": None}
    assert UserAppSettings.objects.get(user=user).dashboard_layout is None
    assert client.get(URL).json()["data"]["items"] is None


def test_delete_without_stored_settings_is_ok(client: Client, user: User) -> None:
    assert client.delete(URL).status_code == 200
    assert not UserAppSettings.objects.filter(user=user).exists()


def test_layouts_are_isolated_per_user(client: Client, user: User) -> None:
    other: User = UserFactory()  # type: ignore[assignment]
    other_client = Client()
    other_client.force_login(other)

    _put(client, [_item("hero")])
    _put(other_client, [_item("activeOrders", w=4)])
    other_client.delete(URL)

    assert client.get(URL).json()["data"]["items"] == [_item("hero")]
    assert other_client.get(URL).json()["data"]["items"] is None


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_unauthenticated_rejected(db, method: str) -> None:
    response = getattr(Client(), method)(
        URL, data={"items": []}, content_type="application/json"
    )

    assert response.status_code in (401, 403)
