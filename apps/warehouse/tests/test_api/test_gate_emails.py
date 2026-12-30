"""E-mails sent at the gates of the order flow: templates, dialog drafts, dispatch"""

from io import BytesIO
from typing import cast
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.files.base import ContentFile
from django.test import Client
from PIL import Image

from apps.warehouse.core.email_html import html_to_text, wrap_html_document
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.gate_emails import gate_email_service
from apps.warehouse.models.settings import EmailGate, EmailTemplate, GlobalSettings

from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.orders import (
    InboundOrderState,
    OutboundOrder,
    OutboundOrderState,
)
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InboundOrderItemFactory,
    InvoiceFactory,
    OutboundCalculationFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
    OutboundOrderShippingFactory,
    ShippingTypeFactory,
)
from apps.warehouse.tests.factories.settings import (
    EmailAccountFactory,
    EmailTemplateFactory,
)
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/gate-emails"
RENDER = "apps.warehouse.core.services.gate_emails.GateEmailService._render_pdf"


@pytest.fixture(autouse=True)
def pdf():
    with patch(RENDER, return_value=b"%PDF-1.4 test") as render:
        yield render


@pytest.fixture
def client(celery_inline) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


@pytest.fixture
def smtp(db):
    return EmailAccountFactory(
        name="Shop", from_email="shop@example.com", from_name="Shop", default=True
    )


def send_body(**overrides) -> dict:
    return {
        "send_email": True,
        "to": ["buyer@example.com"],
        "subject": "Hi",
        "body": "Body",
        **overrides,
    }


def trail(record) -> list[AuditLog]:
    return list(AuditLog.objects.for_object(record).order_by("pk"))


# -------------------------------------------------------------------- templates


@pytest.mark.django_db
def test_templates_list_all_gates_with_defaults(client):
    data = client.get(f"{URL}/templates").json()["data"]

    assert [t["gate"] for t in data] == [
        "inbound_order",
        "offer",
        "outbound_order",
        "delivery_note",
        "invoice",
    ]
    by_gate = {t["gate"]: t for t in data}
    # OV is off by default, the other confirmations on
    assert by_gate["inbound_order"]["enabled"] is False
    assert by_gate["outbound_order"]["enabled"] is True
    assert by_gate["offer"]["subject"] == "Nabídka {code}"
    assert "code" in by_gate["offer"]["placeholders"]
    assert by_gate["outbound_order"]["trigger"]


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_templates_require_superuser(method, celery_inline):
    normal = Client()
    normal.force_login(cast(User, UserFactory()))
    url = f"{URL}/templates" + ("" if method == "get" else "/offer")

    assert getattr(Client(), method)(url).status_code == 401
    assert getattr(normal, method)(url).status_code == 403


@pytest.mark.django_db
def test_update_template_is_partial_and_persisted(client):
    response = client.put(
        f"{URL}/templates/offer",
        {"subject": "Offer {code}"},
        content_type="application/json",
    )

    data = response.json()["data"]
    assert data["subject"] == "Offer {code}"
    assert data["account_id"] is None
    # untouched fields keep the defaults
    assert data["body"].startswith("<p>Dobrý den")
    assert data["enabled"] is True
    assert client.get(f"{URL}/templates").json()["data"][1]["subject"] == (
        "Offer {code}"
    )


@pytest.mark.django_db
def test_update_template_toggle_off(client):
    client.put(
        f"{URL}/templates/outbound_order",
        {"enabled": False},
        content_type="application/json",
    )

    data = client.get(f"{URL}/templates").json()["data"]
    assert {t["gate"]: t["enabled"] for t in data}["outbound_order"] is False


def put_gate_template(client, gate: str, data: dict):
    return client.put(f"{URL}/templates/{gate}", data, content_type="application/json")


@pytest.mark.django_db
def test_update_template_sets_keeps_and_clears_account(client):
    account = EmailAccountFactory(name="Sales")

    data = put_gate_template(client, "offer", {"account_id": account.pk}).json()["data"]
    assert data["account_id"] == account.pk

    # not mentioned = kept
    data = put_gate_template(client, "offer", {"subject": "S"}).json()["data"]
    assert data["account_id"] == account.pk

    # explicit null = back to the default account
    data = put_gate_template(client, "offer", {"account_id": None}).json()["data"]
    assert data["account_id"] is None


@pytest.mark.django_db
def test_update_template_rejects_unknown_account(client):
    response = put_gate_template(client, "offer", {"account_id": 999})

    assert response.status_code == 404


@pytest.mark.django_db
def test_template_falls_back_when_its_account_is_deleted(client):
    account = EmailAccountFactory()
    put_gate_template(client, "offer", {"account_id": account.pk})

    account.delete()

    data = client.get(f"{URL}/templates").json()["data"]
    assert {t["gate"]: t["account_id"] for t in data}["offer"] is None


@pytest.mark.django_db
def test_reset_template_restores_defaults(client):
    EmailTemplateFactory(gate="offer", subject="Mine")

    data = client.delete(f"{URL}/templates/offer").json()["data"]

    assert data["subject"] == "Nabídka {code}"


@pytest.mark.django_db
def test_unknown_gate_is_rejected(client):
    assert client.get(f"{URL}/bogus/X-1/draft").status_code == 422


# ----------------------------------------------------------------------- drafts


@pytest.mark.django_db
def test_offer_draft_is_prefilled(client, smtp):
    customer = CustomerFactory(email="buyer@example.com", name="ACME")
    offer = OutboundCalculationFactory(customer=customer)
    sales = EmailAccountFactory(name="Sales")
    EmailTemplateFactory(
        gate="offer",
        subject="Offer {code} for {customer}",
        body="Dear {customer}, {unknown} {",
        account=sales,
    )

    data = client.get(f"{URL}/offer/{offer.code}/draft").json()["data"]

    assert data["applies"] is True
    assert data["confirms"] is False
    assert data["to"] == ["buyer@example.com"]
    assert data["subject"] == f"Offer {offer.code} for ACME"
    # unknown placeholders / stray braces survive instead of failing
    assert data["body"] == "<p>Dear ACME, {unknown} {</p>"
    assert data["account_id"] == sales.pk
    assert data["attachment"]["filename"] == f"{offer.code}.pdf"
    assert data["smtp_configured"] is True


@pytest.mark.django_db
def test_draft_without_customer_address_has_no_recipient(client, smtp):
    offer = OutboundCalculationFactory(customer=CustomerFactory(email=""))

    data = client.get(f"{URL}/offer/{offer.code}/draft").json()["data"]

    assert data["to"] == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "gate, factory, to",
    [
        ("invoice", InvoiceFactory, ["bill@x.cz", "acc@y.cz"]),
        ("offer", OutboundCalculationFactory, ["main@x.cz"]),
        ("outbound_order", OutboundOrderFactory, ["main@x.cz"]),
    ],
)
def test_billing_emails_only_apply_to_invoices(client, smtp, gate, factory, to):
    customer = CustomerFactory(email="main@x.cz", invoice_emails="bill@x.cz, acc@y.cz")
    record = factory(customer=customer)

    data = client.get(f"{URL}/{gate}/{record.code}/draft").json()["data"]

    assert data["to"] == to


@pytest.mark.django_db
@pytest.mark.parametrize(
    "invoice_emails, to",
    [
        ("", ["main@x.cz"]),
        (" , ", ["main@x.cz"]),
        ("a@x.cz", ["a@x.cz"]),
        ("a@x.cz, a@x.cz,b@x.cz", ["a@x.cz", "b@x.cz"]),
    ],
)
def test_invoice_draft_falls_back_to_main_email(client, smtp, invoice_emails, to):
    invoice = InvoiceFactory(
        customer=CustomerFactory(email="main@x.cz", invoice_emails=invoice_emails)
    )

    data = client.get(f"{URL}/invoice/{invoice.code}/draft").json()["data"]

    assert data["to"] == to


@pytest.mark.django_db
def test_invoice_without_any_address_has_no_recipient(client, smtp):
    invoice = InvoiceFactory(customer=CustomerFactory(email="", invoice_emails=""))

    assert client.get(f"{URL}/invoice/{invoice.code}/draft").json()["data"]["to"] == []


@pytest.mark.django_db
def test_invoice_is_sent_to_all_billing_addresses(client, smtp):
    invoice = InvoiceFactory(
        customer=CustomerFactory(email="main@x.cz", invoice_emails="a@x.cz, b@x.cz")
    )
    to = client.get(f"{URL}/invoice/{invoice.code}/draft").json()["data"]["to"]

    client.post(
        f"{URL}/invoice/{invoice.code}/send",
        send_body(to=to),
        content_type="application/json",
    )

    assert mail.outbox[0].to == ["a@x.cz", "b@x.cz"]


@pytest.mark.django_db
def test_draft_of_unknown_record_is_404(client):
    assert client.get(f"{URL}/offer/NOPE/draft").status_code == 404


@pytest.mark.django_db
def test_draft_open_to_normal_users(smtp, celery_inline):
    normal = Client()
    normal.force_login(cast(User, UserFactory()))
    invoice = InvoiceFactory()

    assert normal.get(f"{URL}/invoice/{invoice.code}/draft").status_code == 200
    assert Client().get(f"{URL}/invoice/{invoice.code}/draft").status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("requires", "enabled", "configured", "applies"),
    [
        (True, True, True, True),
        (False, True, True, False),  # the supplier does not want it
        (True, False, True, False),  # switched off globally (the default)
        (True, True, False, False),  # no SMTP server
    ],
)
def test_inbound_order_gate_needs_customer_toggle_and_setting(
    client, requires, enabled, configured, applies
):
    if configured:
        EmailAccountFactory(default=True)
    EmailTemplateFactory(gate="inbound_order", enabled=enabled)
    order = InboundOrderFactory(
        supplier=CustomerFactory(requires_order_email=requires, email="s@example.com"),
        state=InboundOrderState.DRAFT,
    )

    data = client.get(f"{URL}/inbound_order/{order.code}/draft").json()["data"]

    assert data["applies"] is applies
    assert data["confirms"] is True
    assert (data["reason"] is None) is applies


@pytest.mark.django_db
def test_inbound_order_gate_off_by_default(client, smtp):
    order = InboundOrderFactory(
        supplier=CustomerFactory(requires_order_email=True),
        state=InboundOrderState.DRAFT,
    )

    assert (
        client.get(f"{URL}/inbound_order/{order.code}/draft").json()["data"]["applies"]
        is False
    )


@pytest.mark.django_db
def test_confirmed_order_gates_do_not_apply_again(client, smtp):
    order = OutboundOrderFactory(state=OutboundOrderState.PICKING)

    data = client.get(f"{URL}/outbound_order/{order.code}/draft").json()["data"]

    assert data["applies"] is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("pickup", "automatic"), [(True, True), (False, False)], ids=["pickup", "carrier"]
)
def test_delivery_note_manual_for_any_shipping_type(client, smtp, pickup, automatic):
    order = OutboundOrderFactory(state=OutboundOrderState.SENT)
    OutboundOrderShippingFactory(
        order=order,
        shipping_type=ShippingTypeFactory(is_personal_pickup=pickup),
        email="pickup@example.com",
    )

    data = client.get(f"{URL}/delivery_note/{order.code}/draft").json()["data"]

    # the manual button is always offered, the automatic flow only for pickups
    assert data["applies"] is True
    assert data["automatic"] is automatic
    # the shipping address wins over the customer's one
    assert data["to"][0] == "pickup@example.com"


@pytest.mark.django_db
def test_delivery_note_without_shipping_manual_only(client, smtp):
    order = OutboundOrderFactory()

    data = client.get(f"{URL}/delivery_note/{order.code}/draft").json()["data"]

    assert data["applies"] is True
    assert data["automatic"] is False


# ---------------------------------------------------------------------- preview


@pytest.mark.django_db
def test_document_preview_is_the_pdf(client, pdf):
    invoice = InvoiceFactory()

    response = client.get(f"{URL}/invoice/{invoice.code}/document")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    pdf.assert_called_once()


@pytest.mark.django_db
def test_document_preview_of_unknown_record_is_404(client):
    assert client.get(f"{URL}/invoice/NOPE/document").status_code == 404


# --------------------------------------------------------------------- dispatch


def send(client, gate: str, record, **overrides):
    return client.post(
        f"{URL}/{gate}/{record.code}/send",
        send_body(**overrides),
        content_type="application/json",
    )


@pytest.mark.django_db
def test_offer_send_mails_pdf_and_audits(client, smtp):
    offer = OutboundCalculationFactory()

    response = send(client, "offer", offer)

    data = response.json()["data"]
    assert data["confirmed"] is False
    assert data["email"]["job_id"]
    (message,) = mail.outbox
    assert message.to == ["buyer@example.com"]
    assert message.subject == "Hi"
    assert message.body == "Body"
    assert message.from_email == "Shop <shop@example.com>"
    assert [a[0] for a in message.attachments] == [f"{offer.code}.pdf"]
    (entry,) = trail(offer)
    assert "buyer@example.com" in entry.reason


@pytest.mark.django_db
def test_send_uses_default_template_and_override_account_in_that_order(client, smtp):
    sales = EmailAccountFactory(from_email="sales@example.com", from_name="Sales")
    ad_hoc = EmailAccountFactory(from_email="adhoc@example.com", from_name="Ad hoc")
    offer = OutboundCalculationFactory()

    send(client, "offer", offer)  # no template -> the default account
    EmailTemplateFactory(gate="offer", account=sales)
    send(client, "offer", offer)  # the account of the template
    send(client, "offer", offer, account_id=ad_hoc.pk)  # ad hoc override

    assert [m.from_email for m in mail.outbox] == [
        "Shop <shop@example.com>",
        "Sales <sales@example.com>",
        "Ad hoc <adhoc@example.com>",
    ]


@pytest.mark.django_db
def test_draft_offers_default_account_when_template_has_none(client, smtp):
    offer = OutboundCalculationFactory()

    data = client.get(f"{URL}/offer/{offer.code}/draft").json()["data"]

    assert data["account_id"] == smtp.pk


@pytest.mark.django_db
@pytest.mark.parametrize("unusable", ["unknown", "unconfigured"])
def test_send_with_bad_account_is_refused_and_does_not_confirm(client, smtp, unusable):
    order = OutboundOrderFactory(state=OutboundOrderState.SUBMITTED)
    account_id = 999 if unusable == "unknown" else EmailAccountFactory(host="").pk

    response = send(client, "outbound_order", order, account_id=account_id)

    assert response.status_code == 400
    assert mail.outbox == []
    order.refresh_from_db()
    assert order.state == OutboundOrderState.SUBMITTED


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"to": []},
        {"to": ["not-an-address"]},
        {"send_email": False},  # an offer cannot be "confirmed" without a mail
    ],
)
def test_invalid_send_is_refused(client, smtp, overrides):
    offer = OutboundCalculationFactory()

    response = client.post(
        f"{URL}/offer/{offer.code}/send",
        send_body(**overrides),
        content_type="application/json",
    )

    assert response.status_code == 400
    assert mail.outbox == []
    assert trail(offer) == []


@pytest.mark.django_db
def test_send_without_smtp_is_refused(client):
    offer = OutboundCalculationFactory()

    response = client.post(
        f"{URL}/offer/{offer.code}/send",
        send_body(),
        content_type="application/json",
    )

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_outbound_order_confirmation_transitions_and_mails(client, smtp):
    order = OutboundOrderFactory()
    OutboundOrderItemFactory(order=order)

    response = client.post(
        f"{URL}/outbound_order/{order.code}/send",
        send_body(),
        content_type="application/json",
    )

    assert response.json()["data"]["confirmed"] is True
    order.refresh_from_db()
    assert order.state == OutboundOrderState.PICKING
    assert len(mail.outbox) == 1
    # the state change and the mail are both on the trail
    assert len(trail(order)) == 2


@pytest.mark.django_db
def test_outbound_order_confirm_without_mail(client, smtp):
    order = OutboundOrderFactory()
    OutboundOrderItemFactory(order=order)

    response = client.post(
        f"{URL}/outbound_order/{order.code}/send",
        {"send_email": False},
        content_type="application/json",
    )

    assert response.json()["data"] == {"confirmed": True, "email": None}
    order.refresh_from_db()
    assert order.state == OutboundOrderState.PICKING
    assert mail.outbox == []


@pytest.mark.django_db
def test_refused_mail_does_not_confirm_the_order(client, smtp):
    order = OutboundOrderFactory()
    OutboundOrderItemFactory(order=order)

    response = client.post(
        f"{URL}/outbound_order/{order.code}/send",
        send_body(to=["broken"]),
        content_type="application/json",
    )

    assert response.status_code == 400
    assert OutboundOrder.objects.get(pk=order.pk).state == OutboundOrderState.SUBMITTED


@pytest.mark.django_db
def test_failing_confirmation_sends_nothing(client, smtp):
    order = OutboundOrderFactory()  # no items - cannot be confirmed

    response = client.post(
        f"{URL}/outbound_order/{order.code}/send",
        send_body(),
        content_type="application/json",
    )

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_inbound_order_confirmation_transitions_and_mails(client, smtp):
    order = InboundOrderFactory(
        supplier=CustomerFactory(requires_order_email=True),
        state=InboundOrderState.DRAFT,
    )
    InboundOrderItemFactory(order=order)

    response = client.post(
        f"{URL}/inbound_order/{order.code}/send",
        send_body(),
        content_type="application/json",
    )

    assert response.json()["data"]["confirmed"] is True
    order.refresh_from_db()
    assert order.state == InboundOrderState.SUBMITTED
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_delivery_note_send(client, smtp):
    order = OutboundOrderFactory(state=OutboundOrderState.SENT)

    data = client.post(
        f"{URL}/delivery_note/{order.code}/send",
        send_body(),
        content_type="application/json",
    ).json()["data"]

    assert data["confirmed"] is False
    assert [a[0] for a in mail.outbox[0].attachments] == [f"{order.code}.pdf"]
    order.refresh_from_db()
    assert order.state == OutboundOrderState.SENT


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("pickup", "sent"), [(True, True), (False, False)], ids=["pickup", "carrier"]
)
def test_delivery_note_auto_send_stays_pickup_only(client, smtp, pickup, sent):
    order = OutboundOrderFactory(state=OutboundOrderState.SENT)
    OutboundOrderShippingFactory(
        order=order,
        shipping_type=ShippingTypeFactory(is_personal_pickup=pickup),
        email="pickup@example.com",
    )

    result = gate_email_service.auto_send(
        EmailGate.DELIVERY_NOTE, order.code, RequestContext(username="x", user_id=None)
    )

    assert result is sent
    assert len(mail.outbox) == (1 if sent else 0)


@pytest.mark.django_db
def test_delivery_note_send_for_carrier_order(client, smtp):
    order = OutboundOrderFactory(state=OutboundOrderState.SENT)
    OutboundOrderShippingFactory(
        order=order,
        shipping_type=ShippingTypeFactory(is_personal_pickup=False),
        email="carrier@example.com",
    )

    data = client.post(
        f"{URL}/delivery_note/{order.code}/send",
        send_body(),
        content_type="application/json",
    ).json()["data"]

    assert data["confirmed"] is False
    assert len(mail.outbox) == 1


# ------------------------------------------------------- flags feeding the gates


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Offer {code}", "Offer N-1"),
        ("{code} {code}", "N-1 N-1"),
        ("{unknown}", "{unknown}"),
        ("{", "{"),
        ("{} {0} {code.x}", "{} {0} {code.x}"),
        ("{{code}}", "{N-1}"),
        ("", ""),
    ],
)
def test_fill_placeholders(text, expected):
    from apps.warehouse.core.services.gate_emails import fill_placeholders

    assert fill_placeholders(text, {"code": "N-1"}) == expected


@pytest.mark.django_db
def test_shipping_type_pickup_flag_roundtrip(client):
    created = client.post(
        "/api/v1/shipping-types",
        {"name": "Osobní odběr", "is_personal_pickup": True},
        content_type="application/json",
    ).json()["data"]
    assert created["is_personal_pickup"] is True

    updated = client.put(
        f"/api/v1/shipping-types/{created['id']}",
        {"name": "Osobní odběr", "is_personal_pickup": False},
        content_type="application/json",
    ).json()["data"]
    assert updated["is_personal_pickup"] is False


@pytest.mark.django_db
def test_shipping_type_pickup_defaults_off(client):
    created = client.post(
        "/api/v1/shipping-types", {"name": "PPL"}, content_type="application/json"
    ).json()["data"]

    assert created["is_personal_pickup"] is False


@pytest.mark.django_db
def test_customer_order_email_flag_defaults_off_and_is_read(client):
    customer = CustomerFactory(requires_order_email=True)

    data = client.get(f"/api/v1/customers/{customer.code}").json()["data"]

    assert data["requires_order_email"] is True
    assert CustomerFactory().requires_order_email is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("gate", "factory"),
    [
        ("inbound_order", InboundOrderFactory),
        ("offer", OutboundCalculationFactory),
        ("outbound_order", OutboundOrderFactory),
        ("delivery_note", OutboundOrderFactory),
        ("invoice", InvoiceFactory),
    ],
)
def test_external_code_placeholder_in_every_gate(client, smtp, gate, factory):
    record = factory(external_code="CUST-42")
    EmailTemplateFactory(gate=gate, subject="{code} / {external_code}", body="")

    data = client.get(f"{URL}/{gate}/{record.code}/draft").json()["data"]

    assert data["subject"] == f"{record.code} / CUST-42"
    templates = client.get(f"{URL}/templates").json()["data"]
    assert all("external_code" in t["placeholders"] for t in templates)


@pytest.mark.django_db
def test_external_code_placeholder_empty_when_missing(client, smtp):
    record = OutboundCalculationFactory(external_code=None)
    EmailTemplateFactory(gate="offer", subject="[{external_code}]", body="")

    data = client.get(f"{URL}/offer/{record.code}/draft").json()["data"]

    assert data["subject"] == "[]"


# ------------------------------------------------------------------ HTML e-mails


def put_template(client, **body):
    return client.put(f"{URL}/templates/offer", body, content_type="application/json")


@pytest.fixture
def logo(db, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    buffer = BytesIO()
    Image.new("RGB", (20, 10), "red").save(buffer, "PNG")
    global_settings = GlobalSettings.load()
    global_settings.logo.save("logo.png", ContentFile(buffer.getvalue()))
    return buffer.getvalue()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sent, expected",
    [
        ("<p>Hi <b>there</b></p>", "<p>Hi <b>there</b></p>"),
        ("<p>x</p><script>alert(1)</script>", "<p>x</p>"),
        ('<p onclick="evil()">x</p>', "<p>x</p>"),
        (
            '<a href="javascript:alert(1)">x</a>',
            '<a rel="noopener noreferrer">x</a>',
        ),
        ('<img src="https://evil.example/t.png"><p>x</p>', "<p>x</p>"),
        ('<p style="color:red" class="a">x</p>', "<p>x</p>"),
        ("", ""),
    ],
)
def test_update_template_sanitises_html(client, sent, expected):
    data = put_template(client, body=sent).json()["data"]

    assert data["body"] == expected
    assert EmailTemplate.objects.get(gate="offer").body_is_html is True


@pytest.mark.django_db
def test_update_template_keeps_safe_links(client):
    data = put_template(client, body='<a href="https://example.com">x</a>').json()[
        "data"
    ]

    assert 'href="https://example.com"' in data["body"]


@pytest.mark.django_db
def test_update_template_rejects_oversized_body(client):
    response = put_template(client, body="x" * 50_001)

    assert response.status_code == 422


@pytest.mark.django_db
@pytest.mark.parametrize(
    "legacy, expected",
    [
        ("Line1\nLine2", "<p>Line1<br>Line2</p>"),
        ("A\n\nB", "<p>A</p><p>B</p>"),
        ("<b>x</b> & y", "<p>&lt;b&gt;x&lt;/b&gt; &amp; y</p>"),
        ("", ""),
    ],
)
def test_legacy_plain_text_template_is_converted(client, legacy, expected):
    EmailTemplateFactory(gate="offer", body=legacy, body_is_html=False)

    data = client.get(f"{URL}/templates").json()["data"]

    assert {t["gate"]: t["body"] for t in data}["offer"] == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    "first_name, last_name, username, expected",
    [
        ("Jana", "Nováková", "jana", "Jana Nováková"),
        ("", "", "jana", "jana"),
        ("Jana", "", "jana", "Jana"),
        ("<b>Jo</b>", "", "jo", "&lt;b&gt;Jo&lt;/b&gt;"),
    ],
)
def test_draft_fills_full_name_of_the_sender(
    first_name, last_name, username, expected, smtp
):
    user = UserFactory(
        username=username, first_name=first_name, last_name=last_name, superuser=True
    )
    client = Client()
    client.force_login(cast(User, user))
    offer = OutboundCalculationFactory()
    EmailTemplateFactory(
        gate="offer", body="<p>Bye, {full_name}</p>", body_is_html=True
    )

    data = client.get(f"{URL}/offer/{offer.code}/draft").json()["data"]

    assert data["body"] == f"<p>Bye, {expected}</p>"


@pytest.mark.django_db
def test_draft_escapes_customer_name_and_keeps_logo_placeholder(client, smtp):
    offer = OutboundCalculationFactory(customer=CustomerFactory(name="A&B <i>"))
    EmailTemplateFactory(
        gate="offer", body="<p>{customer}</p>{logo}", body_is_html=True
    )

    data = client.get(f"{URL}/offer/{offer.code}/draft").json()["data"]

    assert data["body"] == "<p>A&amp;B &lt;i&gt;</p>{logo}"


@pytest.mark.django_db
def test_html_send_is_multipart_with_inline_logo(client, smtp, logo):
    offer = OutboundCalculationFactory()
    CustomerFactory(is_self=True, name='Acme "&" Co')

    response = client.post(
        f"{URL}/offer/{offer.code}/send",
        send_body(body="<p>Hi <b>you</b></p>{logo}", body_is_html=True),
        content_type="application/json",
    )

    assert response.status_code == 200
    (message,) = mail.outbox
    assert message.body == "Hi you"
    html_body, mimetype = message.alternatives[0]
    assert mimetype == "text/html"
    assert (
        '<img src="cid:logo" alt="Acme &quot;&amp;&quot; Co" height="80"' in html_body
    )
    assert 'style="height:80px; width:auto;"' in html_body
    assert "max-height" not in html_body
    assert "{logo}" not in html_body
    assert "<title>Hi</title>" in html_body
    assert html_body.startswith("<!DOCTYPE html>")
    assert "<html" in html_body and "<head>" in html_body and "<body" in html_body
    assert html_body.rstrip().endswith("</html>")
    raw = message.message().as_string()
    assert "Content-ID: <logo>" in raw
    assert f"{offer.code}.pdf" in raw


@pytest.mark.django_db
def test_html_send_without_logo_renders_it_empty(client, smtp):
    offer = OutboundCalculationFactory()

    client.post(
        f"{URL}/offer/{offer.code}/send",
        send_body(body="<p>Hi</p>{logo}", body_is_html=True),
        content_type="application/json",
    )

    (message,) = mail.outbox
    assert "<p>Hi</p>" in message.alternatives[0][0]
    assert "Content-ID" not in message.message().as_string()


@pytest.mark.django_db
def test_html_send_sanitises_the_body(client, smtp):
    offer = OutboundCalculationFactory()

    client.post(
        f"{URL}/offer/{offer.code}/send",
        send_body(
            body='<p onclick="x()">Hi</p><script>1</script><img src="http://e.x/a.png">',
            body_is_html=True,
        ),
        content_type="application/json",
    )

    (message,) = mail.outbox
    assert "<p>Hi</p>" in message.alternatives[0][0]


@pytest.mark.django_db
def test_plain_send_stays_plain_text(client, smtp):
    offer = OutboundCalculationFactory()

    client.post(
        f"{URL}/offer/{offer.code}/send",
        send_body(body="<b>literal</b> {logo}"),
        content_type="application/json",
    )

    (message,) = mail.outbox
    assert message.body == "<b>literal</b> {logo}"
    assert not getattr(message, "alternatives", [])


@pytest.mark.parametrize(
    "value, expected",
    [
        ("<p>A</p><p>B</p>", "A\n\nB"),
        ("A<br>B", "A\nB"),
        ("<ul><li>x</li><li>y</li></ul>", "- x\n- y"),
        ('<a href="https://e.x">link</a>', "link (https://e.x)"),
        ("<p>a &amp; b</p>", "a & b"),
        ("", ""),
    ],
)
def test_html_to_text(value, expected):
    assert html_to_text(value) == expected


@pytest.mark.parametrize("fragment", ["<p>x</p>", "", "plain <b>b</b>"])
def test_wrap_html_document_is_complete(fragment):
    document = wrap_html_document(fragment, "Subj")

    assert document.startswith("<!DOCTYPE html>")
    assert '<html lang="cs">' in document
    assert 'charset="utf-8"' in document
    assert 'name="viewport"' in document
    assert "<title>Subj</title>" in document
    assert '<body style="margin:0; padding:0;">' in document
    assert fragment in document
    assert document.index("<td") < document.index("</td>")
    assert document.rstrip().endswith("</html>")


def test_wrap_html_document_layout_table_and_h2():
    document = wrap_html_document("<h2>Head</h2><p>x</p>", "S")

    assert (
        '<table role="presentation" width="100%" cellpadding="0" '
        'cellspacing="0" border="0">'
    ) in document
    assert document.count("<td") == 1
    assert (
        '<td style="padding:16px; font-family:Arial, Helvetica, sans-serif; '
        'font-size:14px;">'
    ) in document
    assert '<h2 style="font-size:20px;">Head</h2>' in document


@pytest.mark.parametrize(
    "subject, title",
    [
        ("", "E-mail"),
        ("   ", "E-mail"),
        ("A & B <x>", "A &amp; B &lt;x&gt;"),
    ],
)
def test_wrap_html_document_title_escaped(subject, title):
    assert f"<title>{title}</title>" in wrap_html_document("<p>x</p>", subject)


def test_wrap_html_document_lang_escaped():
    assert '<html lang="en">' in wrap_html_document("", "s", lang="en")
    assert 'lang="x&quot;y"' in wrap_html_document("", "s", lang='x"y')
