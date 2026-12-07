"""Payment QR code (Czech SPAYD) and IBAN helpers."""

from __future__ import annotations

import base64
import io
import logging
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

import segno

logger = logging.getLogger(__name__)

_IBAN_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")
_MAX_MESSAGE = 60
_MAX_VS = 10


def normalize_iban(value: str | None) -> str:
    """Uppercase, no whitespace."""
    return re.sub(r"\s+", "", value or "").upper()


def is_valid_iban(iban: str) -> bool:
    """Format + ISO 7064 mod 97-10 checksum."""
    if not _IBAN_RE.match(iban):
        return False
    rearranged = iban[4:] + iban[:4]
    digits = "".join(str(int(c, 36)) for c in rearranged)
    return int(digits) % 97 == 1


def variable_symbol(invoice_code: str | None) -> str:
    """Digits of the invoice code, max 10 (the last ones); empty if none."""
    return re.sub(r"\D", "", invoice_code or "")[-_MAX_VS:]


def _escape(value: str) -> str:
    return value.replace("*", "%2A")


def _message(text: str | None) -> str:
    ascii_text = (
        unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    )
    return ascii_text.strip()[:_MAX_MESSAGE]


def build_spayd(
    *,
    iban: str,
    amount: Decimal | float,
    currency: str,
    invoice_code: str | None = None,
    message: str | None = None,
) -> str | None:
    """SPAYD string; None when the account has no IBAN or there is nothing to pay."""
    iban = normalize_iban(iban)
    if not iban:
        logger.warning("Payment QR skipped for %s: empty IBAN", invoice_code)
        return None
    if not is_valid_iban(iban):
        logger.warning(
            "Payment QR skipped for %s: invalid IBAN (ends ...%s)",
            invoice_code,
            iban[-4:],
        )
        return None
    value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value <= 0:
        logger.warning(
            "Payment QR skipped for %s: non-positive amount %s", invoice_code, value
        )
        return None
    parts = [
        "SPD*1.0",
        f"ACC:{iban}",
        f"AM:{value}",
        f"CC:{currency.upper()}",
    ]
    vs = variable_symbol(invoice_code)
    if vs:
        parts.append(f"X-VS:{vs}")
    msg = _message(message)
    if msg:
        parts.append(f"MSG:{_escape(msg)}")
    return "*".join(parts)


def to_png_data_uri(payload: str) -> str:
    """The payload as a QR code PNG data URI (renders everywhere, unlike SVG)."""
    buffer = io.BytesIO()
    segno.make(payload, error="m", micro=False).save(
        buffer, kind="png", scale=4, border=2
    )
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
