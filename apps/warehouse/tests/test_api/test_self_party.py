"""Our firm (the self customer) is always the supplier of sales orders/offers and the
customer of purchase orders - filled in on create, backpopulated by migration 0112."""

import importlib

import pytest
from django.apps import apps
from ninja.testing import TestClient

from apps.warehouse.api.routes.inbound_orders import routes as inbound_routes
from apps.warehouse.api.routes.outbound_calculations import routes as calc_routes
from apps.warehouse.api.routes.outbound_orders import routes as outbound_routes
from apps.warehouse.models.customer import GHOST_CUSTOMER_CODE, Customer
from apps.warehouse.models.orders import (
    InboundOrder,
    OutboundCalculation,
    OutboundOrder,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    OutboundCalculationFactory,
    OutboundOrderFactory,
)

migration = importlib.import_module("apps.warehouse.migrations.0116_orders_self_party")


def _create_outbound(client: TestClient, customer: Customer) -> OutboundOrder:
    res = client.post(
        "",
        json={
            "currency": "CZK",
            "customer_code": customer.code,
            "customer_name": customer.name,
        },
    )
    assert res.status_code == 200
    return OutboundOrder.objects.get(code=res.json()["data"]["code"])


def _create_calculation(client: TestClient, customer: Customer) -> OutboundCalculation:
    res = client.post(
        "",
        json={
            "currency": "CZK",
            "customer_code": customer.code,
            "customer_name": customer.name,
        },
    )
    assert res.status_code == 200
    return OutboundCalculation.objects.get(code=res.json()["data"]["code"])


def _create_inbound(client: TestClient, supplier: Customer) -> InboundOrder:
    res = client.post(
        "",
        json={
            "currency": "CZK",
            "supplier_code": supplier.code,
            "supplier_name": supplier.name,
        },
    )
    assert res.status_code == 200
    return InboundOrder.objects.get(code=res.json()["data"]["code"])


def test_outbound_order_supplier_is_self(db) -> None:
    own = CustomerFactory.it(is_self=True)
    order = _create_outbound(TestClient(outbound_routes), CustomerFactory.it())
    assert order.supplier_id == own.id


def test_calculation_supplier_is_self(db) -> None:
    own = CustomerFactory.it(is_self=True)
    calculation = _create_calculation(TestClient(calc_routes), CustomerFactory.it())
    assert calculation.supplier_id == own.id


def test_inbound_order_customer_is_self(db) -> None:
    own = CustomerFactory.it(is_self=True)
    supplier = CustomerFactory.it()
    order = _create_inbound(TestClient(inbound_routes), supplier)
    assert order.customer_id == own.id
    assert order.supplier_id == supplier.id


def test_factory_built_orders_default_to_self_supplier(db) -> None:
    own = CustomerFactory.it(is_self=True)
    calculation = OutboundCalculationFactory.it(customer=CustomerFactory.it())
    assert calculation.supplier_id == own.id
    assert OutboundOrderFactory.it().supplier_id == own.id


@pytest.mark.parametrize("deleted", [False, True])
def test_falls_back_to_ghost_without_active_self_customer(db, deleted: bool) -> None:
    if deleted:
        CustomerFactory.it(is_self=True, is_deleted=True)
    order = _create_outbound(TestClient(outbound_routes), CustomerFactory.it())
    assert order.supplier.code == GHOST_CUSTOMER_CODE
    inbound = _create_inbound(TestClient(inbound_routes), CustomerFactory.it())
    assert inbound.customer.code == GHOST_CUSTOMER_CODE


def test_backfill_replaces_ghost_party_only(db) -> None:
    ghost = Customer.objects.get(pk=Customer.get_ghost_customer())
    other = CustomerFactory.it()
    outbound_ghost = OutboundOrderFactory.it(supplier=ghost)
    outbound_other = OutboundOrderFactory.it(supplier=other)
    calculation = OutboundCalculationFactory.it(supplier=ghost)
    inbound = InboundOrderFactory.it(customer=ghost)
    own = CustomerFactory.it(is_self=True)

    migration.backfill_self_party(apps, None)

    for obj in (outbound_ghost, calculation, inbound):
        obj.refresh_from_db()
    outbound_other.refresh_from_db()
    assert outbound_ghost.supplier_id == own.id
    assert calculation.supplier_id == own.id
    assert inbound.customer_id == own.id
    assert outbound_other.supplier_id == other.id


def test_backfill_without_self_customer_is_noop(db) -> None:
    ghost_id = Customer.get_ghost_customer()
    order = OutboundOrderFactory.it(supplier_id=ghost_id)

    migration.backfill_self_party(apps, None)

    order.refresh_from_db()
    assert order.supplier_id == ghost_id
