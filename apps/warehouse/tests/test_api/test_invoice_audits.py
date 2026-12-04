from datetime import timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.inbound_orders import routes as inbound_routes
from apps.warehouse.api.routes.invoices import routes
from apps.warehouse.api.routes.outbound_orders import routes as outbound_routes
from apps.warehouse.core.exceptions import NotFoundException
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.orders import Invoice, OutboundOrderState
from apps.warehouse.models.warehouse import OutboundWarehouseOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory


def _logs(invoice: Invoice):
    return AuditLog.objects.for_object(invoice).order_by("created", "pk")  # type: ignore


def _completed_order(**kwargs):
    order = OutboundOrderFactory.it(
        currency="CZK", invoice=None, state=OutboundOrderState.SUBMITTED, **kwargs
    )
    WarehouseOrderOutFactory.it(
        order=order, state=OutboundWarehouseOrderState.COMPLETED
    )
    OutboundOrderItemFactory(order=order, amount=1, unit_price=10, total_price=10)
    return order


def test_creating_an_invoice_is_logged_on_the_invoice(db) -> None:
    CustomerFactory(is_self=True)
    order = _completed_order()

    response = TestClient(routes).post(
        "/outbound",
        json={
            "order_codes": [order.code],
            "issued_date": "2026-04-01",
            "payment_method_name": "Bank transfer",
            "taxable_supply_date": "2026-04-01",
        },
    )

    invoice = Invoice.objects.get(code=response.json()["data"]["code"])
    assert [log.action for log in _logs(invoice)] == [AuditAction.CREATE]


def _store_outbound(order, code="STORED-1", **extra):
    return TestClient(outbound_routes).post(
        f"/{order.code}/invoice",
        data={"customer_code": order.customer.code, "code": code, **extra},
    )


def test_storing_an_invoice_for_an_order_logs_create_then_only_real_changes(db) -> None:
    order = _completed_order()

    assert _store_outbound(order, note="first").status_code == 200
    invoice = Invoice.objects.get(code="STORED-1")
    assert [log.action for log in _logs(invoice)] == [AuditAction.CREATE]

    # same data again: nothing to log
    _store_outbound(order, note="first")
    assert _logs(invoice).count() == 1

    _store_outbound(order, note="second", external_code="EXT-9")
    update = _logs(invoice).last()
    assert update is not None
    assert update.action == AuditAction.UPDATE
    assert update.changes == {
        "note": {"old": "first", "new": "second"},
        "external_code": {"old": None, "new": "EXT-9"},
    }


def test_storing_an_invoice_for_an_inbound_order_is_logged(db) -> None:
    CustomerFactory(is_self=True)
    order = InboundOrderFactory.it(invoice=None)
    data = {
        "code": "IN-1",
        "issued_date": "2026-04-01",
        "due_date": "2026-04-15",
        "payment_method_name": "Bank transfer",
        "taxable_supply_date": "2026-04-01",
        "currency": "CZK",
    }

    TestClient(inbound_routes).post(f"/{order.code}/invoice", data=data)
    TestClient(inbound_routes).post(
        f"/{order.code}/invoice", data={**data, "due_date": "2026-05-01"}
    )

    invoice = Invoice.objects.get(code="IN-1")
    logs = list(_logs(invoice))
    assert [log.action for log in logs] == [AuditAction.CREATE, AuditAction.UPDATE]
    assert logs[1].changes == {"due_date": {"old": "2026-04-15", "new": "2026-05-01"}}


def test_audits_endpoint_returns_error_entries_as_error_action(db) -> None:
    from apps.warehouse.core.services.audit import audit_service

    invoice = InvoiceFactory.it()
    audit_service.add_entry(invoice, action=AuditAction.ERROR, reason="Tisk selhal")

    response = TestClient(routes).get(f"/{invoice.code}/audits")

    assert response.status_code == 200
    (entry,) = response.json()["data"]
    assert entry["action"] == "error"
    assert entry["reason"] == "Tisk selhal"


def test_audits_endpoint_returns_the_history_newest_first(db) -> None:
    invoice = InvoiceFactory.it()
    older = AuditLog.objects.create(
        action=AuditAction.CREATE,
        content_type=ContentType.objects.get_for_model(Invoice),
        object_id=invoice.pk,
        object_repr=invoice.code,
        reason="Faktura byla vytvořena",
    )
    AuditLog.objects.filter(pk=older.pk).update(
        created=timezone.now() - timedelta(minutes=5)
    )
    from apps.warehouse.core.services.audit import audit_service

    audit_service.add_entry(invoice, action=AuditAction.UPDATE, reason="x")

    response = TestClient(routes).get(f"/{invoice.code}/audits")

    assert response.status_code == 200
    assert [e["action"] for e in response.json()["data"]] == [
        AuditAction.UPDATE,
        AuditAction.CREATE,
    ]


def test_audits_of_unknown_invoice_is_not_found(db) -> None:
    with pytest.raises(NotFoundException):
        TestClient(routes).get("/NOPE/audits")


def test_backfill_adds_missing_creation_entries_only(db) -> None:
    migration = import_module(
        "apps.warehouse.migrations.0115_backfill_invoice_audit_logs"
    )
    from apps.warehouse.core.services.audit import audit_service

    bare = InvoiceFactory.it()
    only_update = InvoiceFactory.it()
    audit_service.add_entry(only_update, action=AuditAction.UPDATE, reason="x")
    complete = InvoiceFactory.it()
    audit_service.add_entry(complete, action=AuditAction.CREATE, reason="x")

    migration.backfill_invoice_audit_logs(apps, None)
    migration.backfill_invoice_audit_logs(apps, None)  # idempotent

    assert [log.action for log in _logs(bare)] == [AuditAction.CREATE]
    assert _logs(bare).first().created == bare.created  # type: ignore
    assert sorted(log.action for log in _logs(only_update)) == [
        AuditAction.CREATE,
        AuditAction.UPDATE,
    ]
    assert _logs(complete).count() == 1
