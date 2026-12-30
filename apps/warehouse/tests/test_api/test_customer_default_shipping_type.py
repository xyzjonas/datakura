from typing import cast

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.customer import routes
from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.shipping import (
    UNKNOWN_SHIPPING_TYPE_ID,
    OutboundOrderShipping,
)
from apps.warehouse.tests.factories.customer import (
    CustomerFactoryMinimal,
    CustomerFactoryWithContacts,
    CustomerGroupFactory,
)
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    ShippingTypeFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def _payload(customer: Customer, **extra) -> dict:
    return {
        "code": customer.code,
        "name": customer.name,
        "customer_type": customer.customer_type,
        "price_type": customer.price_type,
        "customer_group_code": customer.customer_group.code,  # type: ignore[union-attr]
        **extra,
    }


def _shipping_type_id(order) -> int | None:
    return OutboundOrderShipping.objects.get(order=order).shipping_type_id


def test_create_customer_with_default_shipping_type(db, client) -> None:
    group = CustomerGroupFactory()
    shipping_type = ShippingTypeFactory.it(name="PPL")

    res = client.post(
        "/",
        json={
            "code": "SHIP001",
            "name": "Ship Inc.",
            "customer_type": "FIRMY",
            "price_type": "FIRMA",
            "customer_group_code": group.code,
            "default_shipping_type_id": shipping_type.pk,
        },
    )

    assert res.status_code == 200
    assert res.json()["data"]["default_shipping_type"]["id"] == shipping_type.pk
    assert Customer.objects.get(code="SHIP001").default_shipping_type == shipping_type


def test_update_sets_and_clears_default_shipping_type(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())
    shipping_type = ShippingTypeFactory.it(name="DPD")

    res = client.put(
        f"/{customer.code}",
        json=_payload(customer, default_shipping_type_id=shipping_type.pk),
    )
    assert res.status_code == 200
    assert res.json()["data"]["default_shipping_type"]["name"] == "DPD"

    # reading exposes it too
    res = client.get(f"/{customer.code}")
    assert res.json()["data"]["default_shipping_type"]["id"] == shipping_type.pk

    res = client.put(
        f"/{customer.code}", json=_payload(customer, default_shipping_type_id=None)
    )
    assert res.status_code == 200
    assert res.json()["data"]["default_shipping_type"] is None
    customer.refresh_from_db()
    assert customer.default_shipping_type is None


@pytest.mark.parametrize("bad_id", [987654, UNKNOWN_SHIPPING_TYPE_ID])
def test_update_rejects_missing_or_unknown_shipping_type(db, client, bad_id) -> None:
    from apps.warehouse.models.shipping import ShippingType

    ShippingType.get_unknown()  # make sure the sentinel row exists
    customer = cast(Customer, CustomerFactoryWithContacts())

    with pytest.raises(WarehouseItemBadRequestError):
        client.put(
            f"/{customer.code}",
            json=_payload(customer, default_shipping_type_id=bad_id),
        )

    customer.refresh_from_db()
    assert customer.default_shipping_type is None


def test_new_order_gets_customer_default_shipping_type(db) -> None:
    shipping_type = ShippingTypeFactory.it(name="Kurýr")
    customer = CustomerFactoryMinimal.it(default_shipping_type=shipping_type)

    order = OutboundOrderFactory.it(customer=customer)

    assert _shipping_type_id(order) == shipping_type.pk


def test_new_order_without_default_stays_unknown(db) -> None:
    customer = CustomerFactoryMinimal.it()

    order = OutboundOrderFactory.it(customer=customer)

    assert _shipping_type_id(order) == UNKNOWN_SHIPPING_TYPE_ID


def test_changing_default_does_not_touch_existing_orders(db) -> None:
    old_type = ShippingTypeFactory.it(name="Old")
    new_type = ShippingTypeFactory.it(name="New")
    customer = CustomerFactoryMinimal.it(default_shipping_type=old_type)
    existing = OutboundOrderFactory.it(customer=customer)

    customer.default_shipping_type = new_type
    customer.save()
    fresh = OutboundOrderFactory.it(customer=customer)

    assert _shipping_type_id(existing) == old_type.pk
    assert _shipping_type_id(fresh) == new_type.pk


def test_deleting_shipping_type_clears_customer_default(db) -> None:
    shipping_type = ShippingTypeFactory.it(name="Gone")
    customer = CustomerFactoryMinimal.it(default_shipping_type=shipping_type)

    shipping_type.delete()

    customer.refresh_from_db()
    assert customer.default_shipping_type is None
