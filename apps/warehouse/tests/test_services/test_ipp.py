import struct
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from apps.warehouse.core.services.printing import ipp
from apps.warehouse.core.services.printing.backends import DocumentJob
from apps.warehouse.core.services.printing.service import execute_job
from apps.warehouse.tests.factories.printer import DocumentPrinterFactory

URLOPEN = "apps.warehouse.core.services.printing.ipp.urllib.request.urlopen"


def _response(status: int) -> MagicMock:
    resp = MagicMock()
    resp.read.return_value = struct.pack(">BBHI", 2, 0, status, 1) + b"\x03"
    resp.__enter__.return_value = resp
    return resp


@pytest.mark.parametrize(
    ("queue", "expected"),
    [("", "ipp/print"), ("/printers/x", "printers/x"), (" printers/y ", "printers/y")],
)
def test_normalize_queue(queue, expected):
    assert ipp.normalize_queue(queue) == expected


def test_request_encoding():
    data = ipp.build_print_job("ipp://h:631/p", b"%PDF", copies=3, duplex=True)

    assert data[:4] == b"\x02\x00\x00\x02"  # IPP 2.0, Print-Job
    assert b"attributes-charset" in data and b"application/pdf" in data
    assert b"two-sided-long-edge" in data
    assert struct.pack(">i", 3) in data
    assert data.endswith(b"\x03%PDF")


def test_one_sided_by_default():
    assert b"one-sided" in ipp.build_print_job("ipp://h/p", b"x")


def test_print_job_posts_to_queue():
    with patch(URLOPEN, return_value=_response(0)) as urlopen:
        ipp.print_job("10.0.0.5", 631, "printers/office", b"%PDF", copies=2)

    request = urlopen.call_args.args[0]
    assert request.full_url == "http://10.0.0.5:631/printers/office"
    assert request.get_header("Content-type") == "application/ipp"


@pytest.mark.parametrize("status", [0x0400, 0x0405, 0x0500])
def test_rejected_job_raises(status):
    with patch(URLOPEN, return_value=_response(status)):
        with pytest.raises(ConnectionError, match="rejected"):
            ipp.print_job("10.0.0.5", 631, "", b"x")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (urllib.error.HTTPError("u", 404, "nf", {}, None), ConnectionError),  # type: ignore[arg-type]
        (urllib.error.URLError("refused"), ConnectionError),
        (TimeoutError(), TimeoutError),
    ],
)
def test_transport_errors(error, expected):
    with patch(URLOPEN, side_effect=error):
        with pytest.raises(expected):
            ipp.print_job("10.0.0.5", 631, "", b"x")


def test_garbage_response_raises():
    resp = MagicMock()
    resp.read.return_value = b"x"
    resp.__enter__.return_value = resp
    with patch(URLOPEN, return_value=resp):
        with pytest.raises(ConnectionError, match="Invalid IPP"):
            ipp.print_job("10.0.0.5", 631, "", b"x")


def test_document_backend_uses_ipp_not_raw_socket(db):
    printer = DocumentPrinterFactory(protocol="ipp", port=631, queue="printers/office")
    with (
        patch("apps.warehouse.core.zebra_printer.send_to_printer") as raw,
        patch(URLOPEN, return_value=_response(0)) as urlopen,
    ):
        execute_job(
            printer.code,
            DocumentJob(b"%PDF", "inv"),
            {"copies": 2, "duplex": True, "pjl": True},
        )

    raw.assert_not_called()
    assert urlopen.call_args.args[0].full_url.endswith(":631/printers/office")
    assert b"two-sided-long-edge" in urlopen.call_args.args[0].data
