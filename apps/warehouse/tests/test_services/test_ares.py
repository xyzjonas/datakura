import io
import json
import urllib.error
from unittest import mock

import pytest

from apps.warehouse.core.exceptions import (
    AresInvalidIcoError,
    AresNotFoundError,
    AresUnavailableError,
)
from apps.warehouse.core.services.ares import ares_service, normalize_ico

VALID_ICO = "27082440"

FULL = {
    "ico": VALID_ICO,
    "obchodniJmeno": "Alza.cz a.s.",
    "dic": "CZ27082440",
    "sidlo": {
        "nazevUlice": "Jateční",
        "cisloDomovni": 1522,
        "cisloOrientacni": 33,
        "nazevObce": "Praha",
        "nazevCastiObce": "Holešovice",
        "psc": 17000,
    },
}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _urlopen(payload):
    return mock.patch(
        "urllib.request.urlopen",
        return_value=_Resp(json.dumps(payload).encode()),
    )


@pytest.mark.parametrize(
    "raw, expected",
    [
        (VALID_ICO, VALID_ICO),
        (" 270 824 40 ", VALID_ICO),
        ("25596641", "25596641"),
        ("00000019", "00000019"),
        ("19", "00000019"),  # short IČO is left-padded
    ],
)
def test_normalize_ico_valid(raw, expected):
    assert normalize_ico(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "abc", "2708244A", "270824401", "27082441", "١٢٣٤٥٦٧٨", "12.34"],
)
def test_normalize_ico_invalid(raw):
    with pytest.raises(AresInvalidIcoError):
        normalize_ico(raw)


@pytest.mark.parametrize(
    "seat, street, city, psc",
    [
        (FULL["sidlo"], "Jateční 1522/33", "Praha", "170 00"),
        (
            {
                "nazevUlice": "Hlavní",
                "cisloDomovni": 5,
                "nazevObce": "Brno",
                "psc": "60200",
            },
            "Hlavní 5",
            "Brno",
            "602 00",
        ),
        # village without a street
        (
            {"cisloDomovni": 12, "nazevObce": "Lhota", "psc": 25001},
            "Lhota 12",
            "Lhota",
            "250 01",
        ),
        ({"textovaAdresa": "Někde 1", "nazevObce": "Praha"}, "Někde 1", "Praha", None),
        ({}, None, None, None),
    ],
)
def test_lookup_maps_address(seat, street, city, psc):
    payload = {**FULL, "sidlo": seat}
    with _urlopen(payload):
        company = ares_service.lookup(VALID_ICO)
    assert company.name == "Alza.cz a.s."
    assert company.identification == VALID_ICO
    assert company.tax_identification == "CZ27082440"
    assert company.state == "CZ"
    assert (company.street, company.city, company.postal_code) == (street, city, psc)


def test_lookup_without_dic():
    with _urlopen({k: v for k, v in FULL.items() if k != "dic"}):
        assert ares_service.lookup(VALID_ICO).tax_identification is None


def test_lookup_invalid_ico_does_not_call_ares():
    with mock.patch("urllib.request.urlopen") as urlopen:
        with pytest.raises(AresInvalidIcoError):
            ares_service.lookup("123")
    urlopen.assert_not_called()


def _http_error(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "side_effect, exc",
    [
        (_http_error(404), AresNotFoundError),
        (_http_error(500), AresUnavailableError),
        (_http_error(429), AresUnavailableError),
        (urllib.error.URLError("down"), AresUnavailableError),
        (TimeoutError(), AresUnavailableError),
    ],
)
def test_lookup_failures(side_effect, exc):
    with mock.patch("urllib.request.urlopen", side_effect=side_effect):
        with pytest.raises(exc):
            ares_service.lookup(VALID_ICO)


@pytest.mark.parametrize(
    "body", [b"not json", b"[]", b"{}", json.dumps({"ico": VALID_ICO}).encode()]
)
def test_lookup_malformed_response(body):
    with mock.patch("urllib.request.urlopen", return_value=_Resp(body)):
        with pytest.raises(AresUnavailableError):
            ares_service.lookup(VALID_ICO)
