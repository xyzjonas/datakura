from decimal import ROUND_HALF_UP, Decimal
from typing import Any

AMOUNT_STEP = Decimal("0.0001")


def quantize_amount(value: Any) -> Decimal:
    """Round half up to the 4 decimal places of the model amount fields.

    Floats go through their shortest repr, so float noise (0.1400000000000007) is dropped.
    """
    return Decimal(str(value)).quantize(AMOUNT_STEP, rounding=ROUND_HALF_UP)
