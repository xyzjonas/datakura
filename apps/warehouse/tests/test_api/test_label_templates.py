from io import BytesIO
from typing import cast

from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from PIL import Image

from apps.warehouse.core.services.label_templates import default_layout
from apps.warehouse.core.services.settings import settings_service
from apps.warehouse.models.label_template import LabelTarget, LabelTemplate
from apps.warehouse.models.printer import Printer, UserAppSettings
from apps.warehouse.tests.factories.label_template import LabelTemplateFactory
from apps.warehouse.tests.factories.printer import (
    DocumentPrinterFactory,
    PrinterFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import InboundWarehouseOrderFactory

URL = "/api/v1/label-templates"
TARGETS = [t.value for t in LabelTarget]


@pytest.fixture
def admin_client(db) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


@pytest.fixture
def receipt_code(db) -> str:
    product = StockProductFactory(code="SCR-100", name="Šroub")
    return InboundWarehouseOrderFactory.create_complete(product=product).code


def _send(client: Client, method: str, url: str, body: dict | None = None):
    return getattr(client, method)(
        url, data=body or {}, content_type="application/json"
    )


def _lines(layout: dict, section: int, column: int = 0) -> list:
    """The lines of a column of a section of the (JSON) layout, to be edited in place."""
    return layout["sections"][section]["columns"][column]


def _layout(target: str = "goods_receipt") -> dict:
    return default_layout(LabelTarget(target)).model_dump(mode="json")


# --- permissions -------------------------------------------------------------

ENDPOINTS = [
    ("get", ""),
    ("post", ""),
    ("get", "/targets"),
    ("get", "/gates"),
    ("get", "/1"),
    ("put", "/1"),
    ("delete", "/1"),
    ("get", "/goods_receipt/records"),
    ("get", "/goods_receipt/records/X/items"),
    ("post", "/goods_receipt/preview"),
    ("post", "/goods_receipt/test-print"),
]


@pytest.mark.parametrize("method, path", ENDPOINTS)
def test_anonymous_is_unauthorized(db, method, path) -> None:
    assert _send(Client(), method, f"{URL}{path}").status_code == 401


@pytest.mark.parametrize("method, path", ENDPOINTS)
def test_regular_user_is_forbidden(db, method, path) -> None:
    client = Client()
    client.force_login(cast(User, UserFactory()))

    assert _send(client, method, f"{URL}{path}").status_code == 403


# --- targets / gates / create / get / save / delete --------------------------


def _create(client, **body):
    body = {"name": "Label", "target": "goods_receipt", **body}
    return _send(client, "post", URL, body)


def _save(client, label_id: int, layout: dict, **body):
    body = {"name": "Label", "layout": layout, **body}
    return _send(client, "put", f"{URL}/{label_id}", body)


@pytest.fixture
def label_id(admin_client) -> int:
    return _create(admin_client, gate="goods_receipt").json()["data"]["id"]


def test_list_targets_and_gates(admin_client) -> None:
    targets = admin_client.get(f"{URL}/targets").json()["data"]
    gates = admin_client.get(f"{URL}/gates").json()["data"]

    assert [t["target"] for t in targets] == TARGETS
    assert [t["label"] for t in targets] == ["Příjemka", "Výdejka"]
    assert [(g["gate"], g["target"], g["label_id"]) for g in gates] == [
        ("goods_receipt", "goods_receipt", None),
        ("production_receipt", "goods_receipt", None),
        ("issue_note", "issue_note", None),
    ]


def test_gates_show_their_label(admin_client, label_id) -> None:
    gates = {g["gate"]: g for g in admin_client.get(f"{URL}/gates").json()["data"]}

    assert gates["goods_receipt"]["label_id"] == label_id
    assert gates["goods_receipt"]["label_name"] == "Label"
    assert gates["issue_note"]["label_id"] is None


def test_no_labels_at_first(admin_client) -> None:
    assert admin_client.get(URL).json()["data"] == []


@pytest.mark.parametrize("target", TARGETS)
def test_create_returns_default_layout_and_catalog(admin_client, target) -> None:
    response = _create(admin_client, target=target)

    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    assert (data["name"], data["target"], data["gate"]) == ("Label", target, None)
    assert data["layout"] == _layout(target)
    offered = {f["key"] for f in data["catalog"]["fields"]}
    assert {"product_code", "product_name", "norm", "origin_country"} <= offered
    # the default layout only uses attributes the catalog offers
    used = {
        field["key"]
        for section in data["layout"]["sections"][:2]
        for field in section["columns"][0]
    }
    assert used <= offered


@pytest.mark.parametrize(
    "body, status",
    [
        ({"name": ""}, 422),
        ({"name": "x" * 101}, 422),
        ({"name": "   "}, 422),
        ({"target": "offer"}, 422),
        ({"gate": "nowhere"}, 422),
        ({"target": "issue_note", "gate": "goods_receipt"}, 422),  # not its document
        ({"target": "issue_note", "gate": "production_receipt"}, 422),
        ({"printer_code": "NOPE"}, 404),
    ],
)
def test_create_input_errors(admin_client, body, status) -> None:
    assert _create(admin_client, **body).status_code == status
    assert not LabelTemplate.objects.exists()


def test_create_with_a_document_printer_is_rejected(admin_client) -> None:
    printer = DocumentPrinterFactory()

    assert _create(admin_client, printer_code=printer.code).status_code == 422


def test_create_with_a_layout(admin_client) -> None:
    layout = _layout()
    layout["page"]["width_mm"] = 76

    data = _create(admin_client, layout=layout).json()["data"]

    assert data["layout"]["page"]["width_mm"] == 76


def test_duplicate_name_is_rejected(admin_client) -> None:
    assert _create(admin_client, name="Same").status_code == 200

    assert _create(admin_client, name="same").status_code == 422
    assert LabelTemplate.objects.count() == 1


def test_list_and_get(admin_client, label_id) -> None:
    _create(admin_client, name="Another")

    listed = admin_client.get(URL).json()["data"]
    loaded = admin_client.get(f"{URL}/{label_id}").json()["data"]

    assert [(x["name"], x["gate"]) for x in listed] == [
        ("Another", None),
        ("Label", "goods_receipt"),
    ]
    assert listed[1]["gate_label"] == "Příjemka - interní štítek"
    assert listed[1]["target_label"] == "Příjemka"
    assert loaded["id"] == label_id
    assert loaded["layout"] == _layout()


def test_get_unknown_label_is_404(admin_client) -> None:
    assert admin_client.get(f"{URL}/999").status_code == 404


def test_save_get_and_delete(admin_client, label_id) -> None:
    layout = _layout()
    layout["page"]["width_mm"] = 76
    _lines(layout, 2)[:] = []
    printer = PrinterFactory()

    saved = _save(
        admin_client,
        label_id,
        layout,
        name="Renamed",
        gate="goods_receipt",
        printer_code=printer.code,
    )

    assert saved.status_code == 200, saved.json()
    assert saved.json()["data"]["printer_code"] == printer.code
    loaded = admin_client.get(f"{URL}/{label_id}").json()["data"]
    assert loaded["name"] == "Renamed"
    assert loaded["layout"]["page"]["width_mm"] == 76
    assert _lines(loaded["layout"], 2) == []

    deleted = admin_client.delete(f"{URL}/{label_id}")

    assert deleted.status_code == 200
    assert not LabelTemplate.objects.exists()
    assert admin_client.delete(f"{URL}/{label_id}").status_code == 404


def test_save_can_unassign_the_gate_and_the_printer(admin_client, label_id) -> None:
    saved = _save(admin_client, label_id, _layout(), gate=None, printer_code=None)

    assert saved.json()["data"]["gate"] is None
    assert saved.json()["data"]["printer_code"] is None


def test_choosing_a_gate_takes_it_from_the_other_label(admin_client, label_id) -> None:
    other = _create(admin_client, name="Other").json()["data"]["id"]

    _save(admin_client, other, _layout(), name="Other", gate="goods_receipt")

    assert LabelTemplate.objects.get(pk=other).gate == "goods_receipt"
    assert LabelTemplate.objects.get(pk=label_id).gate is None


def test_a_goods_receipt_label_can_be_used_at_the_production_receipt_gate(
    admin_client, label_id
) -> None:
    saved = _save(admin_client, label_id, _layout(), gate="production_receipt")

    assert saved.status_code == 200
    assert LabelTemplate.objects.get(pk=label_id).gate == "production_receipt"


def test_save_to_a_gate_of_another_document_is_rejected(admin_client, label_id) -> None:
    saved = _save(admin_client, label_id, _layout(), gate="issue_note")

    assert saved.status_code == 422
    assert LabelTemplate.objects.get(pk=label_id).gate == "goods_receipt"


def test_save_unknown_label_is_404(admin_client) -> None:
    assert _save(admin_client, 999, _layout()).status_code == 404


@pytest.mark.parametrize(
    "mutate, status",
    [
        (lambda lay: _lines(lay, 0)[0].update(key="nope"), 422),  # unknown attribute
        (lambda lay: lay["page"].update(width_mm=5), 422),
        (lambda lay: lay["page"].update(dpi=100), 422),
        (lambda lay: lay["page"].update(margin_mm=30), 422),  # no room left
        (  # barcode inside a composite
            lambda lay: _lines(lay, 0).__setitem__(
                0, {"parts": [{"key": "norm", "barcode": True}]}
            ),
            422,
        ),
        (lambda lay: _lines(lay, 1)[0].update(parts=[{"key": "norm"}], key=""), 422),
        (lambda lay: _lines(lay, 0)[0].update(font_size=2), 422),
        (lambda lay: _lines(lay, 0)[0].update(text="x" * 201), 422),
        (
            lambda lay: _lines(lay, 0).__setitem__(0, {"key": "", "text": ""}),
            422,
        ),  # neither key nor text
        (lambda lay: lay["sections"].extend([{"columns": [[]]}] * 10), 422),  # 13
        (lambda lay: lay["sections"][0].update(columns=[[], [], []]), 422),  # 3 cols
        (lambda lay: lay["sections"][0].update(columns=[]), 422),
        (lambda lay: lay["sections"][0].update(align="justify"), 422),
        (lambda lay: lay["page"].update(valign="center"), 422),
    ],
)
def test_save_rejects_invalid_layouts(admin_client, label_id, mutate, status) -> None:
    layout = _layout()
    mutate(layout)

    response = _save(admin_client, label_id, layout)

    assert response.status_code == status
    assert LabelTemplate.objects.get(pk=label_id).layout == _layout()


def test_save_accepts_a_label_without_lines(admin_client, label_id) -> None:
    layout = {"page": _layout()["page"], "sections": []}

    response = _save(admin_client, label_id, layout)

    assert response.status_code == 200


# --- records / items ---------------------------------------------------------


def test_records_and_items(admin_client, receipt_code) -> None:
    records = admin_client.get(f"{URL}/goods_receipt/records").json()["data"]
    assert receipt_code in {r["code"] for r in records}
    assert admin_client.get(f"{URL}/issue_note/records").json()["data"] == []

    items = admin_client.get(f"{URL}/goods_receipt/records/{receipt_code}/items")

    assert items.json()["data"] == [{"index": 1, "label": "SCR-100 - Šroub"}]


def test_records_search(admin_client, receipt_code) -> None:
    found = admin_client.get(f"{URL}/goods_receipt/records", {"q": receipt_code})
    missed = admin_client.get(f"{URL}/goods_receipt/records", {"q": "zzz-none"})

    assert [r["code"] for r in found.json()["data"]] == [receipt_code]
    assert missed.json()["data"] == []


def test_items_of_unknown_record_is_404(admin_client) -> None:
    assert (
        admin_client.get(f"{URL}/goods_receipt/records/NOPE/items").status_code == 404
    )


# --- preview -----------------------------------------------------------------


def test_preview_of_the_saved_layout(admin_client, receipt_code) -> None:
    LabelTemplateFactory(target=LabelTarget.GOODS_RECEIPT)

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["svg"].startswith("<svg")
    assert data["width_dots"] == 799 and data["height_dots"] == 400
    assert data["warnings"] == []
    assert "^FD>:SCR-100^FS" in data["zpl"]


def test_preview_of_a_draft_layout(admin_client, receipt_code) -> None:
    layout = _layout()
    layout["page"].update(width_mm=50, height_mm=30, dpi=300)
    _lines(layout, 0)[:] = [{"text": "Draft", "show_label": False}]

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": layout},
    )

    data = response.json()["data"]
    assert (data["width_dots"], data["height_dots"]) == (591, 354)
    assert "Draft" in data["svg"] and "Draft" in data["zpl"]
    assert not LabelTemplate.objects.exists()  # a preview never saves


def test_preview_reports_problems_without_failing(admin_client, receipt_code) -> None:
    layout = _layout()
    layout["page"].update(width_mm=20, height_mm=15)  # too small
    _lines(layout, 0)[:] = [{"text": "x" * 150, "show_label": False}]

    data = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": layout},
    ).json()["data"]

    warnings = " ".join(data["warnings"])
    assert "zkrácen" in warnings
    assert "nevejde na výšku" in warnings


@pytest.mark.parametrize(
    "body, status",
    [
        ({"record_code": "NOPE", "item_index": 1}, 404),
        ({"record_code": "{code}", "item_index": 99}, 404),
        ({"record_code": "{code}", "item_index": 0}, 404),
        ({"record_code": "{code}"}, 422),
        ({"item_index": 1}, 422),
        ({"record_code": "{code}", "item_index": "x"}, 422),
    ],
)
def test_preview_input_errors(admin_client, receipt_code, body, status) -> None:
    body = {
        k: v.format(code=receipt_code) if isinstance(v, str) else v
        for k, v in body.items()
    }

    response = _send(admin_client, "post", f"{URL}/goods_receipt/preview", body)

    assert response.status_code == status


def test_preview_with_an_invalid_draft_is_rejected(admin_client, receipt_code) -> None:
    layout = _layout()
    _lines(layout, 0)[:] = [{"key": "nope"}]

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": layout},
    )

    assert response.status_code == 422


# --- test print ----------------------------------------------------------------

RAW_SEND = "apps.warehouse.core.zebra_printer.send_to_printer"


def test_test_print_sends_the_draft_layout_once(admin_client, receipt_code) -> None:
    printer = PrinterFactory(ip="10.1.1.1", defaults={"copies": 5})
    layout = _layout()
    layout["page"].update(width_mm=60, height_mm=30, dpi=203)
    _lines(layout, 0)[:] = [{"text": "Draft", "show_label": False}]

    with patch(RAW_SEND) as send:
        response = _send(
            admin_client,
            "post",
            f"{URL}/goods_receipt/test-print?printer_code={printer.code}",
            {"record_code": receipt_code, "item_index": 1, "layout": layout},
        )

    assert response.status_code == 200, response.json()
    assert response.json()["data"]["printer_code"] == printer.code
    zpl, ip, _, copies = send.call_args.args
    assert (ip, copies) == ("10.1.1.1", 1)  # a test is a single label
    assert "^PW480" in zpl and "^LL240" in zpl  # 60x30 mm, not the saved size
    assert "Draft" in zpl
    assert not LabelTemplate.objects.exists()


def test_test_print_of_the_saved_layout_uses_the_default_printer(
    admin_client, receipt_code
) -> None:
    printer: Printer = PrinterFactory()  # type: ignore[assignment]
    user = User.objects.get(is_superuser=True)
    UserAppSettings.objects.create(user=user, default_barcode_printer=printer)

    with patch(RAW_SEND) as send:
        response = _send(
            admin_client,
            "post",
            f"{URL}/goods_receipt/test-print",
            {"record_code": receipt_code, "item_index": 1},
        )

    assert response.status_code == 200
    assert "^FD>:SCR-100^FS" in send.call_args.args[0]


@pytest.mark.parametrize(
    "printer_factory, status",
    [(None, 400), (DocumentPrinterFactory, 400)],
    ids=["no printer", "document printer"],
)
def test_test_print_needs_a_label_printer(
    admin_client, receipt_code, printer_factory, status
) -> None:
    query = f"?printer_code={printer_factory().code}" if printer_factory else ""

    with patch(RAW_SEND) as send:
        response = _send(
            admin_client,
            "post",
            f"{URL}/goods_receipt/test-print{query}",
            {"record_code": receipt_code, "item_index": 1},
        )

    assert response.status_code == status
    send.assert_not_called()


@pytest.mark.parametrize(
    "body, status",
    [
        ({"record_code": "NOPE", "item_index": 1}, 404),
        ({"record_code": "{code}", "item_index": 99}, 404),
        ({"item_index": 1}, 422),
    ],
)
def test_test_print_input_errors(admin_client, receipt_code, body, status) -> None:
    printer = PrinterFactory()
    body = {
        k: v.format(code=receipt_code) if isinstance(v, str) else v
        for k, v in body.items()
    }

    with patch(RAW_SEND) as send:
        response = _send(
            admin_client,
            "post",
            f"{URL}/goods_receipt/test-print?printer_code={printer.code}",
            body,
        )

    assert response.status_code == status
    send.assert_not_called()


def test_test_print_connection_error_is_a_bad_gateway(
    admin_client, receipt_code
) -> None:
    printer = PrinterFactory()

    with patch(RAW_SEND, side_effect=ConnectionError("down")):
        response = _send(
            admin_client,
            "post",
            f"{URL}/goods_receipt/test-print?printer_code={printer.code}",
            {"record_code": receipt_code, "item_index": 1},
        )

    assert response.status_code == 502


def test_save_and_preview_several_lines_per_section(
    admin_client, label_id, receipt_code
) -> None:
    layout = _layout()
    _lines(layout, 0)[:] = [{"text": "One", "show_label": False}, {"text": "Two"}]
    _lines(layout, 2)[:] = [{"text": "Three"}]

    saved = _save(admin_client, label_id, layout, gate="goods_receipt")
    preview = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1},
    )

    assert saved.status_code == 200, saved.json()
    assert [f["text"] for f in _lines(saved.json()["data"]["layout"], 0)] == [
        "One",
        "Two",
    ]
    zpl = preview.json()["data"]["zpl"]
    assert zpl.index("One") < zpl.index("Two") < zpl.index("Three")


def test_legacy_single_line_layout_is_accepted(admin_client, label_id) -> None:
    layout = _layout()
    layout = {"page": layout["page"]}
    layout.update(top={"text": "Old style"}, bottom=None)

    response = _save(admin_client, label_id, layout)

    assert response.status_code == 200, response.json()
    saved = response.json()["data"]["layout"]
    assert [f["text"] for f in _lines(saved, 0)] == ["Old style"]
    assert len(saved["sections"]) == 1


@pytest.mark.parametrize(
    "mutate",
    [
        lambda lay: _lines(lay, 0).__iadd__([{"text": "x"}] * 7),  # too many lines
        lambda lay: _lines(lay, 0).extend([{"key": "x", "barcode": True}] * 2),
        lambda lay: _lines(lay, 1).append(
            {"parts": [{"key": "norm"}], "barcode": True}
        ),
        lambda lay: lay["sections"].append(
            {"columns": [[{"key": "product_code", "barcode": True}], []]}
        ),
    ],
    ids=["too many", "bad barcode key", "barcoded composite", "barcode in 2 columns"],
)
def test_save_rejects_bad_lines_among_several(admin_client, label_id, mutate) -> None:
    layout = _layout()
    mutate(layout)

    response = _save(admin_client, label_id, layout)

    assert response.status_code == 422


@pytest.mark.parametrize("target", TARGETS)
def test_label_catalog_offers_the_base_unit_amount(admin_client, target) -> None:
    created = _create(admin_client, target=target).json()["data"]
    res = _send(admin_client, "get", f"{URL}/{created['id']}")

    offered = {f["key"] for f in res.json()["data"]["catalog"]["fields"]}
    assert {"base_amount", "base_unit"} <= offered


# --- logo --------------------------------------------------------------------


def _png(color=(0, 0, 0, 255)) -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGBA", (80, 40), color).save(buffer, format="PNG")
    return SimpleUploadedFile("l.png", buffer.getvalue(), content_type="image/png")


@pytest.fixture
def logo(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings_service.set_logo(_png())


def _with_logo_line(section: str = "top", **options) -> dict:
    layout = _layout()
    _lines(layout, {"top": 0, "middle": 1, "bottom": 2}[section])[:] = [
        {"key": "logo", "show_label": False, **options}
    ]
    return layout


@pytest.mark.parametrize("target", TARGETS)
def test_label_catalog_offers_the_logo(admin_client, target) -> None:
    created = _create(admin_client, target=target).json()["data"]
    fields = admin_client.get(f"{URL}/{created['id']}").json()["data"]["catalog"][
        "fields"
    ]

    assert {"key": "logo", "label": "Logo", "is_qr": False} in fields


@pytest.mark.parametrize("section", ["top", "middle", "bottom"])
def test_save_accepts_the_logo_in_any_section(admin_client, label_id, section) -> None:
    layout = _with_logo_line(section)

    response = _save(admin_client, label_id, layout)

    assert response.status_code == 200
    saved = response.json()["data"]["layout"]
    assert (
        _lines(saved, {"top": 0, "middle": 1, "bottom": 2}[section])[0]["key"] == "logo"
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda layout: _lines(layout, 0).__setitem__(
            0,
            {
                "show_label": False,
                "parts": [{"key": "logo"}, {"key": "amount"}],
            },
        ),
        lambda layout: _lines(layout, 1).__setitem__(
            0, {"key": "logo", "barcode": True, "show_label": False}
        ),
        lambda layout: _lines(layout, 0).__setitem__(
            0, {"key": "logo", "barcode": True, "show_label": False}
        ),
    ],
    ids=["composite", "middle-barcode", "top-barcode"],
)
def test_save_rejects_a_logo_as_part_of_composite_or_barcode(
    admin_client, label_id, mutate
) -> None:
    layout = _layout()
    mutate(layout)
    before = LabelTemplate.objects.get(pk=label_id).layout

    response = _save(admin_client, label_id, layout)

    assert response.status_code == 422
    assert LabelTemplate.objects.get(pk=label_id).layout == before


def test_preview_prints_the_logo_bitmap(admin_client, receipt_code, logo) -> None:
    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {
            "record_code": receipt_code,
            "item_index": 1,
            "layout": _with_logo_line(font_size=20),
        },
    )

    data = response.json()["data"]
    assert response.status_code == 200
    assert "^GFA," in data["zpl"]
    assert "<path" in data["svg"]
    assert data["warnings"] == []


def test_preview_without_a_logo_warns_and_still_renders(
    admin_client, receipt_code, settings, tmp_path
) -> None:
    settings.MEDIA_ROOT = tmp_path

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": _with_logo_line()},
    )

    data = response.json()["data"]
    assert response.status_code == 200
    assert "^GFA" not in data["zpl"]
    assert any("Logo" in w for w in data["warnings"])


def test_preview_of_a_transparent_logo_is_blank(
    admin_client, receipt_code, settings, tmp_path
) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings_service.set_logo(_png((0, 0, 0, 0)))

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": _with_logo_line()},
    )

    assert response.status_code == 200
    assert "<path" in response.json()["data"]["svg"]
    assert 'd=""' in response.json()["data"]["svg"]


def test_test_print_sends_the_logo(admin_client, receipt_code, logo) -> None:
    printer = PrinterFactory(ip="10.1.1.1")

    with patch(RAW_SEND) as send:
        response = _send(
            admin_client,
            "post",
            f"{URL}/goods_receipt/test-print?printer_code={printer.code}",
            {"record_code": receipt_code, "item_index": 1, "layout": _with_logo_line()},
        )

    assert response.status_code == 200, response.json()
    assert "^GFA," in send.call_args.args[0]


# --- two columns + new attributes --------------------------------------------


def _columns_layout() -> dict:
    layout = _layout()
    layout["sections"][0] = {
        "columns": [
            layout["sections"][0]["columns"][0],
            [{"text": "R1"}, {"key": "product_code"}],
        ],
        "align": "between",
    }
    layout["sections"][2]["columns"].append([{"key": "external_code"}])
    return layout


def test_two_column_layout_round_trips(admin_client, label_id) -> None:
    layout = _columns_layout()

    saved = _save(admin_client, label_id, layout)

    assert saved.status_code == 200, saved.json()
    loaded = admin_client.get(f"{URL}/{label_id}").json()["data"]["layout"]
    assert loaded["sections"][0]["align"] == "between"
    assert [line["text"] for line in _lines(loaded, 0, 1)][0] == "R1"
    assert _lines(loaded, 2, 1)[0]["key"] == "external_code"


def _legacy_layout() -> dict:
    """A layout as saved before the sections: fixed top / middle / bottom."""
    layout = _layout()
    top, middle, bottom = (_lines(layout, i) for i in range(3))
    return {
        "page": {**layout["page"], "align": "left"},
        "top": top,
        "middle": middle,
        "bottom": bottom,
    }


def test_legacy_layout_is_converted_to_sections(admin_client, label_id) -> None:
    legacy = _legacy_layout()

    assert _save(admin_client, label_id, legacy).status_code == 200

    loaded = admin_client.get(f"{URL}/{label_id}").json()["data"]["layout"]
    assert [s["align"] for s in loaded["sections"]] == ["left"] * 3
    assert [len(s["columns"]) for s in loaded["sections"]] == [1, 1, 1]
    assert _lines(loaded, 1) == _lines(_layout(), 1)
    assert loaded["page"]["valign"] == "between"


def test_legacy_two_column_layout_is_converted(admin_client, label_id) -> None:
    legacy = _legacy_layout()
    legacy.update(
        top_columns=True,
        top_right=[{"text": "R1"}],
        bottom_columns=False,
        bottom_right=[{"text": "ignored"}],
    )

    assert _save(admin_client, label_id, legacy).status_code == 200

    loaded = admin_client.get(f"{URL}/{label_id}").json()["data"]["layout"]
    assert [len(s["columns"]) for s in loaded["sections"]] == [2, 1, 1]
    assert _lines(loaded, 0, 1)[0]["text"] == "R1"


@pytest.mark.parametrize(
    "mutate",
    [
        # barcode in a two column section
        lambda lay: _lines(lay, 0, 1).append({"key": "product_code", "barcode": True}),
        # more lines than a column may have
        lambda lay: _lines(lay, 0, 1).extend([{"text": "x"}] * 7),
        # unknown attribute
        lambda lay: _lines(lay, 0, 1).__setitem__(0, {"key": "nope"}),
        # logo inside a composite of a right column
        lambda lay: _lines(lay, 0, 1).__setitem__(
            0, {"key": "", "parts": [{"key": "logo"}, {"key": "norm"}]}
        ),
    ],
)
def test_invalid_two_column_layouts_are_rejected(
    admin_client, label_id, mutate
) -> None:
    layout = _columns_layout()
    mutate(layout)

    response = _save(admin_client, label_id, layout)

    assert response.status_code in (400, 422)
    assert LabelTemplate.objects.get(pk=label_id).layout == _layout()


def test_a_full_right_column_is_accepted(admin_client, label_id) -> None:
    layout = _columns_layout()
    _lines(layout, 0, 1)[:] = [{"text": "x"}] * 6

    assert _save(admin_client, label_id, layout).status_code == 200


def test_preview_of_a_two_column_draft(admin_client, receipt_code) -> None:
    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": _columns_layout()},
    )

    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    assert "R1" in data["zpl"] and "R1" in data["svg"]


@pytest.mark.parametrize("valign", ["top", "middle", "bottom", "between"])
def test_preview_honours_the_vertical_alignment(
    admin_client, receipt_code, valign
) -> None:
    layout = _layout()
    layout["page"]["valign"] = valign

    response = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1, "layout": layout},
    )

    assert response.status_code == 200, response.json()
    assert "Šroub" in response.json()["data"]["zpl"]


@pytest.mark.parametrize("target", ["goods_receipt", "issue_note"])
def test_catalog_offers_external_code_and_certification(admin_client, target) -> None:
    created = _create(admin_client, name="Cat", target=target)

    keys = {f["key"] for f in created.json()["data"]["catalog"]["fields"]}

    assert {"external_code", "certification"} <= keys


def test_save_accepts_a_barcode_in_any_single_column_section(
    admin_client, label_id
) -> None:
    layout = _layout()
    _lines(layout, 0)[:] = [{"key": "product_code", "barcode": True}]
    layout["sections"].append({"columns": [[{"key": "product_name", "barcode": True}]]})
    layout["sections"].append({"columns": [[{"text": "x"}], [{"text": "y"}]]})

    response = _save(admin_client, label_id, layout)

    assert response.status_code == 200, response.json()
