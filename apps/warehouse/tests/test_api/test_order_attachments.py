import pytest
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.core.services import order_attachments
from apps.warehouse.models.attachments import OrderAttachment, OrderAttachmentType
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InvoiceFactory,
    OrderAttachmentFactory,
    OutboundOrderFactory,
)

KINDS = [
    ("inbound", "/orders", InboundOrderFactory),
    ("outbound", "/orders-outgoing", OutboundOrderFactory),
    ("manufacturing", "/manufacturing-orders", ManufacturingOrderFactory),
]
INBOUND = "/orders"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = "/media/"


def _upload(client, code, name="a.png", data=b"img", prefix=INBOUND):
    return client.post(
        f"{prefix}/{code}/attachments",
        FILES={"file": SimpleUploadedFile(name, data)},
    )


@pytest.mark.parametrize("kind,prefix,factory", KINDS)
def test_upload_list_delete(db, kind, prefix, factory) -> None:
    client = TestClient(api)
    order = factory.it()

    first = _upload(client, order.code, "a.png", prefix=prefix)
    second = _upload(client, order.code, "b.docx", b"doc", prefix=prefix)
    same = _upload(client, order.code, "a.png", prefix=prefix)

    assert first.status_code == second.status_code == same.status_code == 200
    data = first.json()["data"]
    assert data["name"] == "a.png" and data["size"] == 3 and data["type"] == "other"
    assert data["url"].startswith(f"/media/orders/{kind}/{order.code}/")
    # same filename twice -> two distinct files
    assert same.json()["data"]["url"] != data["url"]

    listed = client.get(f"{prefix}/{order.code}/attachments").json()["data"]
    assert [a["name"] for a in listed] == ["a.png", "b.docx", "a.png"]

    res = client.delete(f"{prefix}/{order.code}/attachments/{data['id']}")
    assert res.status_code == 200
    assert OrderAttachment.objects.count() == 2
    assert len(client.get(f"{prefix}/{order.code}/attachments").json()["data"]) == 2
    assert AuditLog.objects.count() == 4  # 3 added + 1 deleted


@pytest.mark.parametrize("kind,prefix,factory", KINDS)
def test_missing_order_is_404(db, kind, prefix, factory) -> None:
    client = TestClient(api)

    assert client.get(f"{prefix}/NOPE/attachments").status_code == 404
    assert _upload(client, "NOPE", prefix=prefix).status_code == 404
    assert client.delete(f"{prefix}/NOPE/attachments/1").status_code == 404


@pytest.mark.parametrize(
    "data,message",
    [(b"", "empty")],
)
def test_empty_file_rejected(db, data, message) -> None:
    client = TestClient(api)
    order = InboundOrderFactory.it()

    res = _upload(client, order.code, data=data)

    assert res.status_code == 400
    assert OrderAttachment.objects.count() == 0


def test_missing_file_rejected(db) -> None:
    client = TestClient(api)
    order = InboundOrderFactory.it()

    assert client.post(f"{INBOUND}/{order.code}/attachments").status_code == 422


def test_oversized_file_rejected(db, monkeypatch) -> None:
    monkeypatch.setattr(order_attachments, "MAX_ATTACHMENT_SIZE", 2)
    client = TestClient(api)
    order = InboundOrderFactory.it()

    assert _upload(client, order.code, data=b"abc").status_code == 400
    assert _upload(client, order.code, data=b"ab").status_code == 200


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("..\\..\\evil.exe", "evil.exe"),
        ("my file (1).pdf", "my_file_1.pdf"),
    ],
)
def test_clean_name(raw, expected) -> None:
    assert order_attachments.OrderAttachmentsService.clean_name(raw) == expected


def test_delete_foreign_attachment_is_404(db) -> None:
    client = TestClient(api)
    order = InboundOrderFactory.it()
    foreign = OrderAttachmentFactory.it()

    res = client.delete(f"{INBOUND}/{order.code}/attachments/{foreign.pk}")

    assert res.status_code == 404
    assert OrderAttachment.objects.filter(pk=foreign.pk).exists()


def test_check_constraint_requires_exactly_one_order(db) -> None:
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderAttachment.objects.create(name="x", file="x.pdf")
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderAttachment.objects.create(
            name="x",
            file="x.pdf",
            inbound_order=InboundOrderFactory.it(),
            outbound_order=OutboundOrderFactory.it(),
        )


def test_invoice_upload_creates_invoice_attachment(db) -> None:
    from apps.warehouse.tests.factories.customer import CustomerFactory

    CustomerFactory(is_self=True)
    client = TestClient(api)
    order = InboundOrderFactory.it()
    body = {
        "code": "INV-ATT-1",
        "issued_date": "2026-04-01",
        "due_date": "2026-04-15",
        "payment_method_name": "Bank transfer",
        "taxable_supply_date": "2026-04-01",
        "currency": "CZK",
    }

    for name in ("one.pdf", "two.pdf"):
        res = client.post(
            f"{INBOUND}/{order.code}/invoice",
            data=body,
            FILES={"invoice_file": SimpleUploadedFile(name, b"%PDF-1.4 x")},
        )
        assert res.status_code == 200

    attachments = OrderAttachment.objects.filter(inbound_order=order)
    assert [(a.type, a.name) for a in attachments] == [
        (OrderAttachmentType.INVOICE, "two.pdf")
    ]


def test_media_serving_is_hardened(db, settings) -> None:
    from django.contrib.auth.models import User
    from django.test import Client
    from typing import cast

    from apps.warehouse.tests.factories.user import UserFactory

    settings.DEBUG = False
    (settings.MEDIA_ROOT / "orders/inbound/X").mkdir(parents=True)
    (settings.MEDIA_ROOT / "orders/inbound/X/a.html").write_bytes(b"<script>")
    (settings.MEDIA_ROOT / "orders/inbound/X/a.pdf").write_bytes(b"pdf")
    client = Client()
    client.force_login(cast(User, UserFactory()))

    html = client.get("/media/orders/inbound/X/a.html")
    pdf = client.get("/media/orders/inbound/X/a.pdf")

    assert html["Content-Disposition"] == "attachment"
    assert html["X-Content-Type-Options"] == "nosniff"
    assert (
        not pdf.has_header("Content-Disposition")
        or "attachment" not in pdf["Content-Disposition"].split(";")[0]
    )


def test_delete_keeps_file_still_used_by_invoice(db, settings) -> None:
    invoice = InvoiceFactory.it(code="INV-SHARED")
    invoice.document.save("legacy.pdf", SimpleUploadedFile("legacy.pdf", b"%PDF"))
    order = InboundOrderFactory.it(invoice=invoice)
    attachment = OrderAttachmentFactory.it(
        inbound_order=order,
        type=OrderAttachmentType.INVOICE,
        file=invoice.document.name,
    )
    client = TestClient(api)

    with TestCase.captureOnCommitCallbacks(execute=True):
        res = client.delete(f"{INBOUND}/{order.code}/attachments/{attachment.pk}")

    assert res.status_code == 200
    assert (settings.MEDIA_ROOT / invoice.document.name).exists()
