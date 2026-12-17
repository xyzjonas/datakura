from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0145_product_backups"),
        ("warehouse", "0146_expedition_date"),
    ]

    operations = [
        migrations.AddField(
            model_name="userappsettings",
            name="dashboard_layout",
            field=models.JSONField(blank=True, null=True),
        ),
    ]
