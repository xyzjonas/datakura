from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q, QuerySet

from apps.warehouse.core.exceptions import ApiBaseException, NotFoundException
from apps.warehouse.core.schemas.printer import (
    DiscoveredPrinterSchema,
    PrinterCreateOrUpdateSchema,
    PrinterSchema,
)
from apps.warehouse.core.services.printing.backends import get_backend
from apps.warehouse.core.services.printing.discovery import (
    DISCOVERY_PORT,
    discover_printers,
)
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.core.transformation import printer_orm_to_schema
from apps.warehouse.models.printer import Printer, PrinterType, UserAppSettings

DEFAULT_FIELD = {
    PrinterType.ZEBRA: "default_barcode_printer",
    PrinterType.DOCUMENT: "default_document_printer",
}


def _protocol(params: PrinterCreateOrUpdateSchema) -> str:
    # the protocol only exists for document printers
    return params.protocol if params.printer_type == PrinterType.DOCUMENT else "raw"


def _queue(params: PrinterCreateOrUpdateSchema) -> str:
    return params.queue.strip() if _protocol(params) == "ipp" else ""


def _clean_defaults(params: PrinterCreateOrUpdateSchema) -> dict:
    """Only the options the printer's type understands are worth storing"""
    fields = get_backend(params.printer_type).options_model.model_fields
    given = params.defaults.model_dump(exclude_none=True)
    return {k: v for k, v in given.items() if k in fields}


class PrintersService:
    @staticmethod
    def get_printers(
        search_term: str | None = None, printer_type: str | None = None
    ) -> QuerySet[Printer]:
        qs = Printer.objects.all()
        if printer_type:
            qs = qs.filter(printer_type=printer_type)
        if search_term:
            qs = qs.filter(
                Q(code__icontains=search_term) | Q(description__icontains=search_term)
            )
        return qs.order_by("code")

    @staticmethod
    @transaction.atomic
    def create_printer(params: PrinterCreateOrUpdateSchema) -> PrinterSchema:
        if Printer.objects.filter(code=params.code).exists():
            raise ApiBaseException(
                "Printer with this code already exists", http_status=400
            )

        printer = Printer.objects.create(
            code=params.code,
            description=params.description,
            ip=params.ip,
            port=params.port,
            dpi=params.dpi,
            printer_type=params.printer_type,
            protocol=_protocol(params),
            queue=_queue(params),
            defaults=_clean_defaults(params),
        )
        return printer_orm_to_schema(printer)

    @staticmethod
    @transaction.atomic
    def update_printer(code: str, params: PrinterCreateOrUpdateSchema) -> PrinterSchema:
        try:
            printer = Printer.objects.get(code=code)
        except Printer.DoesNotExist:
            raise NotFoundException(f"Printer '{code}' not found")

        if params.code != code and Printer.objects.filter(code=params.code).exists():
            raise ApiBaseException(
                "Printer with this code already exists", http_status=400
            )

        printer.code = params.code
        printer.description = params.description
        printer.ip = params.ip
        printer.port = params.port
        printer.dpi = params.dpi
        printer.printer_type = params.printer_type
        printer.protocol = _protocol(params)
        printer.queue = _queue(params)
        printer.defaults = _clean_defaults(params)
        # the address may have changed - the old status says nothing about the new one
        printer.status = "unknown"
        printer.status_error = ""
        printer.status_checked_at = None
        printer.save()
        return printer_orm_to_schema(printer)

    @staticmethod
    def ping(code: str) -> PrinterSchema:
        try:
            printer = Printer.objects.get(code=code)
        except Printer.DoesNotExist:
            raise NotFoundException(f"Printer '{code}' not found")
        return printer_orm_to_schema(printing_service.ping(printer))

    @staticmethod
    def check_status() -> list[PrinterSchema]:
        printing_service.check_all()
        return [printer_orm_to_schema(p) for p in Printer.objects.order_by("code")]

    @staticmethod
    def discover(network: str | None = None) -> list[DiscoveredPrinterSchema]:
        configured = {(p.ip, p.port) for p in Printer.objects.exclude(ip=None)}
        return [
            DiscoveredPrinterSchema(
                ip=ip,
                port=DISCOVERY_PORT,
                configured=(ip, DISCOVERY_PORT) in configured,
            )
            for ip in discover_printers(network, DISCOVERY_PORT)
        ]

    @staticmethod
    @transaction.atomic
    def delete_printer(code: str) -> PrinterSchema:
        try:
            printer = Printer.objects.get(code=code)
        except Printer.DoesNotExist:
            raise NotFoundException(f"Printer '{code}' not found")
        schema = printer_orm_to_schema(printer)
        printer.delete()
        return schema

    @staticmethod
    @transaction.atomic
    def set_default_printer(
        user: User,
        printer_code: str | None,
        printer_type: str = PrinterType.ZEBRA,
    ) -> PrinterSchema | None:
        """Sets (or clears) the user's default printer of the given type"""
        field = DEFAULT_FIELD[PrinterType(printer_type)]
        settings_obj, _ = UserAppSettings.objects.get_or_create(user=user)

        if not printer_code:
            setattr(settings_obj, field, None)
            settings_obj.save(update_fields=[field, "changed"])
            return None

        try:
            printer = Printer.objects.get(code=printer_code)
        except Printer.DoesNotExist:
            raise NotFoundException(f"Printer '{printer_code}' not found")
        if printer.printer_type != printer_type:
            raise ApiBaseException(
                f"Printer '{printer_code}' is not a {printer_type} printer",
                http_status=400,
            )
        setattr(settings_obj, field, printer)
        settings_obj.save(update_fields=[field, "changed"])
        return printer_orm_to_schema(printer)

    @staticmethod
    def get_default_printer(
        user: User, printer_type: str = PrinterType.ZEBRA
    ) -> PrinterSchema | None:
        field = DEFAULT_FIELD[PrinterType(printer_type)]
        settings_obj = (
            UserAppSettings.objects.select_related(field).filter(user=user).first()
        )
        printer = getattr(settings_obj, field, None) if settings_obj else None
        return printer_orm_to_schema(printer) if printer else None


printers_service = PrintersService()
