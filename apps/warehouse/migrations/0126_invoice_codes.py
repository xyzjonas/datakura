from django.db import migrations, models


def backfill_codes(apps, schema_editor):
    Invoice = apps.get_model("warehouse", "Invoice")
    OutboundOrder = apps.get_model("warehouse", "OutboundOrder")
    codes_by_invoice: dict[int, list[str]] = {}
    for invoice_id, code in (
        OutboundOrder.objects.filter(invoice__isnull=False)
        .order_by("pk")
        .values_list("invoice_id", "code")
    ):
        codes_by_invoice.setdefault(invoice_id, []).append(code)
    for invoice_id, codes in codes_by_invoice.items():
        Invoice.objects.filter(pk=invoice_id).update(codes=", ".join(codes))


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0125_shipping_separate_contact"),
    ]

    operations = [
        migrations.AddField(
            model_name="invoice",
            name="codes",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.RunPython(backfill_codes, migrations.RunPython.noop),
    ]
