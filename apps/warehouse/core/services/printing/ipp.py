"""Minimal IPP (Internet Printing Protocol) client - just Print-Job, which is what
CUPS and most network printers need (they do not listen on the raw 9100 port)."""

from __future__ import annotations

import socket
import struct
import urllib.error
import urllib.request

PRINT_JOB = 0x0002
_END = 0x03
_STATUS_SUCCESS_MAX = 0x00FF  # successful-ok .. successful-ok-conflicting-attributes
DEFAULT_QUEUE = "ipp/print"


def normalize_queue(queue: str) -> str:
    return (queue or DEFAULT_QUEUE).strip().lstrip("/")


def _attr(tag: int, name: str, value: bytes) -> bytes:
    n = name.encode()
    return struct.pack(">BH", tag, len(n)) + n + struct.pack(">H", len(value)) + value


def build_print_job(
    printer_uri: str,
    document: bytes,
    *,
    job_name: str = "document",
    copies: int = 1,
    duplex: bool = False,
    request_id: int = 1,
) -> bytes:
    body = struct.pack(">BBHI", 2, 0, PRINT_JOB, request_id)
    body += b"\x01"  # operation attributes
    body += _attr(0x47, "attributes-charset", b"utf-8")
    body += _attr(0x48, "attributes-natural-language", b"en")
    body += _attr(0x45, "printer-uri", printer_uri.encode())
    body += _attr(0x42, "requesting-user-name", b"datakura")
    body += _attr(0x42, "job-name", job_name.encode("utf-8"))
    body += _attr(0x49, "document-format", b"application/pdf")
    body += b"\x02"  # job attributes
    body += _attr(0x21, "copies", struct.pack(">i", copies))
    sides = b"two-sided-long-edge" if duplex else b"one-sided"
    body += _attr(0x44, "sides", sides)
    body += bytes([_END])
    return body + document


def parse_status(response: bytes) -> int:
    if len(response) < 8:
        raise ConnectionError("Invalid IPP response")
    return struct.unpack(">H", response[2:4])[0]


def print_job(
    ip: str,
    port: int,
    queue: str,
    document: bytes,
    *,
    job_name: str = "document",
    copies: int = 1,
    duplex: bool = False,
    timeout: int = 15,
) -> None:
    """Sends a PDF to an IPP printer. Raises ConnectionError / TimeoutError."""
    path = normalize_queue(queue)
    payload = build_print_job(
        f"ipp://{ip}:{port}/{path}",
        document,
        job_name=job_name,
        copies=copies,
        duplex=duplex,
    )
    request = urllib.request.Request(
        f"http://{ip}:{port}/{path}",
        data=payload,
        headers={"Content-Type": "application/ipp"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            status = parse_status(response.read())
    except socket.timeout, TimeoutError:
        raise TimeoutError(f"IPP request to {ip}:{port} timed out") from None
    except urllib.error.HTTPError as exc:
        raise ConnectionError(
            f"IPP printer {ip}:{port}/{path} answered HTTP {exc.code}"
        ) from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ConnectionError(
            f"Failed to reach IPP printer {ip}:{port}: {exc}"
        ) from exc
    if status > _STATUS_SUCCESS_MAX:
        raise ConnectionError(f"IPP printer rejected the job (status 0x{status:04x})")
