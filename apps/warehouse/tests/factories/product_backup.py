import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.backup import BackupStatus, BackupTrigger, ProductBackup


class ProductBackupFactory(DjangoModelFactory[ProductBackup]):
    class Meta:
        model = ProductBackup

    filename = factory.Sequence(lambda n: f"products-20260101-000000-{n}.xlsx")
    count = 0
    size = 0
    trigger = BackupTrigger.MANUAL
    status = BackupStatus.SUCCEEDED
    error = ""
