"""
Printer backends - one per kind of printer, sharing a uniform (duck typed) interface:

    options_model   pydantic model of the options the backend understands
    job_type        the kind of job the backend can print
    send(printer, job, options)   deliver a job, raises ConnectionError / TimeoutError
    ping(printer)                 connectivity check, raises ConnectionError / TimeoutError
"""

from __future__ import annotations

import socket
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel

from apps.warehouse.core import zebra_printer
from apps.warehouse.core.services.printing import ipp
from apps.warehouse.core.schemas.printer import DocumentOptions, ZebraOptions
from apps.warehouse.models.printer import DocumentProtocol, Printer, PrinterType

PING_TIMEOUT = 3


@dataclass(frozen=True)
class BarcodeJob:
    barcode: str
    text: str = ""


@dataclass(frozen=True)
class ZplJob:
    """A finished label (ZPL), e.g. rendered from a label template"""

    zpl: str
    name: str = "label"


@dataclass(frozen=True)
class DocumentJob:
    content: bytes  # a PDF
    name: str = "document"


PrintJob = BarcodeJob | ZplJob | DocumentJob


class PrintBackend(Protocol):
    options_model: ClassVar[type[BaseModel]]
    job_type: ClassVar[type]

    def send(self, printer: Printer, job: Any, options: Any) -> None: ...

    def ping(self, printer: Printer) -> None: ...


def tcp_ping(printer: Printer, timeout: int = PING_TIMEOUT) -> None:
    """The printer counts as available when it accepts a TCP connection"""
    if not printer.ip:
        raise ConnectionError(f"Printer '{printer.code}' has no IP address configured")
    try:
        with socket.create_connection((printer.ip, printer.port), timeout=timeout):
            pass
    except socket.timeout:
        raise TimeoutError(
            f"Connection to {printer.ip}:{printer.port} timed out after {timeout}s"
        ) from None
    except OSError as exc:
        raise ConnectionError(
            f"Failed to connect to {printer.ip}:{printer.port}: {exc}"
        ) from exc


def _require_ip(printer: Printer) -> str:
    if not printer.ip:
        raise ValueError(f"Printer '{printer.code}' has no IP address configured")
    return printer.ip


class ZebraBackend:
    """Label printer: ZPL over a raw TCP socket"""

    options_model = ZebraOptions
    job_type = BarcodeJob

    def send(
        self, printer: Printer, job: BarcodeJob | ZplJob, options: ZebraOptions
    ) -> None:
        if isinstance(job, ZplJob):
            zpl = job.zpl
        else:
            if not job.barcode:
                raise ValueError("Barcode cannot be empty")
            # imported here: the label service itself prints through this module
            from apps.warehouse.core.services.label_templates import (
                label_template_service,
            )

            # laid out for the label size set in the label editor (not fixed dots)
            zpl = label_template_service.barcode_zpl(job.barcode, job.text)
        zebra_printer.send_to_printer(
            zpl, _require_ip(printer), printer.port, options.copies, timeout=5
        )

    def ping(self, printer: Printer) -> None:
        tcp_ping(printer)


class DocumentBackend:
    """Regular network printer: PDF sent over IPP (CUPS) or to the raw (9100) port"""

    options_model = DocumentOptions
    job_type = DocumentJob

    def send(
        self, printer: Printer, job: DocumentJob, options: DocumentOptions
    ) -> None:
        if not job.content:
            raise ValueError("Document cannot be empty")
        ip = _require_ip(printer)
        if printer.protocol == DocumentProtocol.IPP:
            ipp.print_job(
                ip,
                printer.port,
                printer.queue,
                job.content,
                job_name=job.name,
                copies=options.copies,
                duplex=options.duplex,
            )
            return
        if options.pjl:
            payload = self._pjl_wrap(job.content, options)
            copies = 1  # the header makes the printer do the copies
        else:
            payload, copies = job.content, options.copies
        zebra_printer.send_to_printer(payload, ip, printer.port, copies, timeout=10)

    def ping(self, printer: Printer) -> None:
        tcp_ping(printer)

    @staticmethod
    def _pjl_wrap(content: bytes, options: DocumentOptions) -> bytes:
        uel = b"\x1b%-12345X"
        header = (
            uel
            + b"@PJL\r\n"
            + f"@PJL SET COPIES={options.copies}\r\n".encode()
            + f"@PJL SET DUPLEX={'ON' if options.duplex else 'OFF'}\r\n".encode()
            + b"@PJL ENTER LANGUAGE=PDF\r\n"
        )
        return header + content + uel + b"@PJL EOJ\r\n" + uel


# duck typed: every value follows the PrintBackend protocol
BACKENDS: dict[str, Any] = {
    PrinterType.ZEBRA.value: ZebraBackend(),
    PrinterType.DOCUMENT.value: DocumentBackend(),
}

# which printer type serves which job
JOB_PRINTER_TYPE: dict[type, str] = {
    BarcodeJob: PrinterType.ZEBRA.value,
    ZplJob: PrinterType.ZEBRA.value,
    DocumentJob: PrinterType.DOCUMENT.value,
}


def get_backend(printer_type: str) -> PrintBackend:  # noqa: D103
    return BACKENDS[printer_type]
