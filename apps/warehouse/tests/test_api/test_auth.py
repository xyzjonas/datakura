import pytest
from django.test import Client

from apps.warehouse.models.printer import Printer
from apps.warehouse.models.printer import UserAppSettings


def test_whoami_includes_default_printers(db, user) -> None:
    printer = Printer.objects.create(code="ZEBRA-DEFAULT", description="Default Zebra")
    UserAppSettings.objects.create(user=user, default_barcode_printer=printer)

    client = Client()
    client.force_login(user)

    response = client.get("/api/v1/auth/whoami")

    assert response.status_code == 200
    assert response.json()["data"]["default_document_printer"] is None
    assert response.json()["data"]["default_barcode_printer"] == {
        "code": "ZEBRA-DEFAULT",
        "description": "Default Zebra",
        "dpi": None,
        "ip": None,
        "port": 9100,
        "printer_type": "zebra",
        "protocol": "raw",
        "queue": "",
        "defaults": {
            "copies": None,
            "label_width": None,
            "label_length": None,
            "barcode_height": None,
            "module_width": None,
            "duplex": None,
            "pjl": None,
        },
        "status": "unknown",
        "status_checked_at": None,
        "status_error": "",
        "created": printer.created.replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "changed": printer.changed.replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
    }


def test_set_default_printer_assigns_and_clears_printer(db, user) -> None:
    printer = Printer.objects.create(code="PACK-01", description="Packing")
    client = Client()
    client.force_login(user)

    assign_response = client.post(
        "/api/v1/auth/default-printer",
        data={"printer_code": printer.code},
        content_type="application/json",
    )

    assert assign_response.status_code == 200
    user.warehouse_app_settings.refresh_from_db()
    assert user.warehouse_app_settings.default_barcode_printer == printer

    clear_response = client.post(
        "/api/v1/auth/default-printer",
        data={"printer_code": None},
        content_type="application/json",
    )

    assert clear_response.status_code == 200
    user.warehouse_app_settings.refresh_from_db()
    assert user.warehouse_app_settings.default_barcode_printer is None


def test_set_default_document_printer_is_separate_from_barcode_one(db, user) -> None:
    barcode = Printer.objects.create(code="LBL", printer_type="zebra")
    document = Printer.objects.create(code="OFFICE", printer_type="document")
    client = Client()
    client.force_login(user)

    for printer, kind in ((barcode, "zebra"), (document, "document")):
        res = client.post(
            "/api/v1/auth/default-printer",
            data={"printer_code": printer.code, "printer_type": kind},
            content_type="application/json",
        )
        assert res.status_code == 200, res.content

    app_settings = user.warehouse_app_settings
    assert app_settings.default_barcode_printer == barcode
    assert app_settings.default_document_printer == document


def test_set_default_printer_of_wrong_type_rejected(db, user) -> None:
    document = Printer.objects.create(code="OFFICE", printer_type="document")
    client = Client()
    client.force_login(user)

    res = client.post(
        "/api/v1/auth/default-printer",
        data={"printer_code": document.code, "printer_type": "zebra"},
        content_type="application/json",
    )

    assert res.status_code == 400


def test_set_default_printer_unknown_code_404(db, user) -> None:
    client = Client()
    client.force_login(user)

    res = client.post(
        "/api/v1/auth/default-printer",
        data={"printer_code": "NOPE"},
        content_type="application/json",
    )

    assert res.status_code == 404


CSRF_URL = "/api/v1/auth/csrf"
LOGOUT_URL = "/api/v1/auth/logout"  # session-authenticated => ninja enforces CSRF here


def _logout(client: Client, token: str | None):
    headers = {"X-CSRFToken": token} if token is not None else None
    return client.post(LOGOUT_URL, content_type="application/json", headers=headers)


def test_csrf_endpoint_is_public_and_sets_cookie(db) -> None:
    client = Client(enforce_csrf_checks=True)

    response = client.get(CSRF_URL)

    assert response.status_code == 200
    assert response.json()["data"]["token"]
    assert "csrftoken" in response.cookies


def test_csrf_token_is_accepted_on_session_endpoint(db, user) -> None:
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(CSRF_URL).json()["data"]["token"]

    assert _logout(client, token).status_code == 200


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_session_endpoint_rejects_missing_or_wrong_csrf_token(db, user, token) -> None:
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get(CSRF_URL)  # cookie present, header missing/wrong

    assert _logout(client, token).status_code == 403
