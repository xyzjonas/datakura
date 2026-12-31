import os
import time
import uuid
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.conf import settings
from django.test import Client

from apps.warehouse.core.services.pdf import PdfRenderError, print_html_to_pdf
from apps.warehouse.core.services.pdf_jobs import PDF_DIR, pdf_job_service
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import InvoiceFactory, InvoiceItemFactory
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/pdf-jobs"
RENDER = "apps.warehouse.core.services.document_templates.DocumentTemplateService.render_record_pdf"
FAKE_PDF = b"%PDF-1.7 fake"


@pytest.fixture
def admin(db, celery_inline) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


@pytest.fixture
def invoice_code(db) -> str:
    invoice = InvoiceFactory.it(customer=CustomerFactory(), currency="CZK")
    InvoiceItemFactory.it(invoice=invoice)
    return invoice.code


def _start(client: Client, body: dict):
    return client.post(URL, data=body, content_type="application/json")


def test_requires_authentication(celery_inline):
    anonymous = Client()

    assert _start(anonymous, {"kind": "invoice", "record_code": "X"}).status_code == 401
    assert anonymous.get(f"{URL}/{uuid.uuid4()}").status_code == 401


def test_regular_user_may_not_render_invoices(db, celery_inline, invoice_code):
    client = Client()
    client.force_login(cast(User, UserFactory()))

    response = _start(client, {"kind": "invoice", "record_code": invoice_code})

    assert response.status_code == 403


def test_succeeded_job_serves_pdf_from_media(admin, invoice_code):
    with patch(RENDER, return_value=FAKE_PDF):
        started = _start(admin, {"kind": "invoice", "record_code": invoice_code})
    assert started.status_code == 202
    job_id = started.json()["data"]["job_id"]

    data = admin.get(f"{URL}/{job_id}").json()["data"]

    assert data["state"] == "succeeded"
    assert data["url"].startswith(f"{settings.MEDIA_URL}{PDF_DIR}/")
    assert data["filename"].endswith(".pdf")
    stored = Path(settings.MEDIA_ROOT) / data["url"].removeprefix(settings.MEDIA_URL)
    assert stored.read_bytes() == FAKE_PDF


def test_render_error_marks_job_failed(admin, invoice_code):
    with patch(RENDER, side_effect=PdfRenderError("boom")):
        started = _start(admin, {"kind": "invoice", "record_code": invoice_code})
    job_id = started.json()["data"]["job_id"]

    data = admin.get(f"{URL}/{job_id}").json()["data"]

    assert data["state"] == "failed"
    assert "boom" in data["error"]
    assert data["url"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "invoice", "record_code": "NOPE"},
        {"kind": "inbound_order", "record_code": "NOPE"},
        {"kind": "document_template", "target": "offer", "record_code": "NOPE"},
    ],
)
def test_unknown_record_is_404(admin, body):
    assert _start(admin, body).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "document_template", "record_code": "X"},
        {"kind": "gate_email", "record_code": "X"},
        {"kind": "credit_note", "record_code": "X"},
    ],
)
def test_missing_kind_parameter_is_400(admin, body):
    assert _start(admin, body).status_code == 400


def test_unknown_kind_is_rejected(admin):
    assert _start(admin, {"kind": "nope", "record_code": "X"}).status_code == 422


@pytest.mark.parametrize("job_id", ["not-a-uuid", "123"])
def test_malformed_job_id_is_404(admin, job_id):
    assert admin.get(f"{URL}/{job_id}").status_code == 404


def test_unknown_job_id_is_pending(admin):
    response = admin.get(f"{URL}/{uuid.uuid4()}")

    assert response.json()["data"]["state"] == "pending"


# --- cleanup / WeasyPrint wrapper -------------------------------------------------


def test_cleanup_removes_only_old_files(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    folder = tmp_path / PDF_DIR
    folder.mkdir()
    old, fresh = folder / "old.pdf", folder / "fresh.pdf"
    old.write_bytes(FAKE_PDF)
    fresh.write_bytes(FAKE_PDF)
    past = time.time() - 48 * 3600
    os.utime(old, (past, past))

    assert pdf_job_service.cleanup() == 1
    assert not old.exists()
    assert fresh.exists()


def test_cleanup_without_folder_is_noop(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "missing"

    assert pdf_job_service.cleanup() == 0


@pytest.mark.parametrize("output", [None, b"", b"<html>not a pdf"])
def test_empty_or_invalid_weasyprint_output_is_an_error(output):
    with patch("weasyprint.HTML") as html:
        html.return_value.write_pdf.return_value = output
        with pytest.raises(PdfRenderError):
            print_html_to_pdf("<p>x</p>", "test")


def test_weasyprint_exception_is_wrapped():
    with patch("weasyprint.HTML", side_effect=RuntimeError("layout loop")):
        with pytest.raises(PdfRenderError, match="layout loop"):
            print_html_to_pdf("<p>x</p>", "test")
