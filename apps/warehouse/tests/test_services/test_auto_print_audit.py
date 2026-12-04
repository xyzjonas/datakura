"""Prints of výdejka / příjemka land on the warehouse order trail (also failed auto-prints)"""

from unittest.mock import patch

import pytest

from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.printing.auto_print import auto_print_service
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.printer import UserAppSettings
from apps.warehouse.tests.factories.printer import DocumentPrinterFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseOrderOutFactory,
)

RAW_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"
RENDER = (
    "apps.warehouse.core.services.document_templates."
    "document_template_service.render_record_pdf"
)
PRINT = "apps.warehouse.core.services.printing.auto_print.printing_service.print_record"

TARGETS = [
    pytest.param(DocumentTarget.ISSUE_NOTE, WarehouseOrderOutFactory, id="vydejka"),
    pytest.param(
        DocumentTarget.GOODS_RECEIPT, InboundWarehouseOrderFactory, id="prijemka"
    ),
]


def trail(record) -> list[AuditLog]:
    return list(AuditLog.objects.for_object(record).order_by("pk"))


@pytest.fixture
def printer(db, user):
    printer = DocumentPrinterFactory(ip="10.0.0.1")
    UserAppSettings.objects.create(user=user, default_document_printer=printer)
    return printer


@pytest.mark.parametrize(("target", "factory"), TARGETS)
def test_manual_print_reaches_order_trail(target, factory, user, printer):
    order = factory()
    with patch(RENDER, return_value=b"%PDF"), patch(RAW_SEND):
        printing_service.print_record(user, target, order.code, run_async=False)

    (entry,) = trail(order)
    assert entry.user == user
    assert entry.changes["document"] == order.code
    assert entry.changes["printer"] == printer.code
    assert entry.action == AuditAction.OTHER
    assert "odeslán" in (entry.reason or "")


@pytest.mark.parametrize(("target", "factory"), TARGETS)
def test_manual_print_failure_reaches_order_trail(target, factory, user, printer):
    order = factory()
    with (
        patch(RENDER, return_value=b"%PDF"),
        patch(RAW_SEND, side_effect=ConnectionError("down")),
    ):
        with pytest.raises(Exception):
            printing_service.print_record(user, target, order.code, run_async=False)

    (entry,) = trail(order)
    assert entry.action == AuditAction.ERROR
    assert "selhal" in (entry.reason or "")


@pytest.mark.parametrize(("target", "factory"), TARGETS)
def test_auto_print_without_user_is_audited(target, factory, db):
    order = factory()
    warning = auto_print_service._print_on_commit(
        target, "Doklad", order.code, RequestContext(user_id=None)
    )

    assert warning
    (entry,) = trail(order)
    assert entry.action == AuditAction.ERROR
    assert "neznámý uživatel" in (entry.reason or "")
    assert entry.user is None


@pytest.mark.parametrize(("target", "factory"), TARGETS)
def test_auto_print_without_default_printer_is_audited(target, factory, user):
    order = factory()
    warning = auto_print_service._print_on_commit(
        target, "Doklad", order.code, RequestContext(user_id=user.pk)
    )

    assert warning
    (entry,) = trail(order)
    assert entry.user == user
    assert entry.action == AuditAction.ERROR
    assert "default" in entry.changes["error"]
    assert "nespustil" in (entry.reason or "")


@pytest.mark.parametrize(("target", "factory"), TARGETS)
def test_auto_print_exception_is_audited(target, factory, user, printer):
    order = factory()
    with patch(PRINT, side_effect=RuntimeError("render boom")):
        auto_print_service._print(user, target, "Doklad", order.code, printer.code)

    (entry,) = trail(order)
    assert entry.action == AuditAction.ERROR
    assert "render boom" in entry.changes["error"]


def test_auto_print_failure_for_unknown_order_does_not_crash(user, db):
    warning = auto_print_service._print_on_commit(
        DocumentTarget.ISSUE_NOTE, "Doklad", "NOPE", RequestContext(user_id=user.pk)
    )
    assert warning
    assert AuditLog.objects.count() == 0
