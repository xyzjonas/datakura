"""Auto-print of a freshly created příjemka (OV / manufacturing / customer return)."""

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.warehouse_order_factory import (
    WarehouseOrderKind,
    create_warehouse_order,
)
from apps.warehouse.models.manufacturing import ManufacturingOrderState
from apps.warehouse.models.orders import OutboundOrderState
from apps.warehouse.models.printer import Printer, UserAppSettings
from apps.warehouse.models.warehouse import InboundWarehouseOrder
from apps.warehouse.tests.factories.manufacturing import (
    ManufacturingOrderFactory,
    ManufacturingOrderItemFactory,
)
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InboundOrderItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.printer import DocumentPrinterFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.settings import GlobalSettingsFactory

PRINT = "apps.warehouse.core.services.printing.auto_print.printing_service.print_record"


@pytest.fixture
def client(user: User) -> Client:
    c = Client()
    c.force_login(user)
    return c


def _set_default_printer(user: User) -> None:
    printer: Printer = DocumentPrinterFactory()  # type: ignore[assignment]
    UserAppSettings.objects.create(user=user, default_document_printer=printer)


def _create_ov(client: Client, body: dict):
    order = InboundOrderFactory.it()
    InboundOrderItemFactory(order=order, stock_product=StockProductFactory())
    return client.post(
        "/api/v1/warehouse/orders-incoming",
        data={"purchase_order_code": order.code, **body},
        content_type="application/json",
    )


def _create_mfg(client: Client, body: dict):
    order = ManufacturingOrderFactory.it(state=ManufacturingOrderState.CONFIRMED)
    ManufacturingOrderItemFactory(order=order)
    return client.post(
        f"/api/v1/manufacturing-orders/{order.code}/transition",
        data={"action": "next", **body},
        content_type="application/json",
    )


def _create_return(client: Client, body: dict, amount: float = 1):
    order = OutboundOrderFactory.it(state=OutboundOrderState.SENT)
    OutboundOrderItemFactory.it(
        order=order, amount=Decimal("2"), unit_price=Decimal("10"), total_price=20
    )
    return client.post(
        f"/api/v1/orders-outgoing/{order.code}/returns",
        data={"items": [{"item_index": 0, "amount": amount}], **body},
        content_type="application/json",
    )


FLOWS = [_create_ov, _create_mfg, _create_return]
FLOW_IDS = ["purchase-order", "manufacturing", "customer-return"]


def _warning(res) -> str | None:
    return res.json()["data"]["print_warning"]


@pytest.mark.parametrize("flow", FLOWS, ids=FLOW_IDS)
@pytest.mark.parametrize(
    ("setting", "override", "prints"),
    [
        (False, None, False),
        (False, True, True),
        (False, False, False),
        (True, None, True),
        (True, True, True),
        (True, False, False),
    ],
)
def test_receipt_printed_once_after_commit_when_enabled(
    client, user, django_capture_on_commit_callbacks, flow, setting, override, prints
) -> None:
    _set_default_printer(user)
    GlobalSettingsFactory(auto_print_goods_receipt=setting)
    body = {} if override is None else {"print": override}

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            res = flow(client, body)
        print_record.assert_not_called()  # nothing before the commit
        for callback in callbacks:
            callback()

    assert res.status_code == 200, res.content
    assert _warning(res) is None
    if not prints:
        print_record.assert_not_called()
        return
    receipt = InboundWarehouseOrder.objects.get()
    print_record.assert_called_once()
    args = print_record.call_args
    assert args.args[0] == user
    assert str(args.args[1]) == "goods_receipt"
    assert args.args[2] == receipt.code
    assert args.kwargs["printer_code"] is not None


@pytest.mark.parametrize("flow", FLOWS, ids=FLOW_IDS)
def test_without_default_printer_warns_and_still_creates_receipt(
    client, django_capture_on_commit_callbacks, flow
) -> None:
    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = flow(client, {"print": True})

    assert res.status_code == 200, res.content
    assert _warning(res)
    assert InboundWarehouseOrder.objects.count() == 1
    print_record.assert_not_called()


@pytest.mark.parametrize("flow", FLOWS, ids=FLOW_IDS)
def test_print_failure_does_not_break_creation(
    client, user, django_capture_on_commit_callbacks, flow
) -> None:
    _set_default_printer(user)

    with patch(PRINT, side_effect=RuntimeError("render boom")) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = flow(client, {"print": True})

    assert res.status_code == 200, res.content
    print_record.assert_called_once()
    assert InboundWarehouseOrder.objects.count() == 1


def test_rolled_back_creation_prints_nothing(
    client, user, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)

    with patch(PRINT) as print_record:
        with patch(
            "apps.warehouse.core.services.order_returns.audit_service.add_entry",
            side_effect=RuntimeError("boom"),
        ):
            client.raise_request_exception = False
            with django_capture_on_commit_callbacks(execute=True):
                res = _create_return(client, {"print": True})

    assert res.status_code >= 400
    assert not InboundWarehouseOrder.objects.exists()
    print_record.assert_not_called()


def test_invalid_return_prints_nothing(
    client, user, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            res = _create_return(client, {"print": True}, amount=5)  # only 2 sold

    assert res.status_code == 400
    print_record.assert_not_called()


def test_child_receipt_is_not_printed(
    user, context: RequestContext, django_capture_on_commit_callbacks
) -> None:
    _set_default_printer(user)
    GlobalSettingsFactory(auto_print_goods_receipt=True)
    parent = create_warehouse_order(
        WarehouseOrderKind.INBOUND, context, purchase_order=InboundOrderFactory.it()
    )

    with patch(PRINT) as print_record:
        with django_capture_on_commit_callbacks(execute=True):
            create_warehouse_order(
                WarehouseOrderKind.CHILD_INBOUND, context, primary_order=parent
            )

    print_record.assert_not_called()
