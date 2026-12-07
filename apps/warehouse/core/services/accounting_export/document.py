"""Accounting-system neutral document model the exporters work with."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

DocumentKind = Literal["invoice", "credit_note"]


@dataclass(frozen=True)
class ExportParty:
    code: str
    name: str
    street: str = ""
    city: str = ""
    postal_code: str = ""
    state: str = ""
    identification: str = ""
    tax_identification: str = ""


@dataclass(frozen=True)
class ExportLine:
    """Taxable amount (net, signed) of one VAT rate booked to one analytical account."""

    vat_rate: Decimal
    analytical_account: str | None
    taxable_amount: Decimal
    name: str = ""


@dataclass
class ExportDocument:
    kind: DocumentKind
    # received from the supplier (inbound invoice / credit note received)
    incoming: bool
    code: str
    external_code: str | None
    issued_date: date | None
    taxable_supply_date: date | None
    due_date: date | None
    currency: str
    note: str | None
    description: str | None
    partner: ExportParty | None
    # code of the credited invoice (credit notes only)
    parent_code: str | None = None
    lines: list[ExportLine] = field(default_factory=list)


def group_lines(
    rows: Iterable[tuple[Decimal, str | None, Decimal]],
) -> list[ExportLine]:
    """Sum (vat_rate, analytical_account, taxable_amount) rows per rate and account."""
    sums: dict[tuple[Decimal, str | None], Decimal] = defaultdict(Decimal)
    for rate, account, amount in rows:
        sums[(rate.normalize(), (account or "").strip() or None)] += amount
    return [
        ExportLine(vat_rate=rate, analytical_account=account, taxable_amount=amount)
        for (rate, account), amount in sorted(
            sums.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")
        )
        if amount != 0
    ]
