from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.core.services.field_visibility import is_admin, redact_prices
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InboundOrderItemFactory,
)
from apps.warehouse.tests.factories.product import (
    PriceGroupFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.models.product import StockProduct


def _user(kind: str):
    if kind == "superuser":
        return UserFactory(is_superuser=True, is_staff=True)
    if kind == "staff":
        return UserFactory(is_staff=True)
    user: Any = UserFactory()
    if kind == "group":
        user.groups.add(Group.objects.create(name="warehouse"))
    return user


ADMINS = ["superuser", "staff"]
NON_ADMINS = ["group", "nogroup"]


@pytest.mark.parametrize(
    "kind, expected",
    [("superuser", True), ("staff", True), ("group", False), ("nogroup", False)],
)
def test_is_admin(db, kind, expected) -> None:
    assert is_admin(_user(kind)) is expected


def test_is_admin_anonymous() -> None:
    assert is_admin(AnonymousUser()) is False
    assert is_admin(None) is False


def test_redact_prices_nested_and_untouched() -> None:
    data = {
        "data": [
            {
                "unit_price": 5,
                "pricing_details": {
                    "avg_purchase_price": 1,
                    "margin_amount": 2,
                    "margin_percent": 3,
                    "discount_percent": 4,
                    "reason": "x",
                    "source": "y",
                    "selected_unit_price": 9,
                },
                "product": {"purchase_price": 1, "no_discount": True, "base_price": 7},
                "reason": None,
            }
        ],
        "total": None,
    }
    assert redact_prices(data) == {
        "data": [
            {
                "unit_price": 5,
                "pricing_details": {"selected_unit_price": 9},
                "product": {"base_price": 7},
                "reason": None,
            }
        ],
        "total": None,
    }


def test_redact_prices_inbound_hides_all_prices() -> None:
    data = {"items": [{"unit_price": 1, "total_price": 2, "amount": 3}]}
    assert redact_prices(data, inbound=True) == {"items": [{"amount": 3}]}


@pytest.mark.parametrize("kind", ADMINS + NON_ADMINS)
def test_product_detail_cost_fields(db, kind) -> None:
    product = StockProductFactory.it(purchase_price=Decimal("12.5"))
    res = TestClient(api).get(f"/products/{product.code}", user=_user(kind))
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["base_price"] is not None
    for key in ("purchase_price", "purchase_price_changed", "no_discount"):
        assert (key in data) is (kind in ADMINS)


@pytest.mark.parametrize("kind", ADMINS + NON_ADMINS)
def test_inbound_order_prices(db, kind) -> None:
    order = InboundOrderFactory.it()
    InboundOrderItemFactory(order=order)
    res = TestClient(api).get(f"/orders/{order.code}", user=_user(kind))
    assert res.status_code == 200
    text = res.content.decode()
    assert ('"purchase_price"' in text) is (kind in ADMINS)
    assert ('"total_price"' in text) is (kind in ADMINS)
    assert ('"unit_price"' in text) is (kind in ADMINS)


@pytest.mark.parametrize("kind", ADMINS + NON_ADMINS)
def test_discount_groups_admin_only(db, kind) -> None:
    PriceGroupFactory()
    client = TestClient(api)
    res = client.get("/products/pricing/discount-groups", user=_user(kind))
    assert res.status_code == (200 if kind in ADMINS else 403)


@pytest.mark.parametrize("kind", NON_ADMINS)
def test_non_admin_cannot_write_discount_groups(db, kind) -> None:
    client = TestClient(api)
    user = _user(kind)
    body = {"name": "n", "discount_percent": 5, "is_active": True}
    assert (
        client.post(
            "/products/pricing/discount-groups/G1", json=body, user=user
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/products/pricing/discount-groups/G1", json=body, user=user
        ).status_code
        == 403
    )
    assert (
        client.delete("/products/pricing/discount-groups/G1", user=user).status_code
        == 403
    )


def _product_payload(product: StockProduct, **extra) -> dict:
    return {
        "name": product.name,
        "code": product.code,
        "type": product.type.name,
        "unit": "ks",
        "base_price": 99,
        **extra,
    }


def test_non_admin_update_keeps_purchase_price(db) -> None:
    product = StockProductFactory.it(purchase_price=Decimal("12.5"), no_discount=True)
    res = TestClient(api).put(
        f"/products/{product.code}",
        json=_product_payload(product, purchase_price=0, no_discount=False),
        user=_user("group"),
    )
    assert res.status_code == 200, res.content
    product.refresh_from_db()
    assert product.base_price == 99
    assert product.purchase_price == Decimal("12.5")
    assert product.no_discount is True


def test_admin_update_sets_purchase_price(db) -> None:
    product = StockProductFactory.it(purchase_price=Decimal("12.5"))
    res = TestClient(api).put(
        f"/products/{product.code}",
        json=_product_payload(product, purchase_price=30),
        user=_user("staff"),
    )
    assert res.status_code == 200, res.content
    product.refresh_from_db()
    assert product.purchase_price == 30
