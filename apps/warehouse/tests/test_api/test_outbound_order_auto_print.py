from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.printer import Printer, UserAppSettings
from apps.warehouse.models.warehouse import OutboundWarehouseOrder
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.printer import DocumentPrinterFactory
from apps.warehouse.tests.factories.product import StockProductFactory

PRINT = "apps.warehouse.core.services.printing.auto_print.printing_service.print_record"


@pytest.fixture
def client(user: User) -> Client:
    c = Client()
    c.force_login(user)
    return c


def _submitted_order():
    order = OutboundOrderFactory.it(state=OutboundOrderState.SUBMITTED)
    OutboundOrderItemFactory(order=order, stock_product=StockProductFactory(), amount=2)
    return order


def _transition(client: Client, order, action: str = "next"):
    return client.post(
        f"/api/v1/orders-outgoing/{order.code}/transition",
        data={"action": action},
        content_type="application/json",
    )


def _set_default_printer(user: User) -> None:
    printer: Printer = DocumentPrinterFactory()  # type: ignore[assignment]
    UserAppSettings.objects.create(user=user, default_document_printer=printer)


def test_confirm_prints_issue_note_once_after_commit(
    client, user, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)
    order = _submitted_order()

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            res = _transition(client, order)
        print_record.assert_not_called()  # nothing before the commit
        for callback in callbacks:
            callback()

    assert res.status_code == 200, res.content
    assert res.json()["data"]["print_warning"] is None
    warehouse_order = OutboundWarehouseOrder.objects.get(order=order)
    print_record.assert_called_once()
    args = print_record.call_args
    assert args.args[0] == user
    assert str(args.args[1]) == "issue_note"
    assert args.args[2] == warehouse_order.code
    assert args.kwargs["printer_code"] is not None


def test_confirm_without_default_printer_warns_and_still_transitions(
    client, django_capture_on_commit_callbacks
) -> None:
    order = _submitted_order()

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = _transition(client, order)

    assert res.status_code == 200, res.content
    data = res.json()["data"]
    assert data["print_warning"]
    assert data["warehouse_orders"]
    print_record.assert_not_called()
    order.refresh_from_db()
    assert order.state == OutboundOrderState.PICKING


def test_print_failure_does_not_break_confirmation(
    client, user, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)
    order = _submitted_order()

    with patch(PRINT, side_effect=RuntimeError("render boom")) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = _transition(client, order)

    assert res.status_code == 200, res.content
    print_record.assert_called_once()
    order.refresh_from_db()
    assert order.state == OutboundOrderState.PICKING


def test_order_without_physical_items_prints_nothing(
    client, user, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)
    order = OutboundOrderFactory.it(state=OutboundOrderState.SUBMITTED)
    OutboundOrderItemFactory(
        order=order, stock_product=StockProductFactory(type__non_physical=True)
    )

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = _transition(client, order)

    assert res.status_code == 200, res.content
    assert not OutboundWarehouseOrder.objects.filter(order=order).exists()
    print_record.assert_not_called()


@pytest.mark.parametrize(
    ("state", "action"),
    [
        (OutboundOrderState.PICKING, "next"),  # warehouse order already exists
        (OutboundOrderState.SUBMITTED, "cancel"),
    ],
)
def test_other_transitions_print_nothing(
    client, user, django_capture_on_commit_callbacks, state, action
) -> None:
    _set_default_printer(user)
    order = OutboundOrderFactory.it(state=state)

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = _transition(client, order, action)

    assert res.status_code == 200, res.content
    print_record.assert_not_called()


def test_repeated_confirmation_prints_only_once(
    client, user, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)
    order = _submitted_order()

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            assert _transition(client, order).status_code == 200
        with django_capture_on_commit_callbacks(execute=True):
            _transition(client, order)  # PICKING -> SENT, no new výdejka

    print_record.assert_called_once()
