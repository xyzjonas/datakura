from django.db import migrations

CREATED_REASON = "Faktura byla vytvořena (záznam historie doplněn dodatečně)"


def backfill_invoice_audit_logs(apps, schema_editor):
    """Give every invoice lacking a creation entry one, dated by when it was created."""
    Invoice = apps.get_model("warehouse", "Invoice")
    AuditLog = apps.get_model("warehouse", "AuditLog")
    ContentType = apps.get_model("contenttypes", "ContentType")

    content_type, _ = ContentType.objects.get_or_create(
        app_label="warehouse", model="invoice"
    )
    audited = set(
        AuditLog.objects.filter(content_type=content_type, action="create").values_list(
            "object_id", flat=True
        )
    )
    for invoice in Invoice.objects.exclude(pk__in=audited):
        log = AuditLog.objects.create(
            action="create",
            content_type=content_type,
            object_id=invoice.pk,
            object_repr=invoice.code,
            changes={},
            reason=CREATED_REASON,
        )
        # created is auto_now_add: the entry belongs to when the invoice appeared
        AuditLog.objects.filter(pk=log.pk).update(
            created=invoice.created, changed=invoice.created
        )


class Migration(migrations.Migration):
    dependencies = [
        ("contenttypes", "0002_remove_content_type_name"),
        ("warehouse", "0114_backfill_invoice_items"),
    ]

    operations = [
        migrations.RunPython(backfill_invoice_audit_logs, migrations.RunPython.noop),
    ]
