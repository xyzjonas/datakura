from datetime import timedelta

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.inbound_orders import routes as inbound_routes
from apps.warehouse.api.routes.outbound_orders import routes as outbound_routes
from apps.warehouse.core.services.invoices import invoice_service
from apps.warehouse.models.orders import Invoice, OutboundOrderState
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    OutboundOrderFactory,
)

PAYLOAD = {
    "issued_date": "2026-04-01",
    "due_date": "2026-04-15",
    "payment_method_name": "Bank transfer",
    "taxable_supply_date": "2026-04-01",
    "currency": "CZK",
}


def _month_prefix(kind: str) -> str:
    now = timezone.now()
    return f"{kind}{now.year}{now.month:02d}"


def _previous_month_prefix(kind: str) -> str:
    previous = timezone.now().replace(day=1) - timedelta(days=1)
    return f"{kind}{previous.year}{previous.month:02d}"


def _store_inbound(order, **extra) -> dict:
    response = TestClient(inbound_routes).post(
        f"/{order.code}/invoice", data={**PAYLOAD, **extra}
    )
    assert response.status_code == 200
    return response.json()["data"]["invoice"]


@pytest.fixture(autouse=True)
def self_customer(db):
    return CustomerFactory(is_self=True)


def test_inbound_invoice_gets_a_generated_fp_code() -> None:
    order = InboundOrderFactory.it(invoice=None)

    invoice = _store_inbound(order, external_code="SUP-INV-7")

    assert invoice["code"] == f"{_month_prefix('FP')}0001"
    assert invoice["external_code"] == "SUP-INV-7"


@pytest.mark.parametrize("supplied", ["HAND-TYPED", "", "SINV2026010001"])
def test_supplied_inbound_code_is_ignored(supplied) -> None:
    order = InboundOrderFactory.it(invoice=None)

    code = _store_inbound(order, code=supplied)["code"]

    assert code == f"{_month_prefix('FP')}0001"
    assert not Invoice.objects.filter(code=supplied).exists()


def test_resaving_an_inbound_invoice_keeps_its_code() -> None:
    order = InboundOrderFactory.it(invoice=None)
    first = _store_inbound(order)

    second = _store_inbound(order, code="OTHER", external_code="CHANGED")

    assert second["code"] == first["code"]
    assert second["external_code"] == "CHANGED"
    assert Invoice.objects.filter(code__startswith="FP").count() == 1


def test_inbound_legacy_invoice_keeps_its_manual_code() -> None:
    order = InboundOrderFactory.it(invoice=InvoiceFactory.it(code="LEGACY-1"))

    assert _store_inbound(order)["code"] == "LEGACY-1"


def test_inbound_sequence_increments_per_prefix() -> None:
    InvoiceFactory.it(code=f"{_month_prefix('FV')}0005")  # other prefix: not counted

    codes = [
        _store_inbound(InboundOrderFactory.it(invoice=None))["code"] for _ in range(2)
    ]

    assert codes == [f"{_month_prefix('FP')}0001", f"{_month_prefix('FP')}0002"]


def test_inbound_sequence_ignores_the_previous_month() -> None:
    old = InvoiceFactory.it(code=f"{_previous_month_prefix('FP')}0007")
    Invoice.objects.filter(pk=old.pk).update(
        created=timezone.now().replace(day=1) - timedelta(days=1)
    )

    code = _store_inbound(InboundOrderFactory.it(invoice=None))["code"]

    assert code == f"{_month_prefix('FP')}0001"


def test_inbound_code_skips_an_existing_collision() -> None:
    # created in another month, so the monthly count is 0 while 0001 is taken
    taken = InvoiceFactory.it(code=f"{_month_prefix('FP')}0001")
    Invoice.objects.filter(pk=taken.pk).update(
        created=timezone.now().replace(day=1) - timedelta(days=1)
    )

    code = _store_inbound(InboundOrderFactory.it(invoice=None))["code"]

    assert code == f"{_month_prefix('FP')}0002"


@pytest.mark.parametrize(("inbound", "kind"), [(False, "FV"), (True, "FP")])
def test_generate_next_invoice_code(inbound, kind) -> None:
    assert (
        invoice_service.generate_next_invoice_code(inbound=inbound)
        == f"{_month_prefix(kind)}0001"
    )


def test_outbound_manual_store_still_requires_a_code() -> None:
    order = OutboundOrderFactory.it(state=OutboundOrderState.SENT, invoice=None)
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )

    response = TestClient(outbound_routes).post(f"/{order.code}/invoice", data=PAYLOAD)

    assert response.status_code == 422
