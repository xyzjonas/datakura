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


def _layout(target: str = "goods_receipt") -> dict:
    return default_layout(LabelTarget(target)).model_dump(mode="json")


# --- permissions -------------------------------------------------------------

ENDPOINTS = [
    ("get", ""),
    ("get", "/goods_receipt"),
    ("put", "/goods_receipt"),
    ("delete", "/goods_receipt"),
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


# --- targets / get / save / reset --------------------------------------------


def test_list_targets(admin_client) -> None:
    data = admin_client.get(URL).json()["data"]

    assert [t["target"] for t in data] == TARGETS
    assert [t["label"] for t in data] == ["Příjemka", "Výdejka"]
    assert all(t["is_default"] for t in data)


@pytest.mark.parametrize("target", TARGETS)
def test_get_returns_default_layout_and_catalog(admin_client, target) -> None:
    response = admin_client.get(f"{URL}/{target}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["is_default"] is True
    assert data["layout"] == _layout(target)
    offered = {f["key"] for f in data["catalog"]["fields"]}
    assert {"product_code", "product_name", "norm", "origin_country"} <= offered
    # the default layout only uses attributes the catalog offers
    used = {
        field["key"] for line in ("top", "middle") for field in data["layout"][line]
    }
    assert used <= offered


def test_get_unknown_target_is_a_validation_error(admin_client) -> None:
    assert admin_client.get(f"{URL}/offer").status_code == 422


def test_save_get_and_reset(admin_client) -> None:
    layout = _layout()
    layout["page"]["width_mm"] = 76
    layout["bottom"] = []

    saved = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

    assert saved.status_code == 200
    assert saved.json()["data"]["is_default"] is False
    loaded = admin_client.get(f"{URL}/goods_receipt").json()["data"]
    assert loaded["layout"]["page"]["width_mm"] == 76
    assert loaded["layout"]["bottom"] == []
    # the other label is untouched
    assert admin_client.get(f"{URL}/issue_note").json()["data"]["is_default"] is True

    reset = admin_client.delete(f"{URL}/goods_receipt")

    assert reset.json()["data"]["is_default"] is True
    assert reset.json()["data"]["layout"] == _layout()
    assert not LabelTemplate.objects.exists()


@pytest.mark.parametrize(
    "mutate, status",
    [
        (lambda lay: lay["top"][0].update(key="nope"), 422),  # unknown attribute
        (lambda lay: lay["page"].update(width_mm=5), 422),
        (lambda lay: lay["page"].update(dpi=100), 422),
        (lambda lay: lay["page"].update(margin_mm=30), 422),  # no room left
        (lambda lay: lay["top"][0].update(barcode=True), 422),  # barcode on a text line
        (lambda lay: lay["middle"][0].update(parts=[{"key": "norm"}], key=""), 422),
        (lambda lay: lay["top"][0].update(font_size=2), 422),
        (lambda lay: lay["top"][0].update(text="x" * 201), 422),
        (
            lambda lay: lay.update(top=[{"key": "", "text": ""}]),
            422,
        ),  # neither key nor text
    ],
)
def test_save_rejects_invalid_layouts(admin_client, mutate, status) -> None:
    layout = _layout()
    mutate(layout)

    response = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

    assert response.status_code == status
    assert not LabelTemplate.objects.exists()


def test_save_accepts_a_label_without_lines(admin_client) -> None:
    layout = {"page": _layout()["page"], "top": [], "middle": [], "bottom": []}

    response = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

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
    layout["top"] = [{"text": "Draft", "show_label": False}]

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
    layout["top"] = [{"text": "x" * 150, "show_label": False}]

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
    layout["top"] = [{"key": "nope"}]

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
    layout["top"] = [{"text": "Draft", "show_label": False}]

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


def test_save_and_preview_several_lines_per_section(admin_client, receipt_code) -> None:
    layout = _layout()
    layout["top"] = [{"text": "One", "show_label": False}, {"text": "Two"}]
    layout["bottom"] = [{"text": "Three"}]

    saved = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})
    preview = _send(
        admin_client,
        "post",
        f"{URL}/goods_receipt/preview",
        {"record_code": receipt_code, "item_index": 1},
    )

    assert saved.status_code == 200, saved.json()
    assert [f["text"] for f in saved.json()["data"]["layout"]["top"]] == ["One", "Two"]
    zpl = preview.json()["data"]["zpl"]
    assert zpl.index("One") < zpl.index("Two") < zpl.index("Three")


def test_legacy_single_line_layout_is_accepted(admin_client) -> None:
    layout = _layout()
    layout["top"] = {"text": "Old style"}
    layout["bottom"] = None

    response = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

    assert response.status_code == 200, response.json()
    saved = response.json()["data"]["layout"]
    assert [f["text"] for f in saved["top"]] == ["Old style"]
    assert saved["bottom"] == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda lay: lay.update(top=[{"text": "x"}] * 7),  # too many lines
        lambda lay: lay.update(top=[{"text": "ok"}, {"key": "x", "barcode": True}]),
        lambda lay: lay.update(middle=[{"key": "norm"}, {"parts": [{"key": "norm"}]}]),
    ],
    ids=["too many", "barcode outside the middle", "composite in the middle"],
)
def test_save_rejects_bad_lines_among_several(admin_client, mutate) -> None:
    layout = _layout()
    mutate(layout)

    response = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

    assert response.status_code == 422


@pytest.mark.parametrize("target", TARGETS)
def test_label_catalog_offers_the_base_unit_amount(admin_client, target) -> None:
    res = _send(admin_client, "get", f"{URL}/{target}")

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
    layout[section] = [{"key": "logo", "show_label": False, **options}]
    return layout


@pytest.mark.parametrize("target", TARGETS)
def test_label_catalog_offers_the_logo(admin_client, target) -> None:
    fields = admin_client.get(f"{URL}/{target}").json()["data"]["catalog"]["fields"]

    assert {"key": "logo", "label": "Logo"} in fields


@pytest.mark.parametrize("section", ["top", "middle", "bottom"])
def test_save_accepts_the_logo_in_any_section(admin_client, section) -> None:
    layout = _with_logo_line(section)

    response = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

    assert response.status_code == 200
    assert response.json()["data"]["layout"][section][0]["key"] == "logo"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda layout: layout["top"].__setitem__(
            0,
            {
                "show_label": False,
                "parts": [{"key": "logo"}, {"key": "amount"}],
            },
        ),
        lambda layout: layout["middle"].__setitem__(
            0, {"key": "logo", "barcode": True, "show_label": False}
        ),
        lambda layout: layout["top"].__setitem__(
            0, {"key": "logo", "barcode": True, "show_label": False}
        ),
    ],
    ids=["composite", "middle-barcode", "top-barcode"],
)
def test_save_rejects_a_logo_as_part_of_composite_or_barcode(
    admin_client, mutate
) -> None:
    layout = _layout()
    mutate(layout)

    response = _send(admin_client, "put", f"{URL}/goods_receipt", {"layout": layout})

    assert response.status_code == 422
    assert not LabelTemplate.objects.exists()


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
