from typing import Any
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import ObjectDoesNotExist
from ninja.testing import TestClient

from apps.warehouse.api.routes.printers import routes
from apps.warehouse.core.exceptions import ApiBaseException, NotFoundException
from apps.warehouse.tests.factories.printer import (
    DocumentPrinterFactory,
    PrinterFactory,
)
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from apps.warehouse.models.printer import Printer, UserAppSettings
from apps.warehouse.tests.factories.order import (
    InvoiceFactory,
    OutboundCalculationFactory,
    OutboundOrderFactory,
)
from apps.warehouse.core.schemas.document_templates import LayoutFieldSchema
from apps.warehouse.core.services.label_templates import default_layout
from apps.warehouse.models.label_template import LabelGate, LabelTarget
from apps.warehouse.tests.factories.label_template import (
    create_label,
    create_printer,
)
from apps.warehouse.models.warehouse import InboundWarehouseOrder
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseOrderOutFactory,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def test_get_printers_with_search(db, client) -> None:
    Printer.objects.create(code="ZEBRA-01", description="Zebra warehouse")
    Printer.objects.create(code="OFFICE-01", description="Office laser")

    res = client.get("/?search_term=zebra")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 1
    assert data[0]["code"] == "ZEBRA-01"


@pytest.mark.parametrize(
    ("printer_type", "expected"),
    [("zebra", ["Z"]), ("document", ["D"]), (None, ["D", "Z"])],
)
def test_get_printers_filtered_by_type(db, client, printer_type, expected) -> None:
    PrinterFactory(code="Z")
    DocumentPrinterFactory(code="D")

    res = client.get("/" if printer_type is None else f"/?printer_type={printer_type}")

    assert [p["code"] for p in res.json()["data"]] == expected


def test_get_printers_unknown_type_rejected(db, client) -> None:
    assert client.get("/?printer_type=plotter").status_code == 422


def test_create_printer(db, client) -> None:
    res = client.post(
        "/",
        json={
            "code": "ZEBRA-02",
            "description": "Packing table printer",
        },
    )

    assert res.status_code == 200
    assert res.json()["data"]["code"] == "ZEBRA-02"
    assert res.json()["data"]["description"] == "Packing table printer"


def test_update_printer(db, client) -> None:
    printer = Printer.objects.create(code="OLD-01", description="Old printer")

    res = client.put(
        f"/{printer.code}",
        json={
            "code": "NEW-01",
            "description": "New printer",
        },
    )

    assert res.status_code == 200
    printer.refresh_from_db()
    assert printer.code == "NEW-01"
    assert printer.description == "New printer"


def test_delete_printer_unassigns_default_printer(db, client) -> None:
    printer = Printer.objects.create(code="ZEBRA-03", description="Delete me")
    settings_obj = UserAppSettings.objects.create(
        user=User.objects.create_user(username="printer-delete-user"),
        default_barcode_printer=printer,
    )
    printer_code = printer.code

    res = client.delete(f"/{printer_code}")

    assert res.status_code == 200
    settings_obj.refresh_from_db()
    assert settings_obj.default_barcode_printer is None
    assert not Printer.objects.filter(code=printer_code).exists()


ZEBRA_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"
RAW_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"


def test_create_document_printer_with_defaults(db, client) -> None:
    res = client.post(
        "/",
        json={
            "code": "OFFICE",
            "ip": "10.0.0.9",
            "printer_type": "document",
            "defaults": {"copies": 2, "duplex": True, "label_width": 99},
        },
    )

    assert res.status_code == 200, res.json()
    data = res.json()["data"]
    assert data["printer_type"] == "document"
    assert data["defaults"]["duplex"] is True
    # zebra-only option is dropped for a document printer
    assert Printer.objects.get(code="OFFICE").defaults == {"copies": 2, "duplex": True}


def test_create_ipp_document_printer(db, client) -> None:
    res = client.post(
        "/",
        json={
            "code": "CUPS",
            "ip": "10.0.0.9",
            "port": 631,
            "printer_type": "document",
            "protocol": "ipp",
            "queue": " printers/office ",
        },
    )

    assert res.status_code == 200, res.json()
    assert res.json()["data"]["protocol"] == "ipp"
    assert Printer.objects.get(code="CUPS").queue == "printers/office"


def test_zebra_printer_ignores_protocol_and_queue(db, client) -> None:
    client.post("/", json={"code": "ZZ", "protocol": "ipp", "queue": "printers/x"})

    printer = Printer.objects.get(code="ZZ")
    assert (printer.protocol, printer.queue) == ("raw", "")


def test_invalid_protocol_rejected(db, client) -> None:
    res = client.post(
        "/", json={"code": "X", "printer_type": "document", "protocol": "lpd"}
    )
    assert res.status_code == 422


def test_create_printer_defaults_to_zebra_with_unknown_status(db, client) -> None:
    res = client.post("/", json={"code": "Z"})

    data = res.json()["data"]
    assert (data["printer_type"], data["status"]) == ("zebra", "unknown")


@pytest.mark.parametrize(
    "body",
    [
        {"code": "X", "printer_type": "plotter"},
        {"code": "X", "port": 0},
        {"code": "X", "port": 70000},
        {"code": "X", "defaults": {"copies": 0}},
        {"code": "X", "defaults": {"module_width": 99}},
    ],
)
def test_create_printer_validation(db, client, body) -> None:
    assert client.post("/", json=body).status_code == 422


def test_create_duplicate_code_rejected(db, client) -> None:
    PrinterFactory(code="DUP")
    with pytest.raises(ApiBaseException, match="already exists"):
        client.post("/", json={"code": "DUP"})


def test_update_resets_status_and_changes_type(db, client) -> None:
    printer: Printer = PrinterFactory(code="P1", status="online")  # type: ignore[assignment]

    res = client.put(
        "/P1", json={"code": "P1", "ip": "10.1.1.1", "printer_type": "document"}
    )

    assert res.status_code == 200, res.json()
    printer.refresh_from_db()
    assert (printer.printer_type, printer.status) == ("document", "unknown")


def test_update_unknown_printer_is_404(db, client) -> None:
    with pytest.raises(NotFoundException):
        client.put("/NOPE", json={"code": "NOPE"})


def test_print_barcode_with_explicit_printer_code_async(db, client) -> None:
    PrinterFactory(code="ZEBRA-PRT", ip="10.0.0.1", defaults={"copies": 3})

    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        delay.return_value.id = "abc"
        res = client.post(
            "/print?printer_code=ZEBRA-PRT",
            json={"barcode": "WMS-001", "text": "Hello"},
        )

    assert res.status_code == 200, res.json()
    assert res.json()["data"] == {
        "printer_code": "ZEBRA-PRT",
        "copies": 3,
        "queued": True,
        "job_id": "abc",
    }


def test_print_barcode_job_options_override_defaults(db, client) -> None:
    PrinterFactory(code="ZEBRA-PRT", defaults={"copies": 3})

    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        delay.return_value.id = "j"
        res = client.post(
            "/print?printer_code=ZEBRA-PRT",
            json={"barcode": "A", "options": {"copies": 1, "label_width": 300}},
        )

    assert res.status_code == 200
    assert delay.call_args.args[2]["copies"] == 1
    assert delay.call_args.args[2]["label_width"] == 300


def test_print_barcode_falls_back_to_user_default_printer(db, client, user) -> None:
    printer: Printer = PrinterFactory(code="ZEBRA-DEFAULT", ip="10.0.0.2")  # type: ignore[assignment]
    UserAppSettings.objects.create(user=user, default_barcode_printer=printer)

    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        delay.return_value.id = "j"
        res = client.post("/print", json={"barcode": "WMS-002"})

    assert res.status_code == 200
    assert res.json()["data"]["printer_code"] == "ZEBRA-DEFAULT"
    delay.assert_called_once()


@pytest.mark.parametrize(
    "body", [{"barcode": "A", "options": {"copies": 0}}, {"text": "no barcode"}]
)
def test_print_barcode_validation(db, client, body) -> None:
    PrinterFactory(code="Z")
    assert client.post("/print?printer_code=Z", json=body).status_code == 422


def test_print_barcode_no_printer_raises(db, client) -> None:
    with pytest.raises(ApiBaseException, match="No printer specified"):
        client.post("/print", json={"barcode": "WMS-003"})


def test_print_barcode_on_document_printer_rejected(db, client) -> None:
    DocumentPrinterFactory(code="OFFICE")
    with pytest.raises(ApiBaseException, match="cannot print"):
        client.post("/print?printer_code=OFFICE", json={"barcode": "A"})


def test_print_document_uploads_pdf_to_document_default(db, user) -> None:
    printer: Printer = DocumentPrinterFactory()  # type: ignore[assignment]
    UserAppSettings.objects.create(user=user, default_document_printer=printer)
    client = Client()
    client.force_login(user)

    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        delay.return_value.id = "j1"
        res = client.post(
            "/api/v1/printers/print/document?copies=2&duplex=true",
            {"file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 test")},
        )

    assert res.status_code == 200, res.content
    code, job, options, audit = delay.call_args.args
    assert audit is None  # only record prints are audited
    assert code == printer.code
    assert job["type"] == "document"
    assert (options["copies"], options["duplex"]) == (2, True)


def test_print_document_without_default_is_400(db, user) -> None:
    client = Client()
    client.force_login(user)

    res = client.post(
        "/api/v1/printers/print/document",
        {"file": SimpleUploadedFile("a.pdf", b"%PDF")},
    )

    assert res.status_code == 400
    assert "no default document printer" in res.json()["error"]["exception"]


def test_print_document_empty_file_is_400(db, user) -> None:
    printer = DocumentPrinterFactory()
    client = Client()
    client.force_login(user)

    res = client.post(
        f"/api/v1/printers/print/document?printer_code={printer.code}",
        {"file": SimpleUploadedFile("a.pdf", b"")},
    )

    assert res.status_code == 400


@pytest.mark.parametrize(
    ("factory", "send"),
    [(PrinterFactory, ZEBRA_SEND), (DocumentPrinterFactory, RAW_SEND)],
)
def test_test_print_sends_synchronously(db, client, factory, send) -> None:
    printer = factory()

    with patch(send) as mock_send:
        res = client.post(f"/{printer.code}/test-print")

    assert res.status_code == 200, res.json()
    assert res.json()["data"]["queued"] is False
    mock_send.assert_called_once()


def test_test_print_unreachable_printer_is_502(db, client) -> None:
    printer = PrinterFactory()
    with patch(ZEBRA_SEND, side_effect=ConnectionError("down")):
        with pytest.raises(ApiBaseException) as exc:
            client.post(f"/{printer.code}/test-print")
    assert exc.value.http_status == 502


def test_ping_endpoint_updates_status(db, client) -> None:
    printer = PrinterFactory()
    with patch(
        "apps.warehouse.core.services.printing.backends.tcp_ping",
        side_effect=ConnectionError("refused"),
    ):
        res = client.post(f"/{printer.code}/ping")

    data = res.json()["data"]
    assert (data["status"], data["status_error"]) == ("offline", "refused")
    assert data["status_checked_at"] is not None


def test_ping_unknown_printer_404(db, client) -> None:
    with pytest.raises(NotFoundException):
        client.post("/NOPE/ping")


def test_check_status_pings_all(db, client) -> None:
    PrinterFactory(), DocumentPrinterFactory()
    with patch("apps.warehouse.core.services.printing.backends.tcp_ping"):
        res = client.post("/check-status")

    assert [p["status"] for p in res.json()["data"]] == ["online", "online"]


def test_settings_roundtrip(db, client) -> None:
    assert client.get("/settings").json()["data"] == {
        "status_check_enabled": True,
        "status_check_interval_minutes": 5,
    }

    res = client.put(
        "/settings",
        json={"status_check_enabled": False, "status_check_interval_minutes": 30},
    )

    assert res.status_code == 200
    assert client.get("/settings").json()["data"]["status_check_interval_minutes"] == 30


@pytest.mark.parametrize("minutes", [0, -5, 1441])
def test_settings_interval_validation(db, client, minutes) -> None:
    res = client.put(
        "/settings",
        json={"status_check_enabled": True, "status_check_interval_minutes": minutes},
    )
    assert res.status_code == 422


def test_discover_marks_configured_printers(db, client) -> None:
    PrinterFactory(ip="192.168.5.7", port=9100)
    with patch(
        "apps.warehouse.core.services.printers.discover_printers",
        return_value=["192.168.5.7", "192.168.5.8"],
    ):
        res = client.get("/discover?network=192.168.5.0/24")

    assert res.json()["data"] == [
        {"ip": "192.168.5.7", "port": 9100, "configured": True},
        {"ip": "192.168.5.8", "port": 9100, "configured": False},
    ]


def test_discover_rejects_public_network(db, client) -> None:
    with pytest.raises(ApiBaseException):
        client.get("/discover?network=8.8.8.0/24")


def test_job_status(db, client) -> None:
    with patch("apps.warehouse.core.services.printing.service.AsyncResult") as result:
        result.return_value.state = "FAILURE"
        result.return_value.result = ConnectionError("printer down")
        res = client.get("/jobs/j1")

    assert res.json()["data"] == {
        "job_id": "j1",
        "state": "failure",
        "error": "printer down",
    }


RENDER = (
    "apps.warehouse.core.services.document_templates."
    "document_template_service.render_record_pdf"
)


RECORD_FACTORIES = {
    "delivery_note": OutboundOrderFactory,
    "outbound_order": OutboundOrderFactory,
    "offer": OutboundCalculationFactory,
    "issue_note": WarehouseOrderOutFactory,
    "goods_receipt": InboundWarehouseOrderFactory,
    "outbound_invoice": InvoiceFactory,
}


@pytest.mark.parametrize("target", list(RECORD_FACTORIES))
def test_print_record_renders_template_and_sends_to_document_default(
    db, user, target
) -> None:
    printer: Printer = DocumentPrinterFactory()  # type: ignore[assignment]
    UserAppSettings.objects.create(user=user, default_document_printer=printer)
    record: Any = RECORD_FACTORIES[target](code="OP-1")
    client = Client()
    client.force_login(user)

    with (
        patch(RENDER, return_value=b"%PDF-rendered") as render,
        patch("apps.warehouse.tasks.print_job.delay") as delay,
    ):
        delay.return_value.id = "j"
        res = client.post(
            "/api/v1/printers/print/record",
            data={"target": target, "record_code": "OP-1"},
            content_type="application/json",
        )

    assert res.status_code == 200, res.content
    assert render.call_args.args[:2] == (target, "OP-1")
    code, job, _, audit = delay.call_args.args
    assert code == printer.code and job["type"] == "document"
    assert (audit["pk"], audit["user_id"]) == (record.pk, user.pk)


def test_print_record_explicit_printer(db, user) -> None:
    printer: Printer = DocumentPrinterFactory()  # type: ignore[assignment]
    WarehouseOrderOutFactory(code="X")
    client = Client()
    client.force_login(user)

    with (
        patch(RENDER, return_value=b"%PDF"),
        patch("apps.warehouse.tasks.print_job.delay") as delay,
    ):
        delay.return_value.id = "j"
        res = client.post(
            f"/api/v1/printers/print/record?printer_code={printer.code}",
            data={"target": "issue_note", "record_code": "X"},
            content_type="application/json",
        )

    assert res.status_code == 200
    assert res.json()["data"]["printer_code"] == printer.code


def test_print_record_without_printer_does_not_render(db, user) -> None:
    client = Client()
    client.force_login(user)

    with patch(RENDER) as render:
        res = client.post(
            "/api/v1/printers/print/record",
            data={"target": "issue_note", "record_code": "X"},
            content_type="application/json",
        )

    assert res.status_code == 400
    render.assert_not_called()


def test_print_record_barcode_printer_rejected(db, user) -> None:
    zebra = PrinterFactory()
    client = Client()
    client.force_login(user)

    with patch(RENDER) as render:
        res = client.post(
            f"/api/v1/printers/print/record?printer_code={zebra.code}",
            data={"target": "issue_note", "record_code": "X"},
            content_type="application/json",
        )

    assert res.status_code == 400
    render.assert_not_called()


@pytest.mark.parametrize(
    "body", [{"target": "nope", "record_code": "X"}, {"target": "issue_note"}]
)
def test_print_record_validation(db, user, body) -> None:
    client = Client()
    client.force_login(user)

    res = client.post(
        "/api/v1/printers/print/record", data=body, content_type="application/json"
    )

    assert res.status_code == 422


def test_print_record_unknown_record_404(db, user) -> None:
    printer: Printer = DocumentPrinterFactory()  # type: ignore[assignment]
    client = Client()
    client.force_login(user)

    with (
        patch(RENDER) as render,
        patch("apps.warehouse.tasks.print_job.delay") as delay,
    ):
        res = client.post(
            f"/api/v1/printers/print/record?printer_code={printer.code}",
            data={"target": "outbound_invoice", "record_code": "NOPE"},
            content_type="application/json",
        )

    assert res.status_code == 404
    render.assert_not_called()
    delay.assert_not_called()


# --- printing at a gate of the order flow --------------------------------------------


@pytest.fixture
def receipt(db) -> dict:
    """What identifies the one item of a goods receipt for a gate print"""
    product = StockProductFactory(code="SCR-100", name="Šroub")
    order = InboundWarehouseOrderFactory.create_complete(product=product)
    return {"record_code": order.code, "item_id": order.order_items.get().pk}


def _gate_print(client, query: str = "", **body):
    body = {"barcode": "BC-1", "gate": "goods_receipt", **body}
    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        delay.return_value.id = "j"
        res = client.post(f"/print{query}", json=body)
    return res, delay


def _queued_zpl(delay) -> str:
    return delay.call_args.args[1]["zpl"]


def test_print_at_gate_uses_the_default_layout_without_a_label(
    db, client, user, receipt
) -> None:
    printer: Printer = create_printer(code="USER-DEFAULT")  # type: ignore[assignment]
    UserAppSettings.objects.create(user=user, default_barcode_printer=printer)

    res, delay = _gate_print(client, **receipt)

    assert res.status_code == 200, res.json()
    assert res.json()["data"]["printer_code"] == "USER-DEFAULT"
    assert ">:SCR-100" in _queued_zpl(delay)


def test_print_at_gate_uses_the_label_and_printer_of_the_gate(
    db, client, user, receipt
) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Interní sklad")]]
    gate_printer = create_printer(code="GATE-PRINTER")
    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )
    create_label(layout=layout.model_dump(mode="json"), printer=gate_printer)

    res, delay = _gate_print(client, **receipt)

    assert res.json()["data"]["printer_code"] == "GATE-PRINTER"
    assert "Interní sklad" in _queued_zpl(delay)


def test_explicit_printer_wins_over_the_printer_of_the_gate(
    db, client, receipt
) -> None:
    create_label(printer=create_printer(code="GATE-PRINTER"))
    create_printer(code="EXPLICIT")

    res, _ = _gate_print(client, "?printer_code=EXPLICIT", **receipt)

    assert res.json()["data"]["printer_code"] == "EXPLICIT"


def test_label_of_another_gate_is_not_used(db, client, user, receipt) -> None:
    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )
    layout = default_layout(LabelTarget.ISSUE_NOTE)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Expedice")]]
    create_label(target=LabelTarget.ISSUE_NOTE, layout=layout.model_dump(mode="json"))

    _, delay = _gate_print(client, **receipt)

    assert "Expedice" not in _queued_zpl(delay)


def test_production_receipt_gate_uses_its_own_label(db, client, user, receipt) -> None:
    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Výroba")]]
    create_label(
        name="Production",
        layout=layout.model_dump(mode="json"),
        gate=LabelGate.PRODUCTION_RECEIPT,
    )
    layout.sections[0].columns = [[LayoutFieldSchema(text="Sklad")]]
    create_label(layout=layout.model_dump(mode="json"))

    _, production = _gate_print(client, gate="production_receipt", **receipt)
    _, plain = _gate_print(client, gate="goods_receipt", **receipt)

    assert "Výroba" in _queued_zpl(production)
    assert "Sklad" not in _queued_zpl(production)
    assert "Sklad" in _queued_zpl(plain)
    assert "Výroba" not in _queued_zpl(plain)


def test_production_receipt_gate_without_a_label_uses_the_default_layout(
    db, client, user, receipt
) -> None:
    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Sklad")]]
    create_label(layout=layout.model_dump(mode="json"))  # goods receipt gate only

    res, delay = _gate_print(client, gate="production_receipt", **receipt)

    assert res.status_code == 200, res.json()
    assert "Sklad" not in _queued_zpl(delay)
    assert ">:SCR-100" in _queued_zpl(delay)


@pytest.fixture
def production_receipt(receipt) -> dict:
    """The receipt of a production request instead of a purchase order"""
    InboundWarehouseOrder.objects.filter(code=receipt["record_code"]).update(
        order=None, manufacturing_order=ManufacturingOrderFactory()
    )
    return receipt


def _label_with_top(text: str, gate: str | None) -> None:
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[0].columns = [[LayoutFieldSchema(text=text)]]
    create_label(layout=layout.model_dump(mode="json"), gate=gate)


@pytest.mark.parametrize(
    "gate, expected, other",
    [
        ("production_receipt", "Z vyroby", "Z nakupu"),
        ("goods_receipt", "Z nakupu", "Z vyroby"),
    ],
)
def test_production_receipts_print_the_label_of_their_own_gate(
    db, client, user, production_receipt, gate, expected, other
) -> None:
    """A production receipt uses the production gate label, if there is one; a label
    of the purchase gate is never used for it (and vice versa: see next test)."""
    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )
    _label_with_top(expected, gate)

    _, delay = _gate_print(client, **production_receipt)

    assert (expected in _queued_zpl(delay)) == (gate == "production_receipt")
    assert other not in _queued_zpl(delay)


def test_production_receipt_uses_the_printer_of_the_production_gate(
    db, client, user, production_receipt
) -> None:
    create_label(gate="goods_receipt", printer=create_printer(code="PURCHASE"))
    create_label(
        name="Production",
        gate="production_receipt",
        printer=create_printer(code="PRODUCTION"),
    )

    res, _ = _gate_print(client, **production_receipt)

    assert res.json()["data"]["printer_code"] == "PRODUCTION"


def test_purchase_receipt_ignores_the_production_gate(
    db, client, user, receipt
) -> None:
    _label_with_top("Z vyroby", "production_receipt")
    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )

    _, delay = _gate_print(client, **receipt)

    assert "Z vyroby" not in _queued_zpl(delay)


@pytest.mark.parametrize(
    "body, status",
    [
        ({"record_code": None}, 400),  # gate without a record
        ({"item_id": None}, 400),  # gate without an item
        ({"gate": None}, 400),  # record without a gate
        ({"gate": "nowhere"}, 422),
        ({"record_code": "NOPE-1"}, 404),
        ({"item_id": 999_999}, 404),
    ],
)
def test_print_at_gate_input_errors(db, client, receipt, body, status) -> None:
    create_printer(code="Z")
    body = {**receipt, **body}

    with patch("apps.warehouse.tasks.print_job.delay") as delay:
        try:
            code = _gate_print(client, "?printer_code=Z", **body)[0].status_code
        except ApiBaseException as exc:  # raised through the test client
            code = exc.http_status
        except ObjectDoesNotExist:  # mapped to 404 by the API's handler
            code = 404

    assert code == status
    delay.assert_not_called()


def test_print_at_gate_needs_a_label_printer(db, client, receipt) -> None:
    with pytest.raises(ApiBaseException, match="No printer specified"):
        _gate_print(client, **receipt)


def test_print_at_the_issue_note_gate_picks_the_item_by_id(db, client, user) -> None:
    from apps.warehouse.tests.factories.customer import CustomerFactory
    from apps.warehouse.tests.factories.order import OutboundOrderItemFactory
    from apps.warehouse.tests.factories.warehouse import (
        OutboundWarehouseOrderItemFactory,
    )

    UserAppSettings.objects.create(
        user=user, default_barcode_printer=create_printer(code="USER-DEFAULT")
    )
    product = StockProductFactory(code="NUT-7", name="Matice")
    order = OutboundOrderFactory.it(customer=CustomerFactory(), currency="CZK")
    note = WarehouseOrderOutFactory.it(order=order)
    items = [
        OutboundWarehouseOrderItemFactory.it(
            warehouse_order=note,
            source_order_item=OutboundOrderItemFactory(
                order=order, stock_product=product
            ),
        )
        for _ in range(2)
    ]
    layout = default_layout(LabelTarget.ISSUE_NOTE)
    layout.sections[0].columns = [[LayoutFieldSchema(text="Expedice")]]
    create_label(target=LabelTarget.ISSUE_NOTE, layout=layout.model_dump(mode="json"))

    res, delay = _gate_print(
        client, gate="issue_note", record_code=note.code, item_id=items[1].pk
    )

    assert res.status_code == 200, res.json()
    assert "Expedice" in _queued_zpl(delay)
    missing = items[1].pk + 1000
    with pytest.raises(NotFoundException):
        _gate_print(client, gate="issue_note", record_code=note.code, item_id=missing)
