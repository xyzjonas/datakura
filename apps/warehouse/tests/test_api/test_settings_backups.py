import json
import uuid
from typing import cast

import pytest
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client

from apps.warehouse.core.services.settings_backups import BACKUP_DIR
from apps.warehouse.models.backup import BackupStatus, BackupTrigger, SettingsBackup
from apps.warehouse.models.customer import CustomerGroup
from apps.warehouse.tests.factories.customer import CustomerGroupFactory
from apps.warehouse.tests.factories.settings_backup import SettingsBackupFactory
from apps.warehouse.tests.factories.user import UserFactory

URL = "/api/v1/backups/settings"
JOBS = "/api/v1/backups/jobs"


@pytest.fixture
def client(db, celery_inline) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


def stored_backup(content: bytes = b"{}", **kwargs) -> SettingsBackup:
    backup = SettingsBackupFactory.create(**kwargs)
    default_storage.save(f"{BACKUP_DIR}/{backup.filename}", ContentFile(content))
    return backup


ENDPOINTS = [
    ("get", ""),
    ("post", ""),
    ("get", "/1/download"),
    ("post", "/1/restore"),
    ("delete", "/1"),
]


@pytest.mark.django_db
@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
def test_anonymous_rejected(celery_inline, method, path):
    assert getattr(Client(), method)(f"{URL}{path}").status_code in (401, 403)


@pytest.mark.django_db
@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
def test_non_superuser_forbidden(celery_inline, method, path):
    client = Client()
    client.force_login(cast(User, UserFactory()))

    assert getattr(client, method)(f"{URL}{path}").status_code == 403


@pytest.mark.django_db
def test_list_newest_first(client):
    old = SettingsBackupFactory.create()
    new = SettingsBackupFactory.create(trigger=BackupTrigger.PRE_RESTORE, size=12)

    data = client.get(URL).json()["data"]

    assert [b["id"] for b in data] == [new.pk, old.pk]
    assert data[0]["trigger"] == "pre_restore"
    assert data[0]["size"] == 12


@pytest.mark.django_db
def test_list_empty(client):
    assert client.get(URL).json()["data"] == []


@pytest.mark.django_db
def test_create_stores_the_settings_bundle(client):
    CustomerGroupFactory.create(name="VIP")

    response = client.post(URL)

    assert response.status_code == 202
    created = response.json()["data"]
    assert str(uuid.UUID(created["job_id"])) == created["job_id"]
    backup = SettingsBackup.objects.get(pk=created["id"])
    # the worker runs inline in tests
    assert backup.status == BackupStatus.SUCCEEDED
    assert backup.trigger == BackupTrigger.MANUAL
    assert backup.filename.startswith("settings-")
    assert backup.filename.endswith(f"-{backup.pk}.json")
    path = f"{BACKUP_DIR}/{backup.filename}"
    assert default_storage.size(path) == backup.size > 0
    with default_storage.open(path, "rb") as f:
        bundle = json.loads(f.read())
    assert bundle["format_version"] == 1
    assert "VIP" in json.dumps(bundle["sections"])


@pytest.mark.django_db
def test_create_job_reports_success(client):
    job_id = client.post(URL).json()["data"]["job_id"]

    status = client.get(f"{JOBS}/{job_id}").json()["data"]

    assert status["state"] == "succeeded"
    assert status["percent"] == 100


@pytest.mark.django_db
def test_failed_export_is_recorded_without_orphan_file(client, monkeypatch, tmp_path):
    from apps.warehouse.core.services import settings_backups

    def boom(progress=None):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(settings_backups.settings_backup_service, "export_bundle", boom)

    assert client.post(URL).status_code == 202

    backup = SettingsBackup.objects.get()
    assert backup.status == BackupStatus.FAILED
    assert "disk on fire" in backup.error
    assert backup.filename == ""
    assert not list((tmp_path / BACKUP_DIR).rglob("*.json"))


@pytest.mark.django_db
def test_download_streams_the_file(client):
    backup = stored_backup(b'{"a": 1}')

    response = client.get(f"{URL}/{backup.pk}/download")

    assert response.status_code == 200
    assert b"".join(response.streaming_content) == b'{"a": 1}'
    assert backup.filename in response["Content-Disposition"]


@pytest.mark.django_db
@pytest.mark.parametrize("status", [BackupStatus.RUNNING, BackupStatus.FAILED])
def test_download_of_unfinished_backup_is_404(client, status):
    backup = stored_backup(status=status)

    assert client.get(f"{URL}/{backup.pk}/download").status_code == 404


@pytest.mark.django_db
def test_download_unknown_or_missing_file_is_404(client):
    backup = SettingsBackupFactory.create()

    assert client.get(f"{URL}/{backup.pk}/download").status_code == 404
    assert client.get(f"{URL}/999999/download").status_code == 404


@pytest.mark.django_db
def test_delete_removes_row_and_file(client):
    backup = stored_backup()
    path = f"{BACKUP_DIR}/{backup.filename}"

    response = client.delete(f"{URL}/{backup.pk}")

    assert response.status_code == 200
    assert response.json()["data"]["id"] == backup.pk
    assert not SettingsBackup.objects.exists()
    assert not default_storage.exists(path)


@pytest.mark.django_db
def test_delete_tolerates_missing_file(client):
    backup = SettingsBackupFactory.create()

    assert client.delete(f"{URL}/{backup.pk}").status_code == 200
    assert not SettingsBackup.objects.exists()


@pytest.mark.django_db
def test_delete_unknown_is_404(client):
    assert client.delete(f"{URL}/999999").status_code == 404


@pytest.mark.django_db
def test_restore_applies_backup_after_pre_restore_backup(client):
    CustomerGroupFactory.create(name="Original")
    client.post(URL)
    backup = SettingsBackup.objects.get()
    CustomerGroup.objects.all().delete()
    assert not CustomerGroup.objects.exists()

    response = client.post(f"{URL}/{backup.pk}/restore")

    assert response.status_code == 202
    job_id = response.json()["data"]["job_id"]
    status = client.get(f"{JOBS}/{job_id}").json()["data"]
    assert status["state"] == "succeeded"
    assert status["result"]["sections"]
    assert CustomerGroup.objects.filter(name="Original").exists()
    # the safety backup holds the state from before the restore
    pre = SettingsBackup.objects.get(trigger=BackupTrigger.PRE_RESTORE)
    assert pre.status == BackupStatus.SUCCEEDED
    assert pre.task_id == job_id
    # the restored backup itself survives
    assert default_storage.exists(f"{BACKUP_DIR}/{backup.filename}")


@pytest.mark.django_db
@pytest.mark.parametrize("status", [BackupStatus.RUNNING, BackupStatus.FAILED])
def test_restore_rejects_unfinished_backup(client, status):
    backup = stored_backup(status=status)

    assert client.post(f"{URL}/{backup.pk}/restore").status_code == 400
    assert not SettingsBackup.objects.filter(trigger=BackupTrigger.PRE_RESTORE).exists()


@pytest.mark.django_db
def test_restore_missing_file_or_backup_is_404(client):
    backup = SettingsBackupFactory.create()

    assert client.post(f"{URL}/{backup.pk}/restore").status_code == 404
    assert client.post(f"{URL}/999999/restore").status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "content", [b"not json", b"[]", b'{"format_version": 99, "sections": {}}']
)
def test_restore_of_corrupted_file_is_rejected_up_front(client, content):
    backup = stored_backup(content)

    assert client.post(f"{URL}/{backup.pk}/restore").status_code == 422
    assert not SettingsBackup.objects.filter(trigger=BackupTrigger.PRE_RESTORE).exists()


@pytest.mark.django_db
def test_restore_stops_when_pre_restore_backup_fails(client, monkeypatch):
    CustomerGroupFactory.create(name="Original")
    client.post(URL)
    backup = SettingsBackup.objects.get()
    CustomerGroup.objects.all().delete()

    from apps.warehouse.core.services import settings_backups

    def boom(progress=None):
        raise RuntimeError("no space left")

    monkeypatch.setattr(settings_backups.settings_backup_service, "export_bundle", boom)

    job_id = client.post(f"{URL}/{backup.pk}/restore").json()["data"]["job_id"]

    status = client.get(f"{JOBS}/{job_id}").json()["data"]
    assert status["state"] == "failed"
    assert "Pre-restore backup failed" in status["error"]
    assert not CustomerGroup.objects.exists()


@pytest.mark.django_db
def test_restore_of_backup_deleted_meanwhile_fails_the_job(client, monkeypatch):
    from apps.warehouse.core.services import settings_backups
    from apps.warehouse.tasks import run_settings_restore

    backup = stored_backup(
        json.dumps(
            {
                "format_version": 1,
                "exported_at": "2026-01-01T00:00:00Z",
                "sections": {},
            }
        ).encode()
    )
    pre = settings_backups.settings_backups_service.create(BackupTrigger.PRE_RESTORE)
    backup_id = backup.pk
    backup.delete()

    result = run_settings_restore(pre.pk, backup_id)

    assert result["status"] == "failed"
    assert "deleted" in result["error"]


@pytest.mark.django_db
def test_backup_deleted_before_the_run_is_ignored(celery_inline):
    from apps.warehouse.tasks import run_settings_backup

    assert run_settings_backup(999999) is None


@pytest.mark.django_db
def test_periodic_run_registers_a_scheduled_backup(celery_inline):
    from apps.warehouse.tasks import run_settings_backup

    backup_id = run_settings_backup()

    backup = SettingsBackup.objects.get(pk=backup_id)
    assert backup.trigger == BackupTrigger.SCHEDULED
    assert backup.status == BackupStatus.SUCCEEDED


@pytest.mark.django_db
def test_unknown_job_is_pending_and_malformed_id_is_404(client):
    unknown = client.get(f"{JOBS}/{uuid.uuid4()}")
    assert unknown.json()["data"]["state"] == "pending"
    assert client.get(f"{JOBS}/not-a-uuid").status_code == 404


@pytest.mark.django_db
def test_job_endpoint_requires_authentication(celery_inline):
    assert Client().get(f"{JOBS}/{uuid.uuid4()}").status_code == 401
