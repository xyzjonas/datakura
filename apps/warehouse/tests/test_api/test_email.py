import smtplib
import uuid
from typing import cast

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.mail.backends import locmem
from django.test import Client

from apps.warehouse.core.exceptions import EmailSendError
from apps.warehouse.core.services import email as email_module
from apps.warehouse.core.services.email import EmailAttachment, email_service
from apps.warehouse.models.settings import EmailSettings
from apps.warehouse.tests.factories.settings import EmailSettingsFactory
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/email-settings"


@pytest.fixture
def client(celery_inline) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


def send_data(**overrides) -> dict:
    return {
        "to": ["a@example.com", "b@example.com"],
        "subject": "Hello",
        "body": "Body text",
        **overrides,
    }


def pdf(name: str = "offer.pdf", content: bytes = b"%PDF-1.4 x") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def staged_files(tmp_path) -> list:
    return [p for p in (tmp_path / "email").rglob("*") if p.is_file()]


# ------------------------------------------------------------------ settings API


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "put"])
def test_settings_require_superuser(method, celery_inline):
    anonymous = Client()
    normal = Client()
    normal.force_login(cast(User, UserFactory()))

    assert getattr(anonymous, method)(URL).status_code == 401
    assert getattr(normal, method)(URL).status_code == 403


@pytest.mark.django_db
def test_get_defaults_not_configured(client):
    data = client.get(URL).json()["data"]

    assert data["is_configured"] is False
    assert data["port"] == 587
    assert data["security"] == "starttls"
    assert data["has_password"] is False


@pytest.mark.django_db
def test_get_never_exposes_password(client):
    EmailSettingsFactory(password="top-secret")

    response = client.get(URL)

    data = response.json()["data"]
    assert data["has_password"] is True
    assert data["is_configured"] is True
    assert "top-secret" not in response.content.decode()
    assert "password" not in data


@pytest.mark.django_db
def test_update_stores_values(client):
    response = client.put(
        URL,
        {
            "host": " smtp.example.com ",
            "port": 465,
            "username": "me",
            "password": "pw",
            "security": "ssl",
            "from_email": "me@example.com",
            "from_name": "Me",
        },
        content_type="application/json",
    )

    assert response.status_code == 200
    stored = EmailSettings.load()
    assert (stored.host, stored.port, stored.security) == (
        "smtp.example.com",
        465,
        "ssl",
    )
    assert stored.password == "pw"
    assert response.json()["data"]["is_configured"] is True


@pytest.mark.django_db
def test_update_without_password_keeps_it_and_empty_removes_it(client):
    EmailSettingsFactory(password="keep-me")

    client.put(URL, {"host": "other.example.com"}, content_type="application/json")
    assert EmailSettings.load().password == "keep-me"
    assert EmailSettings.load().host == "other.example.com"

    client.put(URL, {"password": ""}, content_type="application/json")
    assert EmailSettings.load().password == ""


@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [
        {"port": 0},
        {"port": 65536},
        {"timeout": 0},
        {"timeout": 301},
        {"security": "carrier-pigeon"},
    ],
)
def test_update_rejects_out_of_range(client, body):
    response = client.put(URL, body, content_type="application/json")

    assert response.status_code == 422


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["from_email", "reply_to"])
def test_update_rejects_invalid_address(client, field):
    response = client.put(URL, {field: "not-an-email"}, content_type="application/json")

    assert response.status_code == 400
    assert EmailSettings.load().from_email == ""


# ------------------------------------------------------------ connection test


@pytest.mark.django_db
def test_connection_requires_configuration(client):
    response = client.post(f"{URL}/test-connection")

    assert response.status_code == 400
    assert response.json()["error"]["error_code"] == "EMAIL_0001"


@pytest.mark.django_db
def test_connection_ok(client):
    EmailSettingsFactory()

    response = client.post(f"{URL}/test-connection")

    assert response.status_code == 200
    assert response.json()["success"] is True


@pytest.mark.django_db
def test_connection_failure_is_reported(client, monkeypatch):
    EmailSettingsFactory()

    def refuse(self):
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(locmem.EmailBackend, "open", refuse, raising=False)

    response = client.post(f"{URL}/test-connection")

    assert response.status_code == 502
    body = response.json()
    assert body["error"]["error_code"] == "EMAIL_0002"
    assert "bad credentials" in body["error"]["exception"]


@pytest.mark.django_db
def test_connection_uses_saved_settings(client, monkeypatch):
    EmailSettingsFactory(host="mx.example.com", port=465, security="ssl", timeout=7)
    seen: dict = {}
    original = email_module.get_connection

    def spy(**kwargs):
        seen.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(email_module, "get_connection", spy)

    client.post(f"{URL}/test-connection")

    assert seen == {
        "host": "mx.example.com",
        "port": 465,
        "username": "mailer",
        "password": "secret",
        "use_tls": False,
        "use_ssl": True,
        "timeout": 7,
    }


# --------------------------------------------------------------------- sending


@pytest.mark.django_db
@pytest.mark.parametrize("execution", ["queue", "in_process"])
def test_send_delivers_with_attachment(client, tmp_path, execution):
    EmailSettingsFactory(reply_to="reply@example.com")

    response = client.post(
        f"{URL}/test-send", {**send_data(execution=execution), "files": pdf()}
    )

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["execution"] == execution
    assert (data["job_id"] is not None) == (execution == "queue")
    [message] = mail.outbox
    assert message.subject == "Hello"
    assert message.body == "Body text"
    assert message.to == ["a@example.com", "b@example.com"]
    assert message.from_email == "Datakura <datakura@example.com>"
    assert message.reply_to == ["reply@example.com"]
    assert message.attachments[0][0] == "offer.pdf"
    assert message.attachments[0][1] == b"%PDF-1.4 x"
    assert message.attachments[0][2] == "application/pdf"
    assert staged_files(tmp_path) == []


@pytest.mark.django_db
def test_send_defaults_to_queue(client):
    EmailSettingsFactory()

    data = client.post(f"{URL}/test-send", send_data()).json()["data"]

    assert data["execution"] == "queue"
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_send_without_attachment(client):
    EmailSettingsFactory()

    client.post(f"{URL}/test-send", send_data(execution="in_process"))

    assert mail.outbox[0].attachments == []


@pytest.mark.django_db
@pytest.mark.parametrize("execution", ["queue", "in_process"])
def test_send_requires_configuration(client, execution):
    response = client.post(f"{URL}/test-send", send_data(execution=execution))

    assert response.status_code == 400
    assert response.json()["error"]["error_code"] == "EMAIL_0001"
    assert mail.outbox == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"to": ["not-an-email"]},
        {"to": ["ok@example.com", "broken"]},
        {"to": [" "]},
    ],
)
def test_send_rejects_bad_recipients(client, overrides):
    EmailSettingsFactory()

    response = client.post(f"{URL}/test-send", send_data(**overrides))

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_send_rejects_unknown_execution(client):
    EmailSettingsFactory()

    response = client.post(f"{URL}/test-send", send_data(execution="pigeon"))

    assert response.status_code == 422


@pytest.mark.django_db
def test_send_rejects_oversized_attachments(client, monkeypatch, tmp_path):
    EmailSettingsFactory()
    monkeypatch.setattr(email_module, "MAX_ATTACHMENTS_BYTES", 10)

    response = client.post(
        f"{URL}/test-send", {**send_data(), "files": pdf(content=b"x" * 11)}
    )

    assert response.status_code == 400
    assert mail.outbox == []
    assert staged_files(tmp_path) == []


@pytest.mark.django_db
def test_send_requires_superuser(celery_inline):
    EmailSettingsFactory()
    normal = Client()
    normal.force_login(cast(User, UserFactory()))

    assert normal.post(f"{URL}/test-send", send_data()).status_code == 403
    assert Client().post(f"{URL}/test-send", send_data()).status_code == 401
    assert mail.outbox == []


@pytest.mark.django_db
def test_in_process_failure_is_reported(client, monkeypatch):
    EmailSettingsFactory()

    def refuse(self, messages):
        raise smtplib.SMTPRecipientsRefused({})

    monkeypatch.setattr(locmem.EmailBackend, "send_messages", refuse)

    response = client.post(f"{URL}/test-send", send_data(execution="in_process"))

    assert response.status_code == 502
    assert response.json()["error"]["error_code"] == "EMAIL_0002"


# ------------------------------------------------------------------------ jobs


@pytest.mark.django_db
def test_job_status_succeeded(client):
    EmailSettingsFactory()
    job_id = client.post(f"{URL}/test-send", send_data()).json()["data"]["job_id"]

    status = client.get(f"{URL}/jobs/{job_id}").json()["data"]

    assert status == {"job_id": job_id, "state": "succeeded", "error": None}


@pytest.mark.django_db
def test_job_status_failed_delivery_cleans_staged_files(client, monkeypatch, tmp_path):
    EmailSettingsFactory()
    monkeypatch.setattr(
        locmem.EmailBackend,
        "send_messages",
        lambda self, messages: (_ for _ in ()).throw(
            smtplib.SMTPServerDisconnected("gone")
        ),
    )

    job_id = client.post(f"{URL}/test-send", {**send_data(), "files": pdf()}).json()[
        "data"
    ]["job_id"]

    status = client.get(f"{URL}/jobs/{job_id}").json()["data"]
    assert status["state"] == "failed"
    assert "gone" in status["error"]
    assert staged_files(tmp_path) == []


@pytest.mark.django_db
def test_job_status_unknown_job_is_pending(client):
    status = client.get(f"{URL}/jobs/{uuid.uuid4()}").json()["data"]

    assert status["state"] == "pending"


@pytest.mark.django_db
def test_job_status_bad_id_is_404(client):
    assert client.get(f"{URL}/jobs/nope").status_code == 404


# --------------------------------------------------------------------- service


@pytest.mark.django_db
def test_service_send_in_process_with_attachments(settings):
    EmailSettingsFactory(from_name="")

    result = email_service.send(
        ["a@example.com"],
        "Offer",
        "see attached",
        attachments=[
            EmailAttachment("a.pdf", b"1"),
            EmailAttachment("b.bin", b"2", "application/x-custom"),
        ],
        execution="in_process",
    )

    assert result.job_id is None
    [message] = mail.outbox
    assert message.from_email == "datakura@example.com"
    assert [(a[0], a[2]) for a in message.attachments] == [
        ("a.pdf", "application/pdf"),
        ("b.bin", "application/x-custom"),
    ]


@pytest.mark.django_db
def test_service_failure_raises_send_error(monkeypatch):
    EmailSettingsFactory()
    monkeypatch.setattr(
        locmem.EmailBackend,
        "send_messages",
        lambda self, messages: (_ for _ in ()).throw(OSError("network down")),
    )

    with pytest.raises(EmailSendError, match="network down"):
        email_service.send(["a@example.com"], "x", execution="in_process")
