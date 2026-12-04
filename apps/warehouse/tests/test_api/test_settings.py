from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.settings import routes
from apps.warehouse.models.settings import GlobalSettings
from apps.warehouse.tests.factories.settings import GlobalSettingsFactory


def test_get_global_settings_defaults_to_no_minimum(db) -> None:
    client = TestClient(routes)

    response = client.get("")

    assert response.status_code == 200
    assert response.json()["data"]["minimum_item_value"] == 0.0


def test_get_global_settings_returns_stored_value(db) -> None:
    GlobalSettingsFactory(minimum_item_value=5)
    client = TestClient(routes)

    response = client.get("")

    assert response.json()["data"]["minimum_item_value"] == 5.0


@pytest.mark.parametrize("value", [0, 0.5, 20, 1234.5678])
def test_update_global_settings(db, value) -> None:
    client = TestClient(routes)

    response = client.put("", json={"minimum_item_value": value})

    assert response.status_code == 200
    assert response.json()["data"]["minimum_item_value"] == value
    assert float(GlobalSettings.load().minimum_item_value) == value
    assert GlobalSettings.objects.count() == 1


def test_update_global_settings_rejects_negative_value(db) -> None:
    client = TestClient(routes)

    response = client.put("", json={"minimum_item_value": -1})

    assert response.status_code == 422
    assert GlobalSettings.load().minimum_item_value == 0


def test_get_global_settings_code_sequence_defaults_to_yearly(db) -> None:
    response = TestClient(routes).get("")

    assert response.json()["data"]["code_sequence"] == "yearly"


@pytest.mark.parametrize("value", ["monthly", "yearly"])
def test_update_global_settings_code_sequence(db, value) -> None:
    response = TestClient(routes).put(
        "", json={"minimum_item_value": 0, "code_sequence": value}
    )

    assert response.status_code == 200
    assert response.json()["data"]["code_sequence"] == value
    assert GlobalSettings.load().code_sequence == value


def test_update_global_settings_without_code_sequence_keeps_it(db) -> None:
    GlobalSettingsFactory(code_sequence="monthly")

    response = TestClient(routes).put("", json={"minimum_item_value": 3})

    assert response.status_code == 200
    assert response.json()["data"]["code_sequence"] == "monthly"


def test_update_global_settings_code_sequence_only_keeps_minimum_value(db) -> None:
    GlobalSettingsFactory(minimum_item_value=7)

    response = TestClient(routes).put("", json={"code_sequence": "monthly"})

    assert response.status_code == 200
    assert response.json()["data"]["minimum_item_value"] == 7.0
    assert response.json()["data"]["code_sequence"] == "monthly"


@pytest.mark.parametrize("value", ["weekly", "", "YEARLY", 1])
def test_update_global_settings_rejects_unknown_code_sequence(db, value) -> None:
    response = TestClient(routes).put(
        "", json={"minimum_item_value": 0, "code_sequence": value}
    )

    assert response.status_code == 422
    assert GlobalSettings.load().code_sequence == "yearly"


def test_get_global_settings_minimum_markup_defaults_to_off(db) -> None:
    response = TestClient(routes).get("")

    assert response.json()["data"]["minimum_markup_percent"] == 0.0


@pytest.mark.parametrize("value", [0, 0.5, 15, 33.33, 250])
def test_update_global_settings_minimum_markup(db, value) -> None:
    response = TestClient(routes).put("", json={"minimum_markup_percent": value})

    assert response.status_code == 200
    assert response.json()["data"]["minimum_markup_percent"] == value
    assert float(GlobalSettings.load().minimum_markup_percent) == value


@pytest.mark.parametrize("value", [-1, -0.01, 100001])
def test_update_global_settings_rejects_invalid_minimum_markup(db, value) -> None:
    response = TestClient(routes).put("", json={"minimum_markup_percent": value})

    assert response.status_code == 422
    assert GlobalSettings.load().minimum_markup_percent == 0


def test_update_global_settings_without_markup_keeps_it(db) -> None:
    GlobalSettingsFactory(minimum_markup_percent=20)

    response = TestClient(routes).put("", json={"minimum_item_value": 3})

    assert response.status_code == 200
    assert response.json()["data"]["minimum_markup_percent"] == 20.0


def test_get_global_settings_selling_price_coefficient_defaults_to_off(db) -> None:
    response = TestClient(routes).get("")

    assert response.json()["data"]["selling_price_coefficient"] == 0.0


@pytest.mark.parametrize("value", [0, 0.9999, 1, 1.25, 1.3333, 1000])
def test_update_global_settings_selling_price_coefficient(db, value) -> None:
    response = TestClient(routes).put("", json={"selling_price_coefficient": value})

    assert response.status_code == 200
    assert response.json()["data"]["selling_price_coefficient"] == value
    assert float(GlobalSettings.load().selling_price_coefficient) == value


@pytest.mark.parametrize("value", [-1, -0.0001, 1000.01])
def test_update_global_settings_rejects_invalid_selling_price_coefficient(
    db, value
) -> None:
    response = TestClient(routes).put("", json={"selling_price_coefficient": value})

    assert response.status_code == 422
    assert GlobalSettings.load().selling_price_coefficient == 0


def test_update_global_settings_without_coefficient_keeps_it(db) -> None:
    GlobalSettingsFactory(selling_price_coefficient=Decimal("1.25"))

    response = TestClient(routes).put("", json={"minimum_item_value": 3})

    assert response.status_code == 200
    assert response.json()["data"]["selling_price_coefficient"] == 1.25


def test_get_global_settings_auto_print_goods_receipt_defaults_to_off(db) -> None:
    client = TestClient(routes)

    response = client.get("")

    assert response.json()["data"]["auto_print_goods_receipt"] is False


@pytest.mark.parametrize("value", [True, False])
def test_update_global_settings_auto_print_goods_receipt(db, value) -> None:
    GlobalSettingsFactory(auto_print_goods_receipt=not value)
    client = TestClient(routes)

    response = client.put("", json={"auto_print_goods_receipt": value})

    assert response.status_code == 200
    assert response.json()["data"]["auto_print_goods_receipt"] is value
    assert GlobalSettings.load().auto_print_goods_receipt is value


def test_update_global_settings_without_auto_print_keeps_it(db) -> None:
    GlobalSettingsFactory(auto_print_goods_receipt=True)
    client = TestClient(routes)

    response = client.put("", json={"minimum_item_value": 3})

    assert response.json()["data"]["auto_print_goods_receipt"] is True


def test_update_global_settings_rejects_invalid_auto_print(db) -> None:
    client = TestClient(routes)

    response = client.put("", json={"auto_print_goods_receipt": "maybe"})

    assert response.status_code == 422
