from __future__ import annotations

from datetime import datetime
from typing import Literal

from ninja import Schema
from pydantic import BaseModel, Field

from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.label_template import LabelGate

from .base import BaseResponse, Response
from .base import BaseSchema

PrinterTypeLiteral = Literal["zebra", "document"]
DocumentProtocolLiteral = Literal["raw", "ipp"]
PrinterStatusLiteral = Literal["unknown", "online", "offline"]


class ZebraOptions(BaseModel):
    """Options understood by the Zebra (ZPL) backend, sizes are in dots"""

    copies: int = Field(default=1, ge=1, le=100)
    label_width: int = Field(default=600, ge=1, le=10000)
    label_length: int = Field(default=400, ge=1, le=10000)
    barcode_height: int = Field(default=100, ge=1, le=10000)
    module_width: int = Field(default=3, ge=1, le=10)


class DocumentOptions(BaseModel):
    """Options understood by the regular document printer backend"""

    copies: int = Field(default=1, ge=1, le=100)
    duplex: bool = False
    # Raw protocol only: wrap the PDF into a PJL job header so `copies` / `duplex` are
    # applied by the printer. Needs a PJL capable device, hence off by default (copies
    # are then sent as repeated jobs and duplex is ignored). IPP does both natively.
    pjl: bool = False


class PrintOptionsSchema(Schema):
    """
    Printing options of the API - unset (null) options fall back to the printer
    defaults, then to the built-in ones. Options foreign to the printer's type are
    ignored.
    """

    copies: int | None = Field(default=None, ge=1, le=100)
    # zebra
    label_width: int | None = Field(default=None, ge=1, le=10000)
    label_length: int | None = Field(default=None, ge=1, le=10000)
    barcode_height: int | None = Field(default=None, ge=1, le=10000)
    module_width: int | None = Field(default=None, ge=1, le=10)
    # document
    duplex: bool | None = None
    pjl: bool | None = None


class PrinterSchema(BaseSchema):
    code: str
    description: str | None = None
    ip: str | None = None
    port: int = 9100
    dpi: int | None = None
    printer_type: PrinterTypeLiteral = "zebra"
    protocol: DocumentProtocolLiteral = "raw"
    queue: str = ""
    defaults: PrintOptionsSchema = PrintOptionsSchema()
    status: PrinterStatusLiteral = "unknown"
    status_checked_at: datetime | None = None
    status_error: str = ""


class GetPrintersResponse(BaseResponse):
    data: list[PrinterSchema]


class PrinterCreateOrUpdateSchema(Schema):
    code: str
    description: str | None = None
    ip: str | None = None
    port: int = Field(default=9100, ge=1, le=65535)
    dpi: int | None = None
    printer_type: PrinterTypeLiteral = "zebra"
    # document printers only
    protocol: DocumentProtocolLiteral = "raw"
    queue: str = Field(default="", max_length=255)
    defaults: PrintOptionsSchema = PrintOptionsSchema()


class GetPrinterResponse(Response[PrinterSchema]): ...


class DeletePrinterResponse(Response[PrinterSchema]): ...


class SetDefaultPrinterRequestSchema(Schema):
    printer_code: str | None = None
    # which of the two defaults is being set
    printer_type: PrinterTypeLiteral = "zebra"


class SetDefaultPrinterResponse(BaseResponse):
    data: PrinterSchema | None = None


class PrintBarcodeRequestSchema(Schema):
    barcode: str
    text: str = ""
    # a label at a gate of the order flow: the label (and printer) configured for the
    # gate is printed over the item of the record (`barcode` / `text` are then unused)
    gate: LabelGate | None = None
    record_code: str | None = None
    # id of the order item of the record
    item_id: int | None = None
    options: PrintOptionsSchema | None = None


class PrintRecordRequestSchema(Schema):
    """Print a record with the configured template of its document kind"""

    target: DocumentTarget
    record_code: str
    options: PrintOptionsSchema | None = None


class PrintJobResultSchema(Schema):
    printer_code: str
    copies: int
    # async jobs only: the Celery task id and `queued` = not printed yet
    queued: bool = False
    job_id: str | None = None


class PrintBarcodeResponse(Response[PrintJobResultSchema]): ...


class PrintJobStatusSchema(Schema):
    job_id: str
    state: Literal["pending", "started", "success", "failure"]
    error: str | None = None


class PrintJobStatusResponse(Response[PrintJobStatusSchema]): ...


class PrintersSettingsSchema(Schema):
    """Printing section of the app settings"""

    status_check_enabled: bool = True
    # how often the configured printers are pinged
    status_check_interval_minutes: int = Field(default=5, ge=1, le=1440)


class PrintersSettingsResponse(Response[PrintersSettingsSchema]): ...


class DiscoveredPrinterSchema(Schema):
    ip: str
    port: int
    configured: bool


class DiscoverPrintersResponse(BaseResponse):
    data: list[DiscoveredPrinterSchema]
