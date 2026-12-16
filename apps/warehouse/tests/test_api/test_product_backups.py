import io
import json
import uuid
from pathlib import Path

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client
from django_celery_beat.models import PeriodicTask
from openpyxl import load_workbook

from apps.warehouse.core.services.product_backup_schedule import (
    PRODUCT_BACKUP_SCHEDULE_NAME,
    PRODUCT_BACKUP_TASK_NAME,
)
from apps.warehouse.core.services.product_backups import BACKUP_DIR
from apps.warehouse.models.backup import BackupStatus, BackupTrigger, ProductBackup
from apps.warehouse.models.product import StockProduct
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.product_backup import ProductBackupFactory

URL = "/api/v1/backups/products"
IMPORT_JOBS = "/api/v1/products/import/jobs"
BACKUP_JOBS = "/api/v1/backups/jobs"


@pytest.fixture
def client(user, celery_inline) -> Client:
    client = Client()
    client.force_login(user)
    return client


def stored_backup(content: bytes = b"x", **kwargs) -> ProductBackup:
    backup = ProductBackupFactory.create(**kwargs)
    default_storage.save(f"{BACKUP_DIR}/{backup.filename}", ContentFile(content))
    return backup


def codes(path: str) -> list[object]:
    with default_storage.open(path, "rb") as f:
        sheet = load_workbook(io.BytesIO(f.read())).worksheets[0]
    return [row[0] for row in list(sheet.iter_rows(values_only=True))[1:]]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", ""),
        ("post", ""),
        ("get", "/schedule"),
        ("put", "/schedule"),
        ("get", "/1/download"),
        ("post", "/1/restore"),
        ("delete", "/1"),
    ],
)
def test_requires_authentication(celery_inline, method, path):
    assert getattr(Client(), method)(f"{URL}{path}").status_code == 401


@pytest.mark.django_db
def test_list_newest_first(client):
    old = ProductBackupFactory.create()
    new = ProductBackupFactory.create(trigger=BackupTrigger.SCHEDULED, count=3)

    data = client.get(URL).json()["data"]

    assert [b["id"] for b in data] == [new.pk, old.pk]
    assert data[0]["trigger"] == "scheduled"
    assert data[0]["count"] == 3


@pytest.mark.django_db
def test_list_empty(client):
    assert client.get(URL).json()["data"] == []


@pytest.mark.django_db
def test_create_backs_up_the_whole_catalog(client):
    StockProductFactory.create(code="A-1")
    StockProductFactory.create(code="B-2")

    response = client.post(URL)

    assert response.status_code == 202
    created = response.json()["data"]
    backup = ProductBackup.objects.get(pk=created["id"])
    # the worker runs inline in tests
    assert backup.status == BackupStatus.SUCCEEDED
    assert backup.trigger == BackupTrigger.MANUAL
    assert backup.count == 2
    assert backup.size > 0
    assert backup.filename.endswith(f"-{backup.pk}.xlsx")
    assert sorted(codes(f"{BACKUP_DIR}/{backup.filename}")) == ["A-1", "B-2"]
    assert default_storage.size(f"{BACKUP_DIR}/{backup.filename}") == backup.size


@pytest.mark.django_db
def test_create_with_empty_catalog(client):
    assert client.post(URL).status_code == 202

    backup = ProductBackup.objects.get()
    assert backup.status == BackupStatus.SUCCEEDED
    assert backup.count == 0
    assert codes(f"{BACKUP_DIR}/{backup.filename}") == []


@pytest.mark.django_db
def test_failed_export_is_recorded_without_orphan_file(client, monkeypatch, tmp_path):
    from apps.warehouse.core.services import product_backups

    def boom(products):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(product_backups.ProductExportService, "build", boom)

    assert client.post(URL).status_code == 202

    backup = ProductBackup.objects.get()
    assert backup.status == BackupStatus.FAILED
    assert "disk on fire" in backup.error
    assert backup.filename == ""
    assert not list((tmp_path / BACKUP_DIR).rglob("*.xlsx"))


@pytest.mark.django_db
def test_download_streams_the_file(client):
    backup = stored_backup(b"xlsx-bytes")

    response = client.get(f"{URL}/{backup.pk}/download")

    assert response.status_code == 200
    assert b"".join(response.streaming_content) == b"xlsx-bytes"
    assert backup.filename in response["Content-Disposition"]
    assert "attachment" in response["Content-Disposition"]


@pytest.mark.django_db
@pytest.mark.parametrize("status", [BackupStatus.RUNNING, BackupStatus.FAILED])
def test_download_of_unfinished_backup_is_404(client, status):
    backup = stored_backup(status=status)

    assert client.get(f"{URL}/{backup.pk}/download").status_code == 404


@pytest.mark.django_db
def test_download_unknown_or_missing_file_is_404(client):
    missing_file = ProductBackupFactory.create()

    assert client.get(f"{URL}/{missing_file.pk}/download").status_code == 404
    assert client.get(f"{URL}/999999/download").status_code == 404


@pytest.mark.django_db
def test_delete_removes_row_and_file(client, tmp_path):
    backup = stored_backup()
    path = Path(tmp_path) / BACKUP_DIR / backup.filename
    assert path.exists()

    response = client.delete(f"{URL}/{backup.pk}")

    assert response.status_code == 200
    assert not ProductBackup.objects.exists()
    assert not path.exists()


@pytest.mark.django_db
def test_delete_tolerates_missing_file(client):
    backup = ProductBackupFactory.create()

    assert client.delete(f"{URL}/{backup.pk}").status_code == 200
    assert not ProductBackup.objects.exists()


@pytest.mark.django_db
def test_delete_unknown_is_404(client):
    assert client.delete(f"{URL}/999999").status_code == 404


@pytest.mark.django_db
def test_restore_imports_backup_after_pre_restore_backup(client):
    StockProductFactory.create(code="KEEP-1", name="Original")
    assert client.post(URL).status_code == 202
    backup = ProductBackup.objects.get()
    StockProductFactory.create(code="NEW-AFTER")
    StockProduct.objects.filter(code="KEEP-1").update(name="Changed")

    response = client.post(f"{URL}/{backup.pk}/restore")

    assert response.status_code == 202
    job_id = response.json()["data"]["job_id"]
    assert str(uuid.UUID(job_id)) == job_id
    status = client.get(f"{IMPORT_JOBS}/{job_id}").json()["data"]
    assert status["state"] == "succeeded"
    # upsert semantics: old row reverted, newer product untouched
    assert StockProduct.objects.get(code="KEEP-1").name == "Original"
    assert StockProduct.objects.filter(code="NEW-AFTER").exists()
    # the safety backup holds the state from before the restore
    pre = ProductBackup.objects.get(trigger=BackupTrigger.PRE_RESTORE)
    assert pre.status == BackupStatus.SUCCEEDED
    assert pre.count == 2
    # the backup itself survives (only its staged copy is consumed)
    assert default_storage.exists(f"{BACKUP_DIR}/{backup.filename}")


@pytest.mark.django_db
@pytest.mark.parametrize("status", [BackupStatus.RUNNING, BackupStatus.FAILED])
def test_restore_rejects_unfinished_backup(client, status):
    backup = stored_backup(status=status)

    assert client.post(f"{URL}/{backup.pk}/restore").status_code == 400
    assert not ProductBackup.objects.filter(trigger=BackupTrigger.PRE_RESTORE).exists()


@pytest.mark.django_db
def test_restore_missing_file_is_404(client):
    backup = ProductBackupFactory.create()

    assert client.post(f"{URL}/{backup.pk}/restore").status_code == 404
    assert client.post(f"{URL}/999999/restore").status_code == 404


@pytest.mark.django_db
def test_restore_of_corrupted_file_is_rejected_up_front(client, tmp_path):
    backup = stored_backup(b"not a workbook")

    response = client.post(f"{URL}/{backup.pk}/restore")

    assert response.status_code == 400
    assert not ProductBackup.objects.filter(trigger=BackupTrigger.PRE_RESTORE).exists()
    assert not list((tmp_path / "data-import").rglob("*.xlsx"))


@pytest.mark.django_db
def test_restore_stops_when_pre_restore_backup_fails(client, monkeypatch, tmp_path):
    StockProductFactory.create(code="P-1", name="Original")
    client.post(URL)
    backup = ProductBackup.objects.get()
    StockProduct.objects.filter(code="P-1").update(name="Changed")

    from apps.warehouse.core.services import product_backups

    def boom(products):
        raise RuntimeError("no space left")

    monkeypatch.setattr(product_backups.ProductExportService, "build", boom)

    job_id = client.post(f"{URL}/{backup.pk}/restore").json()["data"]["job_id"]

    status = client.get(f"{IMPORT_JOBS}/{job_id}").json()["data"]
    assert status["state"] == "failed"
    assert "Pre-restore backup failed" in status["error"]
    assert StockProduct.objects.get(code="P-1").name == "Changed"
    assert not list((tmp_path / "data-import").rglob("*.xlsx"))


DEFAULT_SCHEDULE = {
    "enabled": False,
    "frequency": "daily",
    "weekday": None,
    "day_of_month": None,
    "hour": 2,
    "minute": 0,
    "last_run_at": None,
}


@pytest.mark.django_db
def test_schedule_defaults_to_disabled_without_creating_a_task(client):
    data = client.get(f"{URL}/schedule").json()["data"]

    assert data == DEFAULT_SCHEDULE
    assert not PeriodicTask.objects.filter(name=PRODUCT_BACKUP_SCHEDULE_NAME).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("body", "cron"),
    [
        (
            {"frequency": "daily", "hour": 3, "minute": 30},
            {"day_of_month": "*", "day_of_week": "*"},
        ),
        (
            {"frequency": "weekly", "weekday": 0, "hour": 0, "minute": 0},
            {"day_of_month": "*", "day_of_week": "0"},
        ),
        (
            {"frequency": "weekly", "weekday": 6, "hour": 23, "minute": 59},
            {"day_of_month": "*", "day_of_week": "6"},
        ),
        (
            {"frequency": "monthly", "day_of_month": 1, "hour": 4, "minute": 5},
            {"day_of_month": "1", "day_of_week": "*"},
        ),
        (
            {"frequency": "monthly", "day_of_month": 28, "hour": 4, "minute": 5},
            {"day_of_month": "28", "day_of_week": "*"},
        ),
    ],
)
def test_schedule_put_and_get_roundtrip(client, body, cron):
    response = client.put(
        f"{URL}/schedule",
        json.dumps({"enabled": True, **body}),
        content_type="application/json",
    )

    assert response.status_code == 200
    task = PeriodicTask.objects.get(name=PRODUCT_BACKUP_SCHEDULE_NAME)
    assert task.task == PRODUCT_BACKUP_TASK_NAME
    assert task.enabled is True
    assert task.crontab.hour == str(body["hour"])
    assert task.crontab.minute == str(body["minute"])
    assert {
        "day_of_month": task.crontab.day_of_month,
        "day_of_week": task.crontab.day_of_week,
    } == cron
    data = client.get(f"{URL}/schedule").json()["data"]
    assert data == response.json()["data"]
    assert data["frequency"] == body["frequency"]
    assert data["enabled"] is True
    assert data["hour"] == body["hour"]


@pytest.mark.django_db
def test_schedule_put_is_idempotent_and_can_disable(client):
    for enabled in (True, True, False):
        response = client.put(
            f"{URL}/schedule",
            json.dumps({"enabled": enabled, "frequency": "daily"}),
            content_type="application/json",
        )
        assert response.status_code == 200

    assert PeriodicTask.objects.filter(name=PRODUCT_BACKUP_SCHEDULE_NAME).count() == 1
    assert client.get(f"{URL}/schedule").json()["data"]["enabled"] is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [
        {"frequency": "weekly"},
        {"frequency": "monthly"},
        {"frequency": "weekly", "weekday": 7},
        {"frequency": "weekly", "weekday": -1},
        {"frequency": "monthly", "day_of_month": 0},
        {"frequency": "monthly", "day_of_month": 29},
        {"frequency": "daily", "hour": 24},
        {"frequency": "daily", "minute": 60},
        {"frequency": "yearly"},
    ],
)
def test_schedule_validation(client, body):
    response = client.put(
        f"{URL}/schedule", json.dumps(body), content_type="application/json"
    )

    assert response.status_code == 422
    assert not PeriodicTask.objects.filter(name=PRODUCT_BACKUP_SCHEDULE_NAME).exists()


@pytest.mark.django_db
def test_create_exposes_a_pollable_job(client):
    created = client.post(URL).json()["data"]

    assert str(uuid.UUID(created["job_id"])) == created["job_id"]
    status = client.get(f"{BACKUP_JOBS}/{created['job_id']}").json()["data"]
    assert status["state"] == "succeeded"


@pytest.mark.django_db
def test_restore_is_traceable_via_the_generic_backup_job(client):
    StockProductFactory.create(code="KEEP-1")
    client.post(URL)
    backup = ProductBackup.objects.get()

    job_id = client.post(f"{URL}/{backup.pk}/restore").json()["data"]["job_id"]

    assert client.get(f"{BACKUP_JOBS}/{job_id}").json()["data"]["state"] == "succeeded"
    pre = ProductBackup.objects.get(trigger=BackupTrigger.PRE_RESTORE)
    assert pre.task_id == job_id
    listed = {b["id"]: b["job_id"] for b in client.get(URL).json()["data"]}
    assert listed[pre.pk] == job_id
