"""Cost-sensitive field visibility: only admins may see purchase prices, margins and discounts.

Redaction happens on the rendered response (`RedactingRenderer`), so every endpoint -
including secondary ones (search, lists, nested items) - is covered without per-route logic.
Hidden keys are dropped from the payload; clients must treat them as optional.
"""

import json
import re
from typing import Any

from django.http import HttpRequest
from ninja.renderers import JSONRenderer

# keys that are cost data wherever they appear
COST_FIELDS = frozenset(
    {
        "avg_purchase_price",
        "margin_amount",
        "margin_percent",
        "discount_percent",
        "purchase_price",
        "purchase_price_changed",
        "no_discount",
        "dynamic_prices",
        "unit_price_at_receipt",
        "total_price_at_receipt",
        "price_at_shipment",
        "total_price_at_shipment",
    }
)
# a pricing details block (recognized by its cost key) also carries the discount reason/source
PRICING_DETAILS_MARKER = "avg_purchase_price"
PRICING_DETAILS_EXTRA = frozenset({"reason", "source"})
# inbound (received) orders: all their prices are purchase prices
INBOUND_ORDER_PATH = re.compile(r"^(/api/v1)?/orders/")
INBOUND_PRICE_FIELDS = frozenset({"unit_price", "total_price", "total_price_with_tax"})


def is_admin(user: Any) -> bool:
    return bool(
        getattr(user, "is_authenticated", False)
        and (getattr(user, "is_superuser", False) or getattr(user, "is_staff", False))
    )


def redact_prices(data: Any, *, inbound: bool = False) -> Any:
    """Return `data` (JSON-like) without cost fields."""
    if isinstance(data, list):
        return [redact_prices(v, inbound=inbound) for v in data]
    if not isinstance(data, dict):
        return data
    hidden = set(COST_FIELDS)
    if PRICING_DETAILS_MARKER in data:
        hidden |= PRICING_DETAILS_EXTRA
    if inbound:
        hidden |= INBOUND_PRICE_FIELDS
    return {
        k: redact_prices(v, inbound=inbound) for k, v in data.items() if k not in hidden
    }


class RedactingRenderer(JSONRenderer):
    def render(self, request: HttpRequest, data: Any, *, response_status: int) -> Any:
        user = getattr(request, "user", None)
        if not is_admin(user) and response_status < 400:
            # round-trip through the encoder so Decimal/date values become plain JSON types
            plain = json.loads(json.dumps(data, cls=self.encoder_class))
            data = redact_prices(
                plain, inbound=bool(INBOUND_ORDER_PATH.match(request.path))
            )
        return super().render(request, data, response_status=response_status)


def require_admin(user: Any) -> None:
    if not is_admin(user):
        from apps.warehouse.core.exceptions import ForbiddenException

        raise ForbiddenException("Admin role required.")


def keep_cost_fields(user: Any, body: Any, product_code: str | None = None) -> None:
    """Non-admins cannot see/edit purchase price and discount flag: keep the stored values.

    Mutates the product create/update payload (existing product -> stored values, new -> defaults).
    """
    if is_admin(user):
        return
    purchase_price: Any = 0
    no_discount = False
    if product_code is not None:
        from apps.warehouse.models.product import StockProduct

        stored = StockProduct.objects.get(code=product_code)
        purchase_price, no_discount = stored.purchase_price, stored.no_discount
    body.purchase_price = float(purchase_price)
    body.no_discount = no_discount
