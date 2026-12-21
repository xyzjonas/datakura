from django.db import migrations
from django.db.models import Max
from django.utils import timezone

COMPLETED = 4  # OutboundWarehouseOrderState.COMPLETED


def backfill_duzp(apps, schema_editor):
    """
    Invoices created under the confirm-step flow have no DUZP. The DUZP is the date of
    the last completed issue note of the invoiced orders, else the issue date.
    """
    Invoice = apps.get_model("warehouse", "Invoice")
    OutboundWarehouseOrder = apps.get_model("warehouse", "OutboundWarehouseOrder")

    for invoice in Invoice.objects.filter(taxable_supply_date__isnull=True):
        last = OutboundWarehouseOrder.objects.filter(
            order__invoice=invoice,
            state=COMPLETED,
            completed_date__isnull=False,
        ).aggregate(last=Max("completed_date"))["last"]
        if last is not None:
            invoice.taxable_supply_date = timezone.localtime(last).date()
        else:
            invoice.taxable_supply_date = invoice.issued_date
        if invoice.taxable_supply_date is not None:
            invoice.save(update_fields=["taxable_supply_date"])


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0153_warehouse_value_correction"),
    ]

    operations = [
        migrations.RunPython(backfill_duzp, migrations.RunPython.noop),
    ]
