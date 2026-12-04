import django.db.models.deletion
from django.db import migrations, models

TARGET_NAMES = {"goods_receipt": "Příjemka", "issue_note": "Výdejka"}


def name_existing(apps, schema_editor):
    """Customised layouts keep working: they become labels used at their own gate"""
    LabelTemplate = apps.get_model("warehouse", "LabelTemplate")
    for label in LabelTemplate.objects.all():
        label.name = TARGET_NAMES.get(label.target, label.target)
        label.gate = label.target
        label.save(update_fields=["name", "gate"])


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0127_credit_notes_overhaul"),
    ]

    operations = [
        migrations.AddField(
            model_name="labeltemplate",
            name="name",
            field=models.CharField(default="", max_length=100),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="labeltemplate",
            name="gate",
            field=models.CharField(
                blank=True,
                choices=[
                    ("goods_receipt", "Příjemka - interní štítek"),
                    ("production_receipt", "Příjemka z výrobního požadavku - interní štítek"),
                    (
                        "goods_receipt_production",
                        "Příjemka z výrobního požadavku - interní štítek",
                    ),
                    ("issue_note", "Výdejka - expediční štítek"),
                ],
                max_length=32,
                null=True,
                unique=True,
            ),
        ),
        migrations.AddField(
            model_name="labeltemplate",
            name="printer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="labels",
                to="warehouse.printer",
            ),
        ),
        migrations.AlterField(
            model_name="labeltemplate",
            name="target",
            field=models.CharField(
                choices=[("goods_receipt", "Příjemka"), ("issue_note", "Výdejka")],
                max_length=32,
            ),
        ),
        migrations.RunPython(name_existing, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="labeltemplate",
            name="name",
            field=models.CharField(max_length=100, unique=True),
        ),
    ]
