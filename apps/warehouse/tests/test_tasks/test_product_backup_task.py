import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.warehouse.core.services import product_backups
from apps.warehouse.models.backup import BackupStatus, BackupTrigger, ProductBackup
from apps.warehouse.tasks import run_product_backup
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.product_backup import ProductBackupFactory


@pytest.mark.django_db
def test_periodic_run_registers_and_runs_a_scheduled_backup(celery_inline):
    StockProductFactory.create(code="S-1")

    backup_id = run_product_backup()

    backup = ProductBackup.objects.get(pk=backup_id)
    assert backup.trigger == BackupTrigger.SCHEDULED
    assert backup.status == BackupStatus.SUCCEEDED
    assert backup.count == 1


@pytest.mark.django_db
def test_run_of_registered_backup(celery_inline):
    backup = ProductBackupFactory.create(
        filename="", status=BackupStatus.RUNNING, trigger=BackupTrigger.MANUAL
    )

    assert run_product_backup(backup.pk) == backup.pk

    backup.refresh_from_db()
    assert backup.status == BackupStatus.SUCCEEDED
    assert backup.trigger == BackupTrigger.MANUAL


@pytest.mark.django_db
def test_backup_deleted_before_the_run_is_ignored(celery_inline):
    assert run_product_backup(999999) is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("products", "chunk", "prefetch_queries"), [(0, 2, 0), (2, 2, 1), (5, 2, 3)]
)
def test_export_is_chunked_to_stay_below_the_sql_variable_limit(
    celery_inline, monkeypatch, products, chunk, prefetch_queries
):
    monkeypatch.setattr(product_backups, "EXPORT_CHUNK_SIZE", chunk)
    StockProductFactory.create_batch(products)
    backup = ProductBackupFactory.create(
        filename="", status=BackupStatus.RUNNING, trigger=BackupTrigger.MANUAL
    )

    with CaptureQueriesContext(connection) as queries:
        run_product_backup(backup.pk)

    backup.refresh_from_db()
    assert backup.status == BackupStatus.SUCCEEDED
    assert backup.count == products
    price_queries = [
        q for q in queries if 'FROM "warehouse_stockproductprice"' in q["sql"]
    ]
    assert len(price_queries) == prefetch_queries
