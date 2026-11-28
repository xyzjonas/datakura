"""
Invoice arithmetic. Everything on an invoice is exact to the cent: each row is rounded
to 2 decimal places and the invoice total is the plain sum of those rounded rows - the
total is never rounded or derived from anything else, so it cannot drift from the rows.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

CENT = Decimal("0.01")
AMOUNT_STEP = Decimal("0.0001")


class _PricedRow(Protocol):
    total_price: Any
    is_returned: bool


def to_cents(value: Any) -> Decimal:
    """Round half up to 2 decimal places (floats go through their shortest repr)."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def to_amount(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(AMOUNT_STEP, rounding=ROUND_HALF_UP)


def row_total(amount: Decimal, unit_price: Decimal) -> Decimal:
    return to_cents(amount * unit_price)


def signed_total(total_price: Any, is_returned: bool) -> Decimal:
    """Returned goods are subtracted from the invoice."""
    total = to_cents(total_price)
    return -total if is_returned else total


def invoice_total(rows: Iterable[_PricedRow]) -> Decimal:
    return sum(
        (signed_total(row.total_price, row.is_returned) for row in rows),
        Decimal("0.00"),
    )
