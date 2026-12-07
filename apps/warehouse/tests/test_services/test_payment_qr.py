import base64
from decimal import Decimal

import pytest

from apps.warehouse.core.services import payment_qr

IBAN = "CZ6508000000192000145399"


@pytest.mark.parametrize(
    ("iban", "valid"),
    [
        (IBAN, True),
        ("DE89370400440532013000", True),
        ("GB82WEST12345698765432", True),
        ("CZ6508000000192000145398", False),
        ("", False),
        ("cz6508000000192000145399", False),  # must be normalized first
        ("CZ65", False),
    ],
)
def test_is_valid_iban(iban, valid) -> None:
    assert payment_qr.is_valid_iban(iban) is valid


def test_normalize_iban() -> None:
    assert payment_qr.normalize_iban(" cz65 0800 0000 1920 0014 5399 ") == IBAN
    assert payment_qr.normalize_iban(None) == ""


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("INV-2026-0042", "20260042"),
        ("12345678901234", "5678901234"),  # max 10 digits
        ("ABC", ""),
        (None, ""),
    ],
)
def test_variable_symbol(code, expected) -> None:
    assert payment_qr.variable_symbol(code) == expected


@pytest.mark.parametrize(
    ("amount", "expected_amount"),
    [
        (Decimal("1210"), "1210.00"),
        (1210.5, "1210.50"),
        (0.005, "0.01"),
        (Decimal("99.999"), "100.00"),
    ],
)
def test_spayd_amount_formatting(amount, expected_amount) -> None:
    spayd = payment_qr.build_spayd(
        iban=IBAN, amount=amount, currency="czk", invoice_code="FV-1"
    )

    assert spayd == f"SPD*1.0*ACC:{IBAN}*AM:{expected_amount}*CC:CZK*X-VS:1"


@pytest.mark.parametrize("amount", [0, -5, Decimal("0.004")])
def test_spayd_none_without_positive_amount(amount) -> None:
    assert payment_qr.build_spayd(iban=IBAN, amount=amount, currency="CZK") is None


@pytest.mark.parametrize("iban", ["", "CZ6508000000192000145398", "garbage"])
def test_spayd_none_without_valid_iban(iban) -> None:
    assert payment_qr.build_spayd(iban=iban, amount=10, currency="CZK") is None


def test_spayd_omits_empty_variable_symbol() -> None:
    spayd = payment_qr.build_spayd(
        iban=IBAN, amount=10, currency="EUR", invoice_code="ABC"
    )

    assert spayd == f"SPD*1.0*ACC:{IBAN}*AM:10.00*CC:EUR"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Faktura č. 5", "MSG:Faktura c. 5"),
        ("a*b", "MSG:a%2Ab"),
        ("x" * 100, "MSG:" + "x" * 60),
        ("   ", None),
    ],
)
def test_spayd_message(message, expected) -> None:
    spayd = payment_qr.build_spayd(
        iban=IBAN, amount=10, currency="CZK", message=message
    )

    assert spayd is not None
    if expected is None:
        assert "MSG" not in spayd
    else:
        assert spayd.endswith(f"*{expected}")


def test_to_png_data_uri() -> None:
    uri = payment_qr.to_png_data_uri("SPD*1.0*ACC:" + IBAN)

    prefix = "data:image/png;base64,"
    assert uri.startswith(prefix)
    assert base64.b64decode(uri[len(prefix) :]).startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize(
    ("iban", "amount", "reason"),
    [
        ("", 10, "empty IBAN"),
        ("CZ6508000000192000145398", 10, "invalid IBAN (ends ...5398)"),
        (IBAN, 0, "non-positive amount"),
        (IBAN, -5, "non-positive amount"),
    ],
)
def test_spayd_skip_is_logged_without_full_iban(caplog, iban, amount, reason) -> None:
    with caplog.at_level("WARNING"):
        assert (
            payment_qr.build_spayd(
                iban=iban, amount=amount, currency="CZK", invoice_code="FV1"
            )
            is None
        )

    assert "FV1" in caplog.text
    assert reason in caplog.text
    assert iban[:-4] not in caplog.text or not iban


@pytest.mark.parametrize(
    ("iban", "amount", "codes"),
    [
        (IBAN, 100, []),
        (" cz65 0800 0000 1920 0014 5399 ", 100, []),
        ("", 10, ["missing_iban"]),
        ("CZ6508000000192000145398", 10, ["invalid_iban"]),
        (IBAN, 0, ["non_positive_total"]),
        (IBAN, -5, ["non_positive_total"]),
        (IBAN, 0.004, ["non_positive_total"]),
    ],
)
def test_validate_payment_qr(iban, amount, codes) -> None:
    issues = payment_qr.validate_payment_qr(iban=iban, amount=amount)

    assert [i.code for i in issues] == codes
    assert all(i.severity == "error" and i.message for i in issues)
