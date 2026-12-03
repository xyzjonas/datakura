from __future__ import annotations

from typing import cast

from django.contrib.auth.models import User
from django.http import HttpRequest
from ninja import File, Query, Router
from ninja.files import UploadedFile

from apps.warehouse.core.schemas.printer import (
    DeletePrinterResponse,
    DiscoverPrintersResponse,
    GetPrinterResponse,
    GetPrintersResponse,
    PrintBarcodeRequestSchema,
    PrintBarcodeResponse,
    PrinterCreateOrUpdateSchema,
    PrinterTypeLiteral,
    PrintersSettingsResponse,
    PrintersSettingsSchema,
    PrintJobStatusResponse,
    PrintOptionsSchema,
    PrintRecordRequestSchema,
)
from apps.warehouse.core.services.printers import printers_service
from apps.warehouse.core.services.printing.settings import printers_settings_service
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.core.transformation import printer_orm_to_schema

routes = Router(tags=["printers"])

# NOTE: static paths have to stay above the `/{printer_code}` ones


@routes.get("", response={200: GetPrintersResponse})
def get_printers(
    request: HttpRequest,
    search_term: str | None = None,
    printer_type: PrinterTypeLiteral | None = None,
):
    return GetPrintersResponse(
        data=[
            printer_orm_to_schema(printer)
            for printer in printers_service.get_printers(search_term, printer_type)
        ]
    )


@routes.post("", response={200: GetPrinterResponse})
def create_printer(request: HttpRequest, body: PrinterCreateOrUpdateSchema):
    return GetPrinterResponse(data=printers_service.create_printer(body))


@routes.get("/settings", response={200: PrintersSettingsResponse})
def get_printers_settings(request: HttpRequest):
    return PrintersSettingsResponse(data=printers_settings_service.get())


@routes.put("/settings", response={200: PrintersSettingsResponse})
def update_printers_settings(request: HttpRequest, body: PrintersSettingsSchema):
    return PrintersSettingsResponse(data=printers_settings_service.update(body))


@routes.get("/discover", response={200: DiscoverPrintersResponse})
def discover_printers(request: HttpRequest, network: str | None = None):
    return DiscoverPrintersResponse(data=printers_service.discover(network))


@routes.post("/check-status", response={200: GetPrintersResponse})
def check_printers_status(request: HttpRequest):
    return GetPrintersResponse(data=printers_service.check_status())


@routes.get("/jobs/{job_id}", response={200: PrintJobStatusResponse})
def get_print_job_status(request: HttpRequest, job_id: str):
    return PrintJobStatusResponse(data=printing_service.job_status(job_id))


@routes.post("/print", response={200: PrintBarcodeResponse})
def print_barcode(
    request: HttpRequest,
    body: PrintBarcodeRequestSchema,
    printer_code: str | None = None,
):
    return PrintBarcodeResponse(
        data=printing_service.print_barcode(
            user=cast(User, request.user),
            barcode=body.barcode,
            text=body.text,
            printer_code=printer_code,
            options=body.options,
            gate=body.gate,
            record_code=body.record_code,
            item_id=body.item_id,
        )
    )


@routes.post("/print/document", response={200: PrintBarcodeResponse})
def print_document(
    request: HttpRequest,
    file: File[UploadedFile],
    options: Query[PrintOptionsSchema],
    printer_code: str | None = None,
):
    return PrintBarcodeResponse(
        data=printing_service.print_document(
            user=cast(User, request.user),
            content=file.read(),
            name=file.name or "document",
            printer_code=printer_code,
            options=options,
        )
    )


@routes.post("/print/record", response={200: PrintBarcodeResponse})
def print_record(
    request: HttpRequest,
    body: PrintRecordRequestSchema,
    printer_code: str | None = None,
):
    return PrintBarcodeResponse(
        data=printing_service.print_record(
            user=cast(User, request.user),
            target=body.target,
            record_code=body.record_code,
            printer_code=printer_code,
            options=body.options,
        )
    )


@routes.put("/{printer_code}", response={200: GetPrinterResponse})
def update_printer(
    request: HttpRequest,
    printer_code: str,
    body: PrinterCreateOrUpdateSchema,
):
    return GetPrinterResponse(data=printers_service.update_printer(printer_code, body))


@routes.delete("/{printer_code}", response={200: DeletePrinterResponse})
def delete_printer(request: HttpRequest, printer_code: str):
    return DeletePrinterResponse(data=printers_service.delete_printer(printer_code))


@routes.post("/{printer_code}/ping", response={200: GetPrinterResponse})
def ping_printer(request: HttpRequest, printer_code: str):
    return GetPrinterResponse(data=printers_service.ping(printer_code))


@routes.post("/{printer_code}/test-print", response={200: PrintBarcodeResponse})
def test_print(request: HttpRequest, printer_code: str):
    return PrintBarcodeResponse(data=printing_service.print_test_page(printer_code))
