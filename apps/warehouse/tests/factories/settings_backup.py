import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.backup import BackupStatus, BackupTrigger, SettingsBackup


class SettingsBackupFactory(DjangoModelFactory[SettingsBackup]):
    class Meta:
        model = SettingsBackup

    filename = factory.Sequence(lambda n: f"settings-20260101-000000-{n}.json")
    size = 0
    trigger = BackupTrigger.MANUAL
    status = BackupStatus.SUCCEEDED
    error = ""
    task_id = ""
