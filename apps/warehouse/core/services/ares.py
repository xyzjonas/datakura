"""Lookup of Czech companies in ARES (public business registry) by IČO."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from django.conf import settings

from apps.warehouse.core.exceptions import (
    AresInvalidIcoError,
    AresNotFoundError,
    AresUnavailableError,
)
from apps.warehouse.core.schemas.customer import AresCompanySchema


def normalize_ico(ico: str) -> str:
    """Strip spaces, left-pad to 8 digits and validate the format + modulo-11 checksum."""
    value = re.sub(r"\s+", "", ico or "")
    if not value.isascii() or not value.isdigit() or len(value) > 8:
        raise AresInvalidIcoError("IČO musí obsahovat 8 číslic")
    value = value.zfill(8)
    total = sum(int(d) * w for d, w in zip(value[:7], range(8, 1, -1)))
    check = (11 - total % 11) % 10
    if check != int(value[7]):
        raise AresInvalidIcoError("IČO má neplatný kontrolní součet")
    return value


def _format_psc(psc: Any) -> str | None:
    digits = re.sub(r"\D", "", str(psc or ""))
    if len(digits) != 5:
        return str(psc) if psc else None
    return f"{digits[:3]} {digits[3:]}"


def _street(seat: dict[str, Any]) -> str | None:
    number = str(seat.get("cisloDomovni") or "")
    if seat.get("cisloOrientacni"):
        number += (
            f"/{seat['cisloOrientacni']}{seat.get('cisloOrientacniPismeno') or ''}"
        )
    # villages have no street: the house number follows the municipality (or its part)
    name = seat.get("nazevUlice") or seat.get("nazevCastiObce") or seat.get("nazevObce")
    if not seat.get("nazevUlice") and not number:
        return seat.get("textovaAdresa") or None
    return " ".join(p for p in (name, number) if p)


def map_company(data: dict[str, Any]) -> AresCompanySchema:
    seat = data.get("sidlo") or {}
    return AresCompanySchema(
        name=data["obchodniJmeno"],
        identification=str(data["ico"]).zfill(8),
        tax_identification=data.get("dic") or None,
        street=_street(seat),
        city=seat.get("nazevObce") or None,
        postal_code=_format_psc(seat.get("psc")),
        state="CZ",
    )


class AresService:
    def lookup(self, ico: str) -> AresCompanySchema:
        ico = normalize_ico(ico)
        url = f"{settings.ARES_API_URL.rstrip('/')}/{ico}"
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(
                request, timeout=settings.ARES_TIMEOUT_SECONDS
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return map_company(payload)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise AresNotFoundError(f"IČO {ico} nebylo v ARES nalezeno") from e
            raise AresUnavailableError(f"ARES vrátil chybu {e.code}") from e
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            # URLError / timeout / bad JSON / unexpected structure
            raise AresUnavailableError(
                "ARES je nedostupný nebo vrátil neplatnou odpověď"
            ) from e


ares_service = AresService()
