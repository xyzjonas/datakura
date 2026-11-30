import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.printer import Printer, PrinterType, UserAppSettings
from .user import UserFactory


class PrinterFactory(DjangoModelFactory):
    """A Zebra (label) printer"""

    class Meta:
        model = Printer
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"PRINTER-{n:03d}")
    description = factory.Sequence(lambda n: f"Printer description {n}")
    ip = factory.Sequence(lambda n: f"10.0.0.{n % 250 + 1}")
    port = 9100
    printer_type = PrinterType.ZEBRA


class DocumentPrinterFactory(PrinterFactory):
    code = factory.Sequence(lambda n: f"DOC-PRINTER-{n:03d}")
    printer_type = PrinterType.DOCUMENT


class UserAppSettingsFactory(DjangoModelFactory):
    class Meta:
        model = UserAppSettings

    user = factory.SubFactory(UserFactory)
    default_barcode_printer = factory.SubFactory(PrinterFactory)  # type: ignore[assignment]
