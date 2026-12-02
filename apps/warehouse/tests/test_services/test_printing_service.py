import re
from unittest.mock import patch

import pytest

from apps.warehouse.core.exceptions import ApiBaseException, NotFoundException
from apps.warehouse.core.schemas.printer import PrintOptionsSchema
from apps.warehouse.core.services.printing.backends import (
    BarcodeJob,
    DocumentJob,
    ZplJob,
)
from apps.warehouse.core.services.printing.service import (
    decode_job,
    encode_job,
    printing_service,
    resolve_options,
)
from apps.warehouse.models.printer import PrinterStatus
from apps.warehouse.core.services.label_templates import default_layout
from apps.warehouse.models.label_template import LabelTarget
from apps.warehouse.tests.factories.label_template import LabelTemplateFactory
from apps.warehouse.tasks import check_printers_status, print_job
from apps.warehouse.tests.factories.printer import (
    DocumentPrinterFactory,
    PrinterFactory,
    UserAppSettingsFactory,
)

ZEBRA_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"
RAW_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"


def test_barcode_explicit_printer_in_process(db, user):
    printer = PrinterFactory(ip="10.20.30.40")
    with patch(ZEBRA_SEND) as send:
        result = printing_service.print_barcode(
            user,
            "WMS-001",
            text="Hello",
            printer_code=printer.code,
            options=PrintOptionsSchema(copies=2),
            run_async=False,
        )

    send.assert_called_once()
    zpl, ip, port, copies = send.call_args.args
    assert (ip, port, copies) == ("10.20.30.40", 9100, 2)
    # laid out for the label of the label editor (100x50 mm at 203 dpi by default)
    assert "^PW799" in zpl
    assert "^LL400" in zpl
    assert "^FDHello^FS" in zpl
    assert "WMS-001" in zpl
    assert (result.printer_code, result.copies, result.queued) == (
        printer.code,
        2,
        False,
    )


def test_barcode_uses_user_default_printer(db, user):
    settings_obj = UserAppSettingsFactory(user=user)
    with patch(ZEBRA_SEND) as send:
        result = printing_service.print_barcode(user, "X", run_async=False)

    send.assert_called_once()
    assert result.printer_code == settings_obj.default_barcode_printer.code


def test_document_uses_document_default_not_barcode_default(db, user):
    UserAppSettingsFactory(user=user)  # only a barcode default exists
    with pytest.raises(ApiBaseException, match="no default document printer"):
        printing_service.print_document(user, b"%PDF", run_async=False)

    doc = DocumentPrinterFactory()
    user.warehouse_app_settings.default_document_printer = doc
    user.warehouse_app_settings.save()
    with patch(RAW_SEND) as send:
        result = printing_service.print_document(user, b"%PDF", run_async=False)
    assert result.printer_code == doc.code
    send.assert_called_once_with(b"%PDF", doc.ip, 9100, 1, timeout=10)


def test_no_printer_and_no_default_raises(db, user):
    with pytest.raises(ApiBaseException, match="No printer specified") as exc:
        printing_service.print_barcode(user, "X", run_async=False)
    assert exc.value.http_status == 400


def test_unknown_printer_raises_not_found(db, user):
    with pytest.raises(NotFoundException):
        printing_service.print_barcode(user, "X", printer_code="NOPE", run_async=False)


@pytest.mark.parametrize("kind", ["barcode", "document"])
def test_printer_of_wrong_type_is_rejected(db, user, kind):
    if kind == "barcode":
        code = DocumentPrinterFactory().code
        call = lambda: printing_service.print_barcode(  # noqa: E731
            user, "X", printer_code=code, run_async=False
        )
    else:
        code = PrinterFactory().code
        call = lambda: printing_service.print_document(  # noqa: E731
            user, b"%PDF", printer_code=code, run_async=False
        )
    with pytest.raises(ApiBaseException, match="cannot print") as exc:
        call()
    assert exc.value.http_status == 400


def test_printer_without_ip_raises(db, user):
    printer = PrinterFactory(ip=None)
    with pytest.raises(ApiBaseException, match="no IP address"):
        printing_service.print_barcode(
            user, "X", printer_code=printer.code, run_async=False
        )


@pytest.mark.parametrize("copies", [0, -1, 101])
def test_invalid_copies_raises(db, user, copies):
    printer = PrinterFactory()
    with pytest.raises(ApiBaseException, match="copies") as exc:
        printing_service.print_barcode(
            user,
            "X",
            printer_code=printer.code,
            options=PrintOptionsSchema.model_construct(copies=copies),
            run_async=False,
        )
    assert exc.value.http_status == 400


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ConnectionError("boom"), 502),
        (TimeoutError("slow"), 502),
        (ValueError("bad"), 400),
    ],
)
def test_send_errors_map_to_http_status(db, user, error, status):
    printer = PrinterFactory()
    with patch(ZEBRA_SEND, side_effect=error):
        with pytest.raises(ApiBaseException) as exc:
            printing_service.print_barcode(
                user, "X", printer_code=printer.code, run_async=False
            )
    assert exc.value.http_status == status


@pytest.mark.parametrize("barcode", ["", None])
def test_empty_barcode_raises(db, user, barcode):
    with pytest.raises(ApiBaseException, match="cannot be empty"):
        printing_service.print_barcode(user, barcode or "", run_async=False)


def test_empty_document_raises(db, user):
    with pytest.raises(ApiBaseException, match="cannot be empty"):
        printing_service.print_document(user, b"", run_async=False)


def test_options_layering_job_over_printer_over_builtin(db):
    printer = PrinterFactory(defaults={"copies": 3, "label_width": 800})

    assert resolve_options(printer)["copies"] == 3
    resolved = resolve_options(printer, PrintOptionsSchema(copies=5))
    assert (resolved["copies"], resolved["label_width"], resolved["label_length"]) == (
        5,
        800,
        400,
    )


def test_options_foreign_to_the_type_are_ignored(db):
    printer = DocumentPrinterFactory(defaults={"duplex": True})
    resolved = resolve_options(printer, PrintOptionsSchema(label_width=10, copies=2))
    assert resolved == {"copies": 2, "duplex": True, "pjl": False}


def test_job_serialization_roundtrip():
    barcode = BarcodeJob("ABC", "txt")
    document = DocumentJob(b"%PDF-1.4\x00\xff", "invoice")
    zpl = ZplJob("^XA^XZ", "label")
    assert decode_job(encode_job(zpl)) == zpl
    assert decode_job(encode_job(barcode)) == barcode
    assert decode_job(encode_job(document)) == document


def test_async_is_the_default_and_goes_through_celery(db, user):
    printer = PrinterFactory()
    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        delay.return_value.id = "job-1"
        result = printing_service.print_barcode(
            user, "WMS-9", printer_code=printer.code
        )

    assert (result.queued, result.job_id) == (True, "job-1")
    code, job, options, audit = delay.call_args.args
    assert audit is None  # only record prints are audited
    assert code == printer.code
    assert job == {"type": "barcode", "barcode": "WMS-9", "text": ""}
    assert options["copies"] == 1


def test_print_job_task_delivers_document(db):
    printer = DocumentPrinterFactory()
    with patch(RAW_SEND) as send:
        print_job(
            printer.code,
            encode_job(DocumentJob(b"%PDF-data")),
            {"copies": 2, "duplex": False, "pjl": False},
        )
    send.assert_called_once_with(b"%PDF-data", printer.ip, 9100, 2, timeout=10)


def test_document_pjl_header_applies_copies_once(db):
    printer = DocumentPrinterFactory()
    with patch(RAW_SEND) as send:
        print_job(
            printer.code,
            encode_job(DocumentJob(b"%PDF-data")),
            {"copies": 4, "duplex": True, "pjl": True},
        )
    payload, _ip, _port, copies = send.call_args.args
    assert copies == 1
    assert b"@PJL SET COPIES=4" in payload
    assert b"@PJL SET DUPLEX=ON" in payload
    assert b"%PDF-data" in payload


def test_test_page_per_type(db):
    zebra, doc = PrinterFactory(), DocumentPrinterFactory()
    with patch(RAW_SEND) as send:
        printing_service.print_test_page(zebra.code)
        printing_service.print_test_page(doc.code)

    zebra_call, doc_call = send.call_args_list
    assert "DATAKURA-TEST" in zebra_call.args[0]
    assert doc_call.args[0].startswith(b"%PDF-")


def test_test_page_unknown_printer(db):
    with pytest.raises(NotFoundException):
        printing_service.print_test_page("NOPE")


@pytest.mark.parametrize(
    ("error", "status"),
    [(None, PrinterStatus.ONLINE), (ConnectionError("down"), PrinterStatus.OFFLINE)],
)
def test_ping_stores_status(db, error, status):
    printer = PrinterFactory()
    with patch(
        "apps.warehouse.core.services.printing.backends.tcp_ping", side_effect=error
    ):
        printing_service.ping(printer)

    printer.refresh_from_db()
    assert printer.status == status
    assert printer.status_checked_at is not None
    assert printer.status_error == (str(error) if error else "")


def test_check_task_updates_every_printer(db):
    up, down = PrinterFactory(), DocumentPrinterFactory()

    def fake_ping(printer, timeout=3):
        if printer.pk == down.pk:
            raise TimeoutError("timed out")

    with patch("apps.warehouse.core.services.printing.backends.tcp_ping", fake_ping):
        assert check_printers_status() == {"online": 1, "offline": 1}

    up.refresh_from_db()
    down.refresh_from_db()
    assert (up.status, down.status) == (PrinterStatus.ONLINE, PrinterStatus.OFFLINE)
    assert "timed out" in down.status_error


def test_ping_printer_without_ip_is_offline(db):
    printer = PrinterFactory(ip=None)
    printing_service.ping(printer)
    printer.refresh_from_db()
    assert printer.status == PrinterStatus.OFFLINE


@pytest.mark.parametrize(
    ("width_mm", "height_mm", "dpi", "print_width", "label_length"),
    [(60, 30, 203, 480, 240), (80, 50, 203, 639, 400), (60, 30, 300, 709, 354)],
)
def test_barcode_label_follows_the_saved_label_size(
    db, user, width_mm, height_mm, dpi, print_width, label_length
):
    """Regression: the label was printed at fixed 600x400 dots with a 50 dot font, so
    on a small label a half of it fell out of the paper."""
    layout = default_layout(LabelTarget.GOODS_RECEIPT).model_dump(mode="json")
    layout["page"].update(width_mm=width_mm, height_mm=height_mm, dpi=dpi)
    LabelTemplateFactory(target=LabelTarget.GOODS_RECEIPT, layout=layout)
    printer = PrinterFactory()

    with patch(ZEBRA_SEND) as send:
        printing_service.print_barcode(
            user, "WMS-001", "Premium Widget", printer.code, run_async=False
        )

    zpl = send.call_args.args[0]
    assert f"^PW{print_width}" in zpl and f"^LL{label_length}" in zpl
    blocks = [int(w) for w in re.findall(r"\^FB(\d+),", zpl)]
    assert blocks and all(w < print_width for w in blocks)  # inside the margins
