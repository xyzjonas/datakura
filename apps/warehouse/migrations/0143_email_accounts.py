import django.db.models.deletion
from django.db import migrations, models

SERVER_FIELDS = (
    "host",
    "port",
    "username",
    "password",
    "security",
    "timeout",
    "reply_to",
)


def settings_to_accounts(apps, schema_editor):
    """
    The singleton becomes the default account. A template with a sender of its own
    points to an account with the same server and that sender (reused when equal).
    """
    EmailSettings = apps.get_model("warehouse", "EmailSettings")
    EmailAccount = apps.get_model("warehouse", "EmailAccount")
    EmailTemplate = apps.get_model("warehouse", "EmailTemplate")

    settings = EmailSettings.objects.filter(pk=1).first()
    if settings is None:
        return
    server = {field: getattr(settings, field) for field in SERVER_FIELDS}
    default = EmailAccount.objects.create(
        name="Default",
        from_email=settings.from_email,
        from_name=settings.from_name,
        is_default=True,
        **server,
    )
    accounts = {(default.from_email, default.from_name): default}
    for template in EmailTemplate.objects.exclude(from_email="", from_name=""):
        from_email = template.from_email or settings.from_email
        from_name = template.from_name or settings.from_name
        key = (from_email, from_name)
        if key not in accounts:
            label = from_name or from_email
            name, number = label, 1
            while EmailAccount.objects.filter(name=name).exists():
                number += 1
                name = f"{label} ({number})"
            accounts[key] = EmailAccount.objects.create(
                name=name, from_email=from_email, from_name=from_name, **server
            )
        template.account = accounts[key]
        template.save(update_fields=["account"])


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0142_email_template_body_is_html"),
    ]

    operations = [
        migrations.CreateModel(
            name="EmailAccount",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("changed", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=255, unique=True)),
                ("host", models.CharField(blank=True, default="", max_length=255)),
                ("port", models.PositiveIntegerField(default=587)),
                ("username", models.CharField(blank=True, default="", max_length=255)),
                ("password", models.CharField(blank=True, default="", max_length=255)),
                (
                    "security",
                    models.CharField(
                        choices=[
                            ("none", "None"),
                            ("starttls", "STARTTLS"),
                            ("ssl", "SSL/TLS"),
                        ],
                        default="starttls",
                        max_length=10,
                    ),
                ),
                ("timeout", models.PositiveIntegerField(default=30)),
                (
                    "from_email",
                    models.CharField(blank=True, default="", max_length=254),
                ),
                ("from_name", models.CharField(blank=True, default="", max_length=255)),
                ("reply_to", models.CharField(blank=True, default="", max_length=254)),
                ("is_default", models.BooleanField(default=False)),
            ],
            options={
                "ordering": ["name"],
                "abstract": False,
            },
        ),
        migrations.AddConstraint(
            model_name="emailaccount",
            constraint=models.UniqueConstraint(
                condition=models.Q(("is_default", True)),
                fields=("is_default",),
                name="unique_default_email_account",
            ),
        ),
        migrations.AddField(
            model_name="emailtemplate",
            name="account",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                to="warehouse.emailaccount",
            ),
        ),
        migrations.RunPython(settings_to_accounts, migrations.RunPython.noop),
        migrations.RemoveField(model_name="emailtemplate", name="from_email"),
        migrations.RemoveField(model_name="emailtemplate", name="from_name"),
        migrations.DeleteModel(name="EmailSettings"),
    ]
