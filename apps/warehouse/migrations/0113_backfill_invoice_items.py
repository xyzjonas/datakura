from decimal import ROUND_HALF_UP, Decimal

from django.db import migrations

CENT = Decimal("0.01")


def _cents(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def backfill_invoice_items(apps, schema_editor):
    """Freeze the rows of already issued outbound invoices into the invoice itself."""
    Invoice = apps.get_model("warehouse", "Invoice")
    InvoiceItem = apps.get_model("warehouse", "InvoiceItem")
    OutboundOrderItem = apps.get_model("warehouse", "OutboundOrderItem")

    for invoice in Invoice.objects.filter(outbound_orders__isnull=False).distinct():
        if InvoiceItem.objects.filter(invoice=invoice).exists():
            continue
        order_items = (
            OutboundOrderItem.objects.filter(order__invoice=invoice)
            .select_related("order", "stock_product__unit_of_measure")
            .order_by("order__created", "order__code", "index", "created")
        )
        rows = []
        for position, item in enumerate(order_items):
            # invoiced in the document currency of the order
            unit_price = (
                item.unit_price
                if item.document_unit_price is None
                else item.document_unit_price
            )
            total_price = (
                item.total_price
                if item.document_total_price is None
                else item.document_total_price
            )
            unit = item.stock_product.unit_of_measure
            rows.append(
                InvoiceItem(
                    invoice=invoice,
                    index=position,
                    order_code=item.order.code,
                    source_item=item,
                    product_code=item.stock_product.code,
                    product_name=item.stock_product.name,
                    unit=unit.name if unit else None,
                    amount=item.amount,
                    unit_price=_cents(unit_price),
                    total_price=_cents(total_price),
                    is_returned=item.is_returned,
                )
            )
        InvoiceItem.objects.bulk_create(rows)


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0112_invoice_items"),
    ]

    operations = [
        migrations.RunPython(backfill_invoice_items, migrations.RunPython.noop),
    ]
