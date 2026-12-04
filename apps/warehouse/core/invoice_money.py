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


class _CreditNoteRow(Protocol):
    amount: Any
    unit_price: Any
    tax_rate: Any


class _HasItems(Protocol):
    @property
    def items(self) -> Any: ...


def credit_note_total(note: _HasItems) -> Decimal:
    """Sum of the rows, each rounded to the cent first."""
    rows: Iterable[_CreditNoteRow] = note.items.all()
    return sum((row_total(r.amount, r.unit_price) for r in rows), Decimal("0.00"))


def credit_note_total_with_tax(note: _HasItems) -> Decimal:
    """Czech rule, same as on the printed document: VAT is applied to the net sum of
    the rows of each rate (not row by row)."""
    net_by_rate: dict[Decimal, Decimal] = {}
    rows: Iterable[_CreditNoteRow] = note.items.all()
    for r in rows:
        rate = Decimal(r.tax_rate)
        net_by_rate[rate] = net_by_rate.get(rate, Decimal("0")) + row_total(
            r.amount, r.unit_price
        )
    return sum(
        (to_cents(net * (1 + rate / 100)) for rate, net in net_by_rate.items()),
        Decimal("0.00"),
    )
