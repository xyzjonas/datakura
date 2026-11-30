from django.db import migrations, models


def create_status_check_task(apps, schema_editor):
    IntervalSchedule = apps.get_model("django_celery_beat", "IntervalSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    schedule, _ = IntervalSchedule.objects.get_or_create(every=5, period="minutes")
    PeriodicTask.objects.get_or_create(
        name="Printers: availability check",
        defaults={"task": "printers.check_status", "interval": schedule},
    )


def drop_status_check_task(apps, schema_editor):
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    PeriodicTask.objects.filter(task="printers.check_status").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0118_globalsettings_logo"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RenameField(
            model_name="userappsettings",
            old_name="default_printer",
            new_name="default_barcode_printer",
        ),
        migrations.AlterField(
            model_name="userappsettings",
            name="default_barcode_printer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.SET_NULL,
                related_name="default_barcode_for_users",
                to="warehouse.printer",
            ),
        ),
        migrations.AddField(
            model_name="userappsettings",
            name="default_document_printer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.SET_NULL,
                related_name="default_document_for_users",
                to="warehouse.printer",
            ),
        ),
        migrations.AddField(
            model_name="printer",
            name="printer_type",
            field=models.CharField(
                choices=[
                    ("zebra", "Zebra (ZPL over TCP)"),
                    ("document", "Document printer (PDF over TCP)"),
                ],
                default="zebra",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="printer",
            name="defaults",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="printer",
            name="status",
            field=models.CharField(
                choices=[
                    ("unknown", "Unknown"),
                    ("online", "Online"),
                    ("offline", "Offline"),
                ],
                default="unknown",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="printer",
            name="status_checked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="printer",
            name="status_error",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.RunPython(create_status_check_task, drop_status_check_task),
    ]
