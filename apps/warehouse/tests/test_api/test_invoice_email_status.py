"""The e-mail delivery flag of outbound invoices"""

import smtplib
from typing import cast
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.mail.backends import locmem
from django.test import Client

from apps.warehouse.core.services import audit_service
from apps.warehouse.core.services.invoices import invoice_service
from apps.warehouse.models.orders import Invoice, InvoiceEmailStatus
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.settings import EmailAccountFactory
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/gate-emails"
RENDER = "apps.warehouse.core.services.gate_emails.GateEmailService._render_pdf"
SENT, FAILED = InvoiceEmailStatus.SENT, InvoiceEmailStatus.FAILED


@pytest.fixture(autouse=True)
def pdf():
    with patch(RENDER, return_value=b"%PDF-1.4 test"):
        yield


@pytest.fixture
def client(celery_inline) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


@pytest.fixture
def smtp(db):
    return EmailAccountFactory(
        default=True, from_email="shop@example.com", from_name="Shop"
    )


def status_of(invoice: Invoice) -> str | None:
    return Invoice.objects.get(pk=invoice.pk).email_status


def send(client: Client, invoice: Invoice, to: str = "buyer@example.com"):
    return client.post(
        f"{URL}/invoice/{invoice.code}/send",
        {"send_email": True, "to": [to], "subject": "Hi", "body": "Body"},
        content_type="application/json",
    )


def refuse_delivery(monkeypatch) -> None:
    def refuse(self, messages):
        raise smtplib.SMTPRecipientsRefused({})

    monkeypatch.setattr(locmem.EmailBackend, "send_messages", refuse)


# -------------------------------------------------------------------- service


@pytest.mark.django_db
@pytest.mark.parametrize(
    "attempts, expected",
    [
        ([SENT], "sent"),
        ([FAILED], "failed"),
        ([FAILED, SENT], "sent"),  # a later resend clears the failure
        ([SENT, FAILED], "failed"),  # last attempt wins
        ([SENT, SENT], "sent"),
        ([], None),
    ],
)
def test_last_attempt_wins(attempts, expected):
    invoice = InvoiceFactory()
    ref = audit_service.encode_ref(invoice)

    for attempt in attempts:
        assert invoice_service.record_email_status(ref, attempt) is True

    assert status_of(invoice) == expected


@pytest.mark.django_db
def test_vanished_invoice_is_ignored():
    invoice = InvoiceFactory()
    ref = audit_service.encode_ref(invoice)
    invoice.delete()

    assert invoice_service.record_email_status(ref, SENT) is False


@pytest.mark.django_db
@pytest.mark.parametrize("ref", [None, {}])
def test_missing_ref_is_ignored(ref):
    invoice = InvoiceFactory()

    assert invoice_service.record_email_status(ref, SENT) is False
    assert status_of(invoice) is None


@pytest.mark.django_db
def test_non_invoice_ref_leaves_invoices_untouched():
    invoice = InvoiceFactory(pk=1)
    other = InboundOrderFactory(pk=1)  # same pk, another model

    assert (
        invoice_service.record_email_status(audit_service.encode_ref(other), SENT)
        is False
    )
    assert status_of(invoice) is None


# ------------------------------------------------------------------------ API


@pytest.mark.django_db
@pytest.mark.parametrize("status", [None, "sent", "failed"])
def test_list_and_detail_expose_the_status(client, status):
    invoice = InvoiceFactory(email_status=status)
    OutboundOrderFactory(invoice=invoice, customer=invoice.customer)

    listed = client.get("/api/v1/invoices/outbound").json()["data"]
    detail = client.get(f"/api/v1/invoices/{invoice.code}").json()["data"]

    assert [row["email_status"] for row in listed if row["code"] == invoice.code] == [
        status
    ]
    assert detail["email_status"] == status


@pytest.mark.django_db
def test_send_flags_the_invoice_as_sent(client, smtp):
    invoice = InvoiceFactory()

    assert send(client, invoice).status_code == 200

    assert status_of(invoice) == "sent"


@pytest.mark.django_db
def test_delivery_failure_flags_the_invoice_as_failed(client, smtp, monkeypatch):
    invoice = InvoiceFactory()
    refuse_delivery(monkeypatch)

    send(client, invoice)

    assert status_of(invoice) == "failed"


@pytest.mark.django_db
def test_resend_after_failure_clears_it(client, smtp, monkeypatch):
    invoice = InvoiceFactory()
    with monkeypatch.context() as broken:
        refuse_delivery(broken)
        send(client, invoice)
    assert status_of(invoice) == "failed"

    send(client, invoice)

    assert status_of(invoice) == "sent"


@pytest.mark.django_db
def test_refused_request_leaves_the_status_alone(client, smtp):
    invoice = InvoiceFactory(email_status="sent")

    response = send(client, invoice, to="broken")

    assert response.status_code == 400
    assert status_of(invoice) == "sent"


@pytest.mark.django_db
def test_never_attempted_stays_null(client, smtp):
    invoice = InvoiceFactory()
    client.get(f"{URL}/invoice/{invoice.code}/draft")

    assert status_of(invoice) is None
