import os

from django.db import migrations


def invoice_files_to_attachments(apps, schema_editor):
    """Expose the legacy file of every inbound order invoice as an INVOICE attachment.

    The attachment points at the same stored file - nothing is copied or lost.
    """
    InboundOrder = apps.get_model("warehouse", "InboundOrder")
    OrderAttachment = apps.get_model("warehouse", "OrderAttachment")

    orders = InboundOrder.objects.select_related("invoice").exclude(invoice=None)
    for order in orders.exclude(invoice__document="").exclude(invoice__document=None):
        if OrderAttachment.objects.filter(inbound_order=order, type="invoice").exists():
            continue
        document = order.invoice.document
        OrderAttachment.objects.create(
            inbound_order=order,
            type="invoice",
            file=document.name,
            name=os.path.basename(document.name),
            size=0,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0133_order_attachments"),
    ]

    operations = [
        migrations.RunPython(invoice_files_to_attachments, migrations.RunPython.noop),
    ]
