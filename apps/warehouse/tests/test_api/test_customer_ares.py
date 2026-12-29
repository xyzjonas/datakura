import json
import urllib.error
from unittest import mock

import pytest
from django.test import Client

from apps.warehouse.tests.test_services.test_ares import FULL, VALID_ICO, _Resp

URL = "/api/v1/customers/ares/"


@pytest.fixture
def auth_client(db, django_user_model) -> Client:
    user = django_user_model.objects.create_user("ares", password="pw")
    client = Client()
    client.force_login(user)
    return client


def test_ares_ok(auth_client):
    with mock.patch(
        "urllib.request.urlopen", return_value=_Resp(json.dumps(FULL).encode())
    ):
        res = auth_client.get(URL + VALID_ICO)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["name"] == "Alza.cz a.s."
    assert data["identification"] == VALID_ICO
    assert data["tax_identification"] == "CZ27082440"
    assert data["street"] == "Jateční 1522/33"
    assert data["city"] == "Praha"
    assert data["postal_code"] == "170 00"
    assert data["state"] == "CZ"


@pytest.mark.parametrize(
    "ico, side_effect, status, code",
    [
        ("12345678", None, 400, "ARES_0001"),
        ("abc", None, 400, "ARES_0001"),
        (VALID_ICO, urllib.error.HTTPError("u", 404, "x", {}, None), 404, "ARES_0002"),  # type: ignore[arg-type]
        (VALID_ICO, urllib.error.HTTPError("u", 503, "x", {}, None), 502, "ARES_0003"),  # type: ignore[arg-type]
        (VALID_ICO, TimeoutError(), 502, "ARES_0003"),
    ],
)
def test_ares_errors(auth_client, ico, side_effect, status, code):
    with mock.patch("urllib.request.urlopen", side_effect=side_effect):
        res = auth_client.get(URL + ico)
    assert res.status_code == status
    assert res.json()["error"]["error_code"] == code


def test_ares_requires_auth(db):
    assert Client().get(URL + VALID_ICO).status_code == 401
