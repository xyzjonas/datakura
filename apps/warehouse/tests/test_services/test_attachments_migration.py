import importlib

from django.apps import apps as django_apps
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.warehouse.models.attachments import OrderAttachment
from apps.warehouse.tests.factories.order import InboundOrderFactory, InvoiceFactory

migration = importlib.import_module(
    "apps.warehouse.migrations.0134_move_inbound_invoice_files_to_attachments"
)


def test_legacy_invoice_files_become_attachments(db, settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    with_doc = InvoiceFactory.it(code="INV-M-1")
    with_doc.document.save("legacy.pdf", SimpleUploadedFile("legacy.pdf", b"%PDF"))
    order = InboundOrderFactory.it(invoice=with_doc)
    no_doc = InboundOrderFactory.it(invoice=InvoiceFactory.it(code="INV-M-2"))
    no_invoice = InboundOrderFactory.it()

    migration.invoice_files_to_attachments(django_apps, None)
    migration.invoice_files_to_attachments(django_apps, None)  # idempotent

    attachment = OrderAttachment.objects.get()
    assert attachment.inbound_order == order
    assert attachment.type == "invoice"
    assert attachment.name == "legacy.pdf"
    assert attachment.file.name == with_doc.document.name
    assert not OrderAttachment.objects.filter(inbound_order__in=[no_doc, no_invoice])
