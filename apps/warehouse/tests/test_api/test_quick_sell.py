"""Quick sell (rychlý prodej): atomic create, availability guard, add-and-pick, close"""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.orders import OutboundOrder, OutboundOrderState
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderState,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    WarehouseItem,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    OutboundOrderFactory,
    ShippingTypeFactory,
)
from apps.warehouse.tests.factories.settings import EmailAccountFactory
from apps.warehouse.tests.factories.packaging import BatchFactory
from apps.warehouse.tests.factories.product import (
    ProductTypeFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)

BASE = "/api/v1"


class Api:
    def __init__(self, user: User) -> None:
        self._client = Client()
        self._client.force_login(user)

    def get(self, path: str):
        return self._client.get(f"{BASE}{path}")

    def post(self, path: str, json: dict | None = None):
        return self._client.post(
            f"{BASE}{path}", data=json or {}, content_type="application/json"
        )


@pytest.fixture
def client(user) -> Api:
    return Api(user)


@pytest.fixture
def product(db):
    return StockProductFactory()


@pytest.fixture
def inbound(db):
    return InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.PENDING)


def stock(product, inbound, amount, **kwargs) -> WarehouseItem:
    return WarehouseItemFactory.it(
        stock_product=product,
        order_in=inbound,
        amount=amount,
        location=WarehouseLocationFactory(is_putaway=False),
        **kwargs,
    )


def start_quick(client) -> tuple[str, str]:
    customer = CustomerFactory()
    response = client.post("/orders-outgoing/quick", {"customer_code": customer.code})
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    return data["order_code"], data["warehouse_order_code"]


def add_item(client, order_code, product, amount):
    return client.post(
        f"/orders-outgoing/{order_code}/items",
        {
            "product_code": product.code,
            "product_name": product.name,
            "amount": amount,
            "total_price": 10,
        },
    )


# --- create ---------------------------------------------------------------


def test_create_quick_order_is_atomic_confirmed_and_has_empty_v(client) -> None:
    order_code, v_code = start_quick(client)

    order = OutboundOrder.objects.get(code=order_code)
    v = OutboundWarehouseOrder.objects.get(code=v_code)
    assert order.is_quick
    assert order.state == OutboundOrderState.PICKING
    assert v.order == order
    assert v.state == OutboundWarehouseOrderState.PENDING
    assert v.order_items.count() == 0
    assert v.is_quick


@pytest.mark.parametrize(
    "now_utc, local_day",
    [
        (datetime(2026, 3, 7, 12, 0, tzinfo=dt_timezone.utc), (2026, 3, 7)),
        # 23:30 UTC is already the next day in Prague (CET, UTC+1)
        (datetime(2026, 3, 7, 23, 30, tzinfo=dt_timezone.utc), (2026, 3, 8)),
        # 22:30 UTC is the next day in Prague during CEST (UTC+2)
        (datetime(2026, 7, 7, 22, 30, tzinfo=dt_timezone.utc), (2026, 7, 8)),
        (datetime(2026, 7, 7, 21, 30, tzinfo=dt_timezone.utc), (2026, 7, 7)),
    ],
)
def test_create_quick_order_prefills_delivery_date_with_local_today(
    client, now_utc, local_day
) -> None:
    with mock.patch("django.utils.timezone.now", return_value=now_utc):
        order_code, _ = start_quick(client)

    date = OutboundOrder.objects.get(code=order_code).requested_delivery_date
    assert date is not None
    with timezone.override("Europe/Prague"):
        assert timezone.localtime(date).date() == datetime(*local_day).date()


def test_regular_order_keeps_delivery_date_empty(client) -> None:
    customer = CustomerFactory()
    response = client.post(
        "/orders-outgoing",
        {"customer_code": customer.code, "customer_name": customer.name},
    )

    assert response.status_code == 200, response.content
    code = response.json()["data"]["code"]
    assert OutboundOrder.objects.get(code=code).requested_delivery_date is None


def test_quick_flag_exposed_in_schemas(client) -> None:
    order_code, v_code = start_quick(client)
    regular = OutboundOrderFactory.it()

    order = client.get(f"/orders-outgoing/{order_code}").json()["data"]
    assert order["is_quick"] is True
    assert order["warehouse_orders"][0]["is_quick"] is True
    v = client.get(f"/warehouse/orders-outgoing/{v_code}").json()["data"]
    assert v["is_quick"] is True
    assert (
        client.get(f"/orders-outgoing/{regular.code}").json()["data"]["is_quick"]
        is False
    )


def test_create_quick_order_unknown_customer_creates_nothing(client, db) -> None:
    response = client.post("/orders-outgoing/quick", {"customer_code": "NOPE"})

    assert response.status_code == 404
    assert not OutboundOrder.objects.exists()
    assert not OutboundWarehouseOrder.objects.exists()


def test_create_quick_order_does_not_print(client, monkeypatch) -> None:
    from apps.warehouse.core.services.printing.auto_print import auto_print_service

    called = []
    monkeypatch.setattr(
        auto_print_service,
        "print_issue_note_on_commit",
        lambda *a, **k: called.append(a),
    )
    start_quick(client)

    assert called == []


# --- availability guard ---------------------------------------------------


@pytest.mark.parametrize(
    ("in_stock", "requested", "accepted"),
    [
        (10, 10, True),  # exact stock
        (10, 11, False),  # one short
        (10, 3, True),
        (0, 1, False),  # no stock
    ],
)
def test_add_item_checks_free_stock(
    product, inbound, client, in_stock, requested, accepted
) -> None:
    if in_stock:
        stock(product, inbound, in_stock)
    order_code, _ = start_quick(client)

    response = add_item(client, order_code, product, requested)

    order = OutboundOrder.objects.get(code=order_code)
    if accepted:
        assert response.status_code == 200, response.content
        assert order.items.count() == 1
        assert OutboundWarehouseOrderItem.objects.filter(
            warehouse_order__order=order
        ).exists()
    else:
        assert response.status_code == 400
        assert "Nedostatek" in response.json()["error"]["exception"]
        assert order.items.count() == 0
        assert not OutboundWarehouseOrderItem.objects.filter(
            warehouse_order__order=order
        ).exists()


def test_add_item_rejects_stock_reserved_by_another_order(
    product, inbound, client
) -> None:
    stock(product, inbound, 10)
    first, _ = start_quick(client)
    assert add_item(client, first, product, 8).status_code == 200

    second, _ = start_quick(client)
    assert add_item(client, second, product, 3).status_code == 400
    assert add_item(client, second, product, 2).status_code == 200


def test_add_item_non_physical_product_needs_no_stock(client) -> None:
    service = StockProductFactory(type=ProductTypeFactory(non_physical=True))
    order_code, v_code = start_quick(client)

    assert add_item(client, order_code, service, 5).status_code == 200
    assert not OutboundWarehouseOrderItem.objects.filter(
        warehouse_order__code=v_code
    ).exists()


def test_add_item_to_closed_quick_order_rejected(product, inbound, client) -> None:
    stock(product, inbound, 10)
    order_code, _ = start_quick(client)
    add_item(client, order_code, product, 1)
    # picking is not needed: force the OP into SENT like a closed sale
    OutboundOrder.objects.filter(code=order_code).update(state=OutboundOrderState.SENT)

    response = add_item(client, order_code, product, 1)

    assert response.status_code == 400
    assert "uzavřen" in response.json()["error"]["exception"]


def test_regular_order_still_accepts_unavailable_items(
    product, client, context, db
) -> None:
    order = OutboundOrderFactory.it(state=OutboundOrderState.SUBMITTED)

    response = add_item(client, order.code, product, 5)

    assert response.status_code == 200
    assert not order.is_quick


# --- add and pick ---------------------------------------------------------


def test_add_and_pick_adds_op_row_v_row_and_picks(product, inbound, client) -> None:
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 4},
    )

    assert response.status_code == 200, response.content
    order = OutboundOrder.objects.get(code=order_code)
    (op_item,) = order.items.all()
    assert op_item.amount == 4
    (row,) = OutboundWarehouseOrderItem.objects.filter(warehouse_order__code=v_code)
    assert row.source_order_item == op_item
    assert row.warehouse_item is not None
    assert row.warehouse_item.amount == 4
    # V is picked completely but stays open
    assert (
        OutboundWarehouseOrder.objects.get(code=v_code).state
        == OutboundWarehouseOrderState.STARTED
    )
    assert order.state == OutboundOrderState.PICKING


def test_add_and_pick_uses_scanned_item_even_if_planner_prefers_another(
    product, inbound, client
) -> None:
    preferred = stock(product, inbound, 5)
    scanned = stock(product, inbound, 50)
    order_code, v_code = start_quick(client)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": scanned.pk, "amount": 5},
    )

    assert response.status_code == 200, response.content
    (row,) = OutboundWarehouseOrderItem.objects.filter(warehouse_order__code=v_code)
    assert row.warehouse_item is not None
    assert row.warehouse_item.unpacked_from_id in (None, scanned.pk)
    preferred.refresh_from_db()
    assert preferred.amount == 5
    assert preferred.reserved_amount == 0


@pytest.mark.parametrize("amount", [0, -1, 11])
def test_add_and_pick_failure_leaves_nothing(product, inbound, client, amount) -> None:
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": amount},
    )

    assert response.status_code == 400
    assert not OutboundOrder.objects.get(code=order_code).items.exists()
    assert not OutboundWarehouseOrderItem.objects.filter(
        warehouse_order__code=v_code
    ).exists()


@pytest.mark.parametrize("tracking_level", ["FUNGIBLE", "BATCH"])
@pytest.mark.parametrize(
    ("in_stock", "amount"),
    [
        (10, 3),  # partial amount of a bigger item (split)
        (10, 10),  # the whole item
        (10, "0.5"),  # fractional
    ],
)
def test_add_and_pick_bulk_goods(
    product, inbound, client, tracking_level, in_stock, amount
) -> None:
    extra = {"batch": BatchFactory()} if tracking_level == "BATCH" else {}
    item = stock(product, inbound, in_stock, tracking_level=tracking_level, **extra)
    order_code, v_code = start_quick(client)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": amount},
    )

    assert response.status_code == 200, response.content
    (row,) = OutboundWarehouseOrderItem.objects.filter(warehouse_order__code=v_code)
    assert row.warehouse_item is not None
    assert row.warehouse_item.amount == Decimal(str(amount))
    remaining = sum(
        i.amount
        for i in WarehouseItem.objects.filter(stock_product=product).exclude(
            pk=row.warehouse_item.pk
        )
    )
    assert remaining == in_stock - Decimal(str(amount))


def test_add_and_pick_bulk_shortfall_returns_quick_sell_error(
    product, inbound, client
) -> None:
    item = stock(product, inbound, 5)
    order_code, v_code = start_quick(client)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 6},
    )

    assert response.status_code == 400
    assert response.json()["error"]["error_code"] == "WAR_0012"
    item.refresh_from_db()
    assert item.amount == 5


def test_add_and_pick_respects_reservation_of_other_order(
    product, inbound, client
) -> None:
    item = stock(product, inbound, 10)
    other, _ = start_quick(client)
    assert add_item(client, other, product, 8).status_code == 200
    order_code, v_code = start_quick(client)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 3},
    )

    assert response.status_code == 400
    assert not OutboundOrder.objects.get(code=order_code).items.exists()


def test_add_and_pick_rejected_for_regular_v(product, inbound, client, context) -> None:
    from apps.warehouse.tests.factories.warehouse import WarehouseOrderOutFactory

    item = stock(product, inbound, 10)
    regular = WarehouseOrderOutFactory.it(
        order=OutboundOrderFactory.it(), state=OutboundWarehouseOrderState.PENDING
    )

    response = client.post(
        f"/warehouse/orders-outgoing/{regular.code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 1},
    )

    assert response.status_code == 400


# --- never auto-completes / close -----------------------------------------


def test_v_stays_open_after_full_pick(product, inbound, client) -> None:
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)
    add_item(client, order_code, product, 10)
    (row,) = OutboundWarehouseOrderItem.objects.filter(warehouse_order__code=v_code)

    response = client.post(
        f"/warehouse/orders-outgoing/{v_code}/order-items/{row.pk}/assign",
        {"warehouse_item_id": item.pk},
    )

    assert response.status_code == 200, response.content
    assert (
        OutboundWarehouseOrder.objects.get(code=v_code).state
        == OutboundWarehouseOrderState.STARTED
    )
    assert (
        OutboundOrder.objects.get(code=order_code).state == OutboundOrderState.PICKING
    )


def test_close_completes_v_and_sends_order(product, inbound, client) -> None:
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)
    client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 10},
    )

    response = client.post(f"/orders-outgoing/{order_code}/quick/close")

    assert response.status_code == 200, response.content
    assert (
        OutboundWarehouseOrder.objects.get(code=v_code).state
        == OutboundWarehouseOrderState.COMPLETED
    )
    assert OutboundOrder.objects.get(code=order_code).state == OutboundOrderState.SENT
    assert response.json()["data"]["state"]


def test_close_with_unpicked_rows_rejected(product, inbound, client) -> None:
    stock(product, inbound, 10)
    order_code, v_code = start_quick(client)
    add_item(client, order_code, product, 5)

    response = client.post(f"/orders-outgoing/{order_code}/quick/close")

    assert response.status_code == 400
    assert "nejsou vyskladněné" in response.json()["error"]["exception"]
    assert (
        OutboundWarehouseOrder.objects.get(code=v_code).state
        != OutboundWarehouseOrderState.COMPLETED
    )


def test_close_empty_quick_order_cancels_it(client) -> None:
    order_code, v_code = start_quick(client)

    response = client.post(f"/orders-outgoing/{order_code}/quick/close")

    assert response.status_code == 200, response.content
    assert (
        OutboundOrder.objects.get(code=order_code).state == OutboundOrderState.CANCELLED
    )
    assert (
        OutboundWarehouseOrder.objects.get(code=v_code).state
        == OutboundWarehouseOrderState.CANCELLED
    )


def test_double_close_rejected(product, inbound, client) -> None:
    item = stock(product, inbound, 10)
    order_code, v_code = start_quick(client)
    client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 2},
    )
    assert client.post(f"/orders-outgoing/{order_code}/quick/close").status_code == 200

    response = client.post(f"/orders-outgoing/{order_code}/quick/close")

    assert response.status_code == 400
    assert "uzavřen" in response.json()["error"]["exception"]


def test_close_regular_order_rejected(client, db) -> None:
    order = OutboundOrderFactory.it(state=OutboundOrderState.PICKING)

    response = client.post(f"/orders-outgoing/{order.code}/quick/close")

    assert response.status_code == 400
    assert "není rychlý prodej" in response.json()["error"]["exception"]


def test_regular_order_v_completes_on_full_pick(
    product, inbound, client, context
) -> None:
    """Regression: only quick sells are kept open."""
    from apps.warehouse.tests.test_api.test_picking_itinerary import make_v

    item = stock(product, inbound, 10)
    v = make_v(product, 10, context)
    (row,) = v.order_items.all()

    response = client.post(
        f"/warehouse/orders-outgoing/{v.code}/order-items/{row.pk}/assign",
        {"warehouse_item_id": item.pk},
    )

    assert response.status_code == 200

    v.refresh_from_db()
    assert v.state == OutboundWarehouseOrderState.COMPLETED
    assert not v.is_quick
    assert Decimal(str(row.amount)) == 10


# --- personal pickup type + automatic delivery note --------------------------

RENDER = "apps.warehouse.core.services.gate_emails.GateEmailService._render_pdf"


@pytest.fixture
def pdf(celery_inline):
    with mock.patch(RENDER, return_value=b"%PDF-1.4 test") as render:
        yield render


@pytest.fixture
def smtp(db):
    return EmailAccountFactory(default=True)


def shipping_type_of(order_code: str):
    return OutboundOrder.objects.get(code=order_code).shipping.shipping_type


def audit_texts(obj) -> list[str]:
    return [log.reason or "" for log in AuditLog.objects.for_object(obj).order_by("pk")]


@pytest.mark.parametrize(
    "types, expected",
    [
        ([], None),
        ([("Osobně", True)], "Osobně"),
        ([("Zásilkovna", False)], None),
        # first by name wins, carriers are ignored
        ([("Zásilkovna", False), ("Osobně B", True), ("Osobně A", True)], "Osobně A"),
    ],
)
def test_create_sets_first_personal_pickup_type(client, types, expected) -> None:
    for name, pickup in types:
        ShippingTypeFactory(name=name, is_personal_pickup=pickup)

    order_code, _ = start_quick(client)

    shipping_type = shipping_type_of(order_code)
    if expected is None:
        assert shipping_type.is_unknown
    else:
        assert shipping_type.name == expected
        assert any(
            expected in text
            for text in audit_texts(OutboundOrder.objects.get(code=order_code))
        )


def test_create_overrides_customer_default_shipping_type(client) -> None:
    carrier = ShippingTypeFactory(name="Balík", is_personal_pickup=False)
    pickup = ShippingTypeFactory(name="Osobně", is_personal_pickup=True)
    customer = CustomerFactory(default_shipping_type=carrier)

    response = client.post("/orders-outgoing/quick", {"customer_code": customer.code})

    assert response.status_code == 200, response.content
    order_code = response.json()["data"]["order_code"]
    assert shipping_type_of(order_code) == pickup


def test_create_without_pickup_type_keeps_customer_default(client) -> None:
    carrier = ShippingTypeFactory(name="Balík", is_personal_pickup=False)
    customer = CustomerFactory(default_shipping_type=carrier)

    response = client.post("/orders-outgoing/quick", {"customer_code": customer.code})

    assert shipping_type_of(response.json()["data"]["order_code"]) == carrier


def picked_quick(client, product, inbound, customer=None) -> tuple[str, str]:
    order_code, v_code = start_quick(client)
    item = stock(product, inbound, 10)
    client.post(
        f"/warehouse/orders-outgoing/{v_code}/quick/add-and-pick",
        {"warehouse_item_id": item.pk, "amount": 2},
    )
    return order_code, v_code


def close(client, order_code, capture):
    with capture(execute=True):
        return client.post(f"/orders-outgoing/{order_code}/quick/close")


def test_close_mails_delivery_note_automatically(
    product,
    inbound,
    client,
    smtp,
    pdf,
    celery_inline,
    django_capture_on_commit_callbacks,
) -> None:
    ShippingTypeFactory(name="Osobně", is_personal_pickup=True)
    order_code, v_code = picked_quick(client, product, inbound)
    order = OutboundOrder.objects.get(code=order_code)
    order.customer.email = "walkin@example.com"
    order.customer.save()

    response = close(client, order_code, django_capture_on_commit_callbacks)

    assert response.status_code == 200, response.content
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["walkin@example.com"]
    assert order_code in message.subject
    assert [a[0] for a in message.attachments][0] == f"{order_code}.pdf"
    v = OutboundWarehouseOrder.objects.get(code=v_code)
    for record in (order, v):
        assert any(
            "automaticky na walkin@example.com" in text for text in audit_texts(record)
        )
    # the delivery itself is audited by the mail service on the OP
    assert any("odeslán e-mailem" in text for text in audit_texts(order))


@pytest.mark.parametrize(
    "email, with_smtp, with_pickup, reason",
    [
        ("", True, True, "e-mailovou adresu"),
        ("walkin@example.com", False, True, "E-mailový server"),
        ("walkin@example.com", True, False, "nevyzvedává osobně"),
    ],
)
def test_close_skips_mail_but_still_closes(
    product,
    inbound,
    client,
    pdf,
    celery_inline,
    django_capture_on_commit_callbacks,
    email,
    with_smtp,
    with_pickup,
    reason,
) -> None:
    if with_smtp:
        EmailAccountFactory(default=True)
    if with_pickup:
        ShippingTypeFactory(name="Osobně", is_personal_pickup=True)
    order_code, v_code = picked_quick(client, product, inbound)
    order = OutboundOrder.objects.get(code=order_code)
    order.customer.email = email
    order.customer.save()

    response = close(client, order_code, django_capture_on_commit_callbacks)

    assert response.status_code == 200, response.content
    assert mail.outbox == []
    assert OutboundOrder.objects.get(code=order_code).state == OutboundOrderState.SENT
    v = OutboundWarehouseOrder.objects.get(code=v_code)
    for record in (order, v):
        assert any(
            "nebyl automaticky odeslán" in t and reason in t
            for t in audit_texts(record)
        )


def test_close_survives_mail_failure_and_audits_it(
    product,
    inbound,
    client,
    smtp,
    pdf,
    django_capture_on_commit_callbacks,
) -> None:
    ShippingTypeFactory(name="Osobně", is_personal_pickup=True)
    order_code, v_code = picked_quick(client, product, inbound)
    order = OutboundOrder.objects.get(code=order_code)
    order.customer.email = "walkin@example.com"
    order.customer.save()

    with mock.patch(
        "apps.warehouse.core.services.email.EmailService.send",
        side_effect=RuntimeError("broker down"),
    ):
        response = close(client, order_code, django_capture_on_commit_callbacks)

    assert response.status_code == 200, response.content
    assert OutboundOrder.objects.get(code=order_code).state == OutboundOrderState.SENT
    for record in (order, OutboundWarehouseOrder.objects.get(code=v_code)):
        assert any("selhalo: broker down" in t for t in audit_texts(record))


def test_close_empty_quick_order_sends_nothing(
    client, smtp, pdf, django_capture_on_commit_callbacks
) -> None:
    ShippingTypeFactory(name="Osobně", is_personal_pickup=True)
    order_code, _ = start_quick(client)

    response = close(client, order_code, django_capture_on_commit_callbacks)

    assert response.status_code == 200, response.content
    assert mail.outbox == []
    assert not any(
        "automatick" in t
        for t in audit_texts(OutboundOrder.objects.get(code=order_code))
    )
