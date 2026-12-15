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
from apps.warehouse.models.settings import EmailAccount, EmailTemplate
from apps.warehouse.tests.factories.settings import (
    EmailAccountFactory,
    EmailTemplateFactory,
)
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/email-accounts"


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


# ----------------------------------------------------------------- accounts API


def body_of(**overrides) -> dict:
    return {
        "name": "Main",
        "host": "smtp.example.com",
        "from_email": "me@example.com",
        **overrides,
    }


def post(client, data: dict):
    return client.post(URL, data, content_type="application/json")


def put(client, account_id: int, data: dict):
    return client.put(f"{URL}/{account_id}", data, content_type="application/json")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "method, path",
    [
        ("get", ""),
        ("post", ""),
        ("put", "/1"),
        ("delete", "/1"),
        ("post", "/1/test-connection"),
    ],
)
def test_accounts_require_superuser(method, path, celery_inline):
    anonymous = Client()
    normal = Client()
    normal.force_login(cast(User, UserFactory()))

    assert getattr(anonymous, method)(URL + path).status_code == 401
    assert getattr(normal, method)(URL + path).status_code == 403


@pytest.mark.django_db
def test_options_for_any_signed_in_user_without_secrets(celery_inline):
    EmailAccountFactory(name="A", default=True, password="top-secret")
    EmailAccountFactory(name="B", host="")
    normal = Client()
    normal.force_login(cast(User, UserFactory()))

    response = normal.get(f"{URL}/options")

    assert response.status_code == 200
    assert "top-secret" not in response.content.decode()
    data = response.json()["data"]
    assert [(o["name"], o["is_default"], o["is_configured"]) for o in data] == [
        ("A", True, True),
        ("B", False, False),
    ]
    assert not {"host", "password", "username"} & set(data[0])
    assert Client().get(f"{URL}/options").status_code == 401


@pytest.mark.django_db
def test_list_empty(client):
    assert client.get(URL).json()["data"] == []


@pytest.mark.django_db
def test_list_never_exposes_password(client):
    EmailAccountFactory(password="top-secret", default=True)

    response = client.get(URL)

    data = response.json()["data"][0]
    assert data["has_password"] is True
    assert data["is_configured"] is True
    assert "top-secret" not in response.content.decode()
    assert "password" not in data


@pytest.mark.django_db
def test_create_stores_values_and_first_becomes_default(client):
    response = post(
        client,
        body_of(
            host=" smtp.example.com ",
            port=465,
            username="me",
            password="pw",
            security="ssl",
            from_name="Me",
        ),
    )

    assert response.status_code == 200
    stored = EmailAccount.objects.get()
    assert (stored.host, stored.port, stored.security) == (
        "smtp.example.com",
        465,
        "ssl",
    )
    assert stored.password == "pw"
    assert stored.is_default is True
    assert response.json()["data"]["is_configured"] is True


@pytest.mark.django_db
def test_create_default_takes_over_the_default(client):
    first = EmailAccountFactory(default=True)

    response = post(client, body_of(is_default=True))

    assert response.status_code == 200
    first.refresh_from_db()
    assert first.is_default is False
    assert EmailAccount.objects.get(is_default=True).name == "Main"


@pytest.mark.django_db
def test_create_second_is_not_default(client):
    EmailAccountFactory(default=True)

    post(client, body_of())

    assert EmailAccount.objects.filter(is_default=True).count() == 1
    assert EmailAccount.objects.get(name="Main").is_default is False


@pytest.mark.django_db
def test_create_rejects_duplicate_name(client):
    EmailAccountFactory(name="Main", default=True)

    response = post(client, body_of())

    assert response.status_code == 400
    assert EmailAccount.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"port": 0},
        {"port": 65536},
        {"timeout": 0},
        {"timeout": 301},
        {"security": "carrier-pigeon"},
    ],
)
def test_create_rejects_invalid_values(client, overrides):
    response = post(client, body_of(**overrides))

    assert response.status_code == 422
    assert not EmailAccount.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["from_email", "reply_to"])
def test_create_rejects_invalid_address(client, field):
    response = post(client, body_of(**{field: "not-an-email"}))

    assert response.status_code == 400
    assert not EmailAccount.objects.exists()


@pytest.mark.django_db
def test_update_without_password_keeps_it_and_empty_removes_it(client):
    account = EmailAccountFactory(password="keep-me", default=True)

    put(client, account.pk, {"host": "other.example.com"})
    account.refresh_from_db()
    assert (account.password, account.host) == ("keep-me", "other.example.com")

    put(client, account.pk, {"password": ""})
    account.refresh_from_db()
    assert account.password == ""


@pytest.mark.django_db
def test_update_rejects_invalid_address_and_duplicate_name(client):
    EmailAccountFactory(name="Taken", default=True)
    other = EmailAccountFactory(name="Other")

    assert put(client, other.pk, {"from_email": "nope"}).status_code == 400
    assert put(client, other.pk, {"name": "Taken"}).status_code == 400
    assert put(client, other.pk, {"name": "Other"}).status_code == 200


@pytest.mark.django_db
def test_update_switches_default(client):
    first = EmailAccountFactory(default=True)
    second = EmailAccountFactory()

    response = put(client, second.pk, {"is_default": True})

    assert response.status_code == 200
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.is_default, second.is_default) == (False, True)


@pytest.mark.django_db
def test_update_cannot_unset_the_default(client):
    account = EmailAccountFactory(default=True)

    response = put(client, account.pk, {"is_default": False})

    assert response.status_code == 400
    account.refresh_from_db()
    assert account.is_default is True


@pytest.mark.django_db
def test_update_unknown_account_is_404(client):
    assert put(client, 999, {"host": "x"}).status_code == 404


@pytest.mark.django_db
def test_delete_account_templates_fall_back_to_default(client):
    EmailAccountFactory(default=True)
    account = EmailAccountFactory()
    template = EmailTemplateFactory(account=account)

    response = client.delete(f"{URL}/{account.pk}")

    assert response.status_code == 200
    assert not EmailAccount.objects.filter(pk=account.pk).exists()
    template.refresh_from_db()
    assert template.account is None


@pytest.mark.django_db
def test_delete_default_refused_while_others_exist(client):
    default = EmailAccountFactory(default=True)
    EmailAccountFactory()

    response = client.delete(f"{URL}/{default.pk}")

    assert response.status_code == 400
    assert EmailAccount.objects.filter(pk=default.pk).exists()


@pytest.mark.django_db
def test_delete_last_account_refused_while_a_template_uses_it(client):
    only = EmailAccountFactory(default=True)
    template = EmailTemplateFactory(account=only)

    assert client.delete(f"{URL}/{only.pk}").status_code == 400

    template.delete()
    assert client.delete(f"{URL}/{only.pk}").status_code == 200
    assert not EmailAccount.objects.exists()


@pytest.mark.django_db
def test_delete_unknown_account_is_404(client):
    assert client.delete(f"{URL}/999").status_code == 404


# ------------------------------------------------------------ connection test


@pytest.mark.django_db
def test_connection_requires_configuration(client):
    account = EmailAccountFactory(host="", default=True)

    response = client.post(f"{URL}/{account.pk}/test-connection")

    assert response.status_code == 400
    assert response.json()["error"]["error_code"] == "EMAIL_0001"


@pytest.mark.django_db
def test_connection_unknown_account_is_404(client):
    assert client.post(f"{URL}/999/test-connection").status_code == 404


@pytest.mark.django_db
def test_connection_ok(client):
    account = EmailAccountFactory(default=True)

    response = client.post(f"{URL}/{account.pk}/test-connection")

    assert response.status_code == 200
    assert response.json()["success"] is True


@pytest.mark.django_db
def test_connection_failure_is_reported(client, monkeypatch):
    account = EmailAccountFactory(default=True)

    def refuse(self):
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(locmem.EmailBackend, "open", refuse, raising=False)

    response = client.post(f"{URL}/{account.pk}/test-connection")

    assert response.status_code == 502
    body = response.json()
    assert body["error"]["error_code"] == "EMAIL_0002"
    assert "bad credentials" in body["error"]["exception"]


@pytest.mark.django_db
def test_connection_uses_credentials_of_the_account(client, monkeypatch):
    EmailAccountFactory(host="other.example.com", default=True)
    account = EmailAccountFactory(
        host="mx.example.com", port=465, security="ssl", timeout=7
    )
    seen: dict = {}
    original = email_module.get_connection

    def spy(**kwargs):
        seen.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(email_module, "get_connection", spy)

    client.post(f"{URL}/{account.pk}/test-connection")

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
    EmailAccountFactory(default=True, reply_to="reply@example.com")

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
    EmailAccountFactory(default=True)

    data = client.post(f"{URL}/test-send", send_data()).json()["data"]

    assert data["execution"] == "queue"
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_send_without_attachment(client):
    EmailAccountFactory(default=True)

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
    EmailAccountFactory(default=True)

    response = client.post(f"{URL}/test-send", send_data(**overrides))

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_send_rejects_unknown_execution(client):
    EmailAccountFactory(default=True)

    response = client.post(f"{URL}/test-send", send_data(execution="pigeon"))

    assert response.status_code == 422


@pytest.mark.django_db
def test_send_rejects_oversized_attachments(client, monkeypatch, tmp_path):
    EmailAccountFactory(default=True)
    monkeypatch.setattr(email_module, "MAX_ATTACHMENTS_BYTES", 10)

    response = client.post(
        f"{URL}/test-send", {**send_data(), "files": pdf(content=b"x" * 11)}
    )

    assert response.status_code == 400
    assert mail.outbox == []
    assert staged_files(tmp_path) == []


@pytest.mark.django_db
def test_send_requires_superuser(celery_inline):
    EmailAccountFactory(default=True)
    normal = Client()
    normal.force_login(cast(User, UserFactory()))

    assert normal.post(f"{URL}/test-send", send_data()).status_code == 403
    assert Client().post(f"{URL}/test-send", send_data()).status_code == 401
    assert mail.outbox == []


@pytest.mark.django_db
def test_in_process_failure_is_reported(client, monkeypatch):
    EmailAccountFactory(default=True)

    def refuse(self, messages):
        raise smtplib.SMTPRecipientsRefused({})

    monkeypatch.setattr(locmem.EmailBackend, "send_messages", refuse)

    response = client.post(f"{URL}/test-send", send_data(execution="in_process"))

    assert response.status_code == 502
    assert response.json()["error"]["error_code"] == "EMAIL_0002"


# ------------------------------------------------------------------------ jobs


@pytest.mark.django_db
def test_job_status_succeeded(client):
    EmailAccountFactory(default=True)
    job_id = client.post(f"{URL}/test-send", send_data()).json()["data"]["job_id"]

    status = client.get(f"{URL}/jobs/{job_id}").json()["data"]

    assert status == {"job_id": job_id, "state": "succeeded", "error": None}


@pytest.mark.django_db
def test_job_status_failed_delivery_cleans_staged_files(client, monkeypatch, tmp_path):
    EmailAccountFactory(default=True)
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
    EmailAccountFactory(default=True, from_name="")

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
    EmailAccountFactory(default=True)
    monkeypatch.setattr(
        locmem.EmailBackend,
        "send_messages",
        lambda self, messages: (_ for _ in ()).throw(OSError("network down")),
    )

    with pytest.raises(EmailSendError, match="network down"):
        email_service.send(["a@example.com"], "x", execution="in_process")


@pytest.mark.django_db
def test_test_send_uses_the_chosen_account(client):
    EmailAccountFactory(default=True, from_email="default@example.com")
    other = EmailAccountFactory(from_email="other@example.com", from_name="")

    client.post(
        f"{URL}/test-send", send_data(execution="in_process", account_id=other.pk)
    )

    assert mail.outbox[0].from_email == "other@example.com"


@pytest.mark.django_db
def test_test_send_with_unknown_account_is_refused(client):
    EmailAccountFactory(default=True)

    response = client.post(
        f"{URL}/test-send", send_data(execution="in_process", account_id=999)
    )

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_queued_job_reports_failure_when_account_is_gone(tmp_path, settings):
    account = EmailAccountFactory(default=True)
    payload = {
        "to": ["a@example.com"],
        "subject": "S",
        "body": "B",
        "attachments": [],
        "account_id": account.pk,
    }
    account.delete()

    result = email_service.run_queued(payload)

    assert result["status"] == "failed"
    assert "does not exist" in result["error"]
    assert mail.outbox == []


@pytest.mark.django_db
def test_migration_turns_the_singleton_into_the_default_account(transactional_db):
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    executor.migrate([("warehouse", "0141_mfg_item_order_number")])
    apps = executor.loader.project_state(
        [("warehouse", "0141_mfg_item_order_number")]
    ).apps
    settings = apps.get_model("warehouse", "EmailSettings")
    template = apps.get_model("warehouse", "EmailTemplate")
    settings.objects.create(
        pk=1, host="mx", password="pw", from_email="a@x.cz", from_name="A"
    )
    template.objects.create(gate="offer", from_email="sales@x.cz")
    template.objects.create(gate="invoice")

    executor = MigrationExecutor(connection)
    executor.migrate([("warehouse", "0142_email_accounts")])
    try:
        by_gate = {t.gate: t.account for t in EmailTemplate.objects.all()}
        default = EmailAccount.objects.get(is_default=True)
        assert (default.host, default.password, default.from_email) == (
            "mx",
            "pw",
            "a@x.cz",
        )
        assert by_gate["invoice"] is None
        # own sender -> an account with the same server and that sender
        assert by_gate["offer"].from_email == "sales@x.cz"
        assert by_gate["offer"].from_name == "A"
        assert (by_gate["offer"].host, by_gate["offer"].password) == ("mx", "pw")
    finally:
        EmailTemplate.objects.all().delete()
        EmailAccount.objects.all().delete()
