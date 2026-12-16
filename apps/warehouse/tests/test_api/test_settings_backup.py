import base64
import json
from decimal import Decimal
from io import BytesIO
from typing import Any, cast

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django_celery_beat.models import PeriodicTask
from PIL import Image

from apps.warehouse.core.services.snapshot_schedules import SNAPSHOT_TASK_NAME
from apps.warehouse.core.services.settings_backup import (
    SECTION_KEYS,
    settings_backup_service,
)
from apps.warehouse.models.customer import CustomerGroup
from apps.warehouse.models.document_template import DocumentTemplate
from apps.warehouse.models.label_template import LabelTemplate
from apps.warehouse.models.orders import BankAccount, InvoicePaymentMethod
from apps.warehouse.models.packaging import PackageType, UnitOfMeasure
from apps.warehouse.models.printer import Printer
from apps.warehouse.models.product import Norm, PriceGroup, ProductGroup, ProductType
from apps.warehouse.models.settings import (
    CurrencyRate,
    EmailAccount,
    EmailTemplate,
    GlobalSettings,
)
from apps.warehouse.models.shipping import ShippingType
from apps.warehouse.models.warehouse import Warehouse, WarehouseLocation
from apps.warehouse.tests.factories.customer import CustomerGroupFactory
from apps.warehouse.tests.factories.label_template import LabelTemplateFactory
from apps.warehouse.tests.factories.order import (
    BankAccountFactory,
    InvoicePaymentMethodFactory,
    ShippingTypeFactory,
)
from apps.warehouse.tests.factories.packaging import PackageTypeFactory
from apps.warehouse.tests.factories.printer import PrinterFactory
from apps.warehouse.tests.factories.product import (
    NormFactory,
    PriceGroupFactory,
    ProductGroupFactory,
)
from apps.warehouse.tests.factories.settings import (
    CurrencyRateFactory,
    EmailAccountFactory,
    EmailTemplateFactory,
    GlobalSettingsFactory,
)
from apps.warehouse.tests.factories.snapshot_schedule import SnapshotScheduleFactory
from apps.warehouse.tests.factories.units import UnitOfMeasureFactory
from apps.warehouse.tests.factories.user import UserFactory
from apps.warehouse.tests.factories.warehouse import (
    WarehouseFactory,
    WarehouseLocationFactory,
)

URL = "/api/v1/settings/backup"
ENDPOINTS = [("get", "export"), ("post", "preview"), ("post", "import")]

# every table the backup owns - used to compare "before" and "after"
TABLES = [
    CurrencyRate,
    UnitOfMeasure,
    PackageType,
    ProductType,
    ProductGroup,
    PriceGroup,
    Norm,
    CustomerGroup,
    BankAccount,
    InvoicePaymentMethod,
    Warehouse,
    WarehouseLocation,
    Printer,
    DocumentTemplate,
    LabelTemplate,
    EmailTemplate,
    PeriodicTask,
]


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def client(db) -> Client:
    client = Client()
    client.force_login(cast(User, UserFactory(superuser=True)))
    return client


def upload(content: bytes | dict) -> SimpleUploadedFile:
    if isinstance(content, dict):
        content = json.dumps(content).encode()
    return SimpleUploadedFile("settings.json", content, content_type="text/json")


def png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (30, 10), "red").save(buffer, format="PNG")
    return buffer.getvalue()


def export(client: Client) -> dict[str, Any]:
    response = client.get(f"{URL}/export")
    assert response.status_code == 200
    return response.json()["data"]


def post(client: Client, action: str, content: bytes | dict):
    return client.post(f"{URL}/{action}", {"file": upload(content)})


def counts() -> dict[str, int]:
    return {m.__name__: m.objects.count() for m in TABLES}


def fill() -> None:
    """One row of everything the backup covers"""
    GlobalSettingsFactory(
        minimum_item_value=Decimal("5"), code_sequence="monthly", base_currency="EUR"
    )
    CurrencyRateFactory(currency="EUR", rate=Decimal("25.5"))
    pieces = UnitOfMeasureFactory(name="KS")
    UnitOfMeasureFactory(name="100KS", base_uom=pieces, amount_of_base_uom=100)
    PackageTypeFactory(name="B0100", unit_of_measure=pieces)
    ProductType.objects.create(name="Service", non_physical=True, tax_rate=15)
    parent = ProductGroupFactory(name="Screws")
    ProductGroupFactory(name="Wood screws", parent=parent)
    PriceGroupFactory(code="VIP", name="VIP", discount_percent=Decimal("10"))
    a, b = NormFactory(code="84"), NormFactory(type="ISO", code="1207")
    a.equivalents.add(b)
    CustomerGroupFactory(code="B2B", name="Business")
    bank = BankAccountFactory(name="Main")
    InvoicePaymentMethodFactory(name="Transfer", bank_account=bank)
    ShippingTypeFactory(name="PPL", is_personal_pickup=False)
    warehouse = WarehouseFactory(name="Prague")
    WarehouseLocationFactory(code="A-01", warehouse=warehouse, is_putaway=True)
    printer = PrinterFactory(code="zebra-1", dpi=300)
    LabelTemplateFactory(name="Receipt label", printer=printer)
    DocumentTemplate.objects.create(target="offer", layout={"blocks": ["x"]})
    account = EmailAccountFactory(
        name="Main",
        host="smtp.example.com",
        from_email="a@b.cz",
        password="s3",
        default=True,
    )
    EmailTemplateFactory(gate="offer", subject="Hello {code}", account=account)
    SnapshotScheduleFactory(name="Monthly")


def wipe() -> None:
    for model in (
        LabelTemplate,
        WarehouseLocation,
        Warehouse,
        InvoicePaymentMethod,
        BankAccount,
        PackageType,
        Norm,
        ProductGroup,
        ProductType,
        PriceGroup,
        CustomerGroup,
        Printer,
        DocumentTemplate,
        EmailTemplate,
        CurrencyRate,
        ShippingType,
    ):
        model.objects.all().delete()
    PeriodicTask.objects.filter(task=SNAPSHOT_TASK_NAME).delete()
    UnitOfMeasure.objects.exclude(base_uom=None).delete()
    UnitOfMeasure.objects.all().delete()
    GlobalSettings.objects.all().delete()
    EmailAccount.objects.all().delete()


@pytest.mark.parametrize("method, action", ENDPOINTS)
def test_non_superuser_forbidden(db, method, action) -> None:
    client = Client()
    client.force_login(cast(User, UserFactory()))
    response = getattr(client, method)(f"{URL}/{action}")
    assert response.status_code == 403


@pytest.mark.parametrize("method, action", ENDPOINTS)
def test_anonymous_rejected(db, method, action) -> None:
    assert getattr(Client(), method)(f"{URL}/{action}").status_code in (401, 403)


def test_export_has_version_and_all_sections(client) -> None:
    data = export(client)
    assert data["format_version"] == 1
    assert data["exported_at"]
    assert set(data["sections"]) == set(SECTION_KEYS)


def test_smtp_password_never_exported(client) -> None:
    EmailAccountFactory(host="smtp.example.com", password="topsecret")
    response = client.get(f"{URL}/export")
    assert "topsecret" not in response.content.decode()
    assert all(
        "password" not in a for a in export(client)["sections"]["email_accounts"]
    )


def test_round_trip_into_empty_instance(client) -> None:
    fill()
    GlobalSettings.load().logo.save("l.png", SimpleUploadedFile("l.png", png()))
    exported = export(client)
    before = counts()
    wipe()
    assert counts() != before

    response = post(client, "import", exported)

    assert response.status_code == 200, response.content
    assert counts() == before
    again = export(client)
    again.pop("exported_at"), exported.pop("exported_at")
    # the logo file gets a fresh name, the content has to be the same
    for bundle in (again, exported):
        bundle["sections"]["global_settings"]["logo"].pop("filename")
    assert again == exported
    assert Norm.objects.get(code="84").equivalents.get().code == "1207"
    assert (
        ProductGroup.objects.get(name="Wood screws").parent_id
        == ProductGroup.objects.get(name="Screws").pk
    )
    assert (
        LabelTemplate.objects.get().printer_id == Printer.objects.get(code="zebra-1").pk
    )


def test_reimport_is_noop(client) -> None:
    fill()
    GlobalSettings.load().logo.save("l.png", SimpleUploadedFile("l.png", png()))
    exported = export(client)

    summary = post(client, "import", exported).json()["data"]

    assert summary["warnings"] == []
    for section in summary["sections"]:
        assert section["created"] == section["updated"] == 0, section
    assert len(summary["sections"]) == len(SECTION_KEYS)


def test_preview_reports_and_writes_nothing(client, media_root) -> None:
    fill()
    exported = export(client)
    wipe()
    before = counts()

    response = post(client, "preview", exported)
    summary = response.json()["data"]

    assert counts() == before
    by_key = {s["key"]: s for s in summary["sections"]}
    assert by_key["units_of_measure"]["created"] == 2
    assert by_key["norms"]["created"] == 2
    assert by_key["snapshot_schedules"]["created"] == 1


def test_preview_does_not_store_logo(client, media_root) -> None:
    bundle = export(client)
    bundle["sections"]["global_settings"]["logo"] = {
        "filename": "l.png",
        "content_base64": base64.b64encode(png()).decode(),
    }
    summary = post(client, "preview", bundle).json()["data"]
    assert {s["key"]: s for s in summary["sections"]}["global_settings"]["updated"] == 1
    assert not GlobalSettings.load().logo
    assert not [p for p in media_root.rglob("*") if p.is_file()]


def test_import_stores_logo(client) -> None:
    bundle = export(client)
    bundle["sections"]["global_settings"]["logo"] = {
        "filename": "l.png",
        "content_base64": base64.b64encode(png()).decode(),
    }
    assert post(client, "import", bundle).status_code == 200
    with GlobalSettings.load().logo.open("rb") as handle:
        assert handle.read() == png()


def test_missing_logo_in_file_keeps_existing(client) -> None:
    GlobalSettings.load().logo.save("l.png", SimpleUploadedFile("l.png", png()))
    bundle = export(client)
    bundle["sections"]["global_settings"]["logo"] = None
    post(client, "import", bundle)
    assert GlobalSettings.load().logo


def test_upsert_updates_and_keeps_extras(client) -> None:
    PriceGroupFactory(code="VIP", name="VIP", discount_percent=Decimal("10"))
    PriceGroupFactory(code="EXTRA", name="Extra")
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "price_groups": [
                {"code": "VIP", "name": "VIP", "discount_percent": "15.00"},
                {"code": "NEW", "name": "New", "discount_percent": "1"},
            ]
        },
    }

    summary = post(client, "import", bundle).json()["data"]

    assert summary["sections"] == [
        {"key": "price_groups", "created": 1, "updated": 1, "unchanged": 0}
    ]
    assert PriceGroup.objects.get(code="VIP").discount_percent == Decimal("15")
    assert PriceGroup.objects.filter(code="EXTRA").exists()


def test_smtp_password_preserved_on_import(client) -> None:
    EmailAccountFactory(name="Main", host="old", password="keepme")
    bundle = export(client)
    bundle["sections"]["email_accounts"][0]["host"] = "new.example.com"
    bundle["sections"]["email_accounts"][0]["password"] = ""

    post(client, "import", bundle)

    account = EmailAccount.objects.get(name="Main")
    assert account.host == "new.example.com"
    assert account.password == "keepme"


def test_imported_default_account_replaces_the_current_one(client) -> None:
    EmailAccountFactory(name="Old", default=True)
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "email_accounts": [{"name": "New", "host": "mx", "is_default": True}],
            "email_templates": [{"gate": "offer", "account": "New"}],
        },
    }

    assert post(client, "import", bundle).status_code == 200

    assert EmailAccount.objects.get(name="Old").is_default is False
    assert EmailAccount.objects.get(name="New").is_default is True
    assert EmailTemplate.objects.get(gate="offer").account.name == "New"  # type: ignore[union-attr]


def test_foreign_key_resolved_by_natural_key(client) -> None:
    bank = BankAccountFactory(name="Target bank")
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "invoice_payment_methods": [{"name": "Cash", "bank_account": bank.name}]
        },
    }
    assert post(client, "import", bundle).status_code == 200
    assert InvoicePaymentMethod.objects.get(name="Cash").bank_account == bank


def test_missing_fk_target_fails_atomically(client) -> None:
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "customer_groups": [{"code": "OK", "name": "Fine"}],
            "invoice_payment_methods": [{"name": "Cash", "bank_account": "ghost"}],
        },
    }
    for action in ("import", "preview"):
        response = post(client, action, bundle)
        assert response.status_code == 422
        assert not CustomerGroup.objects.exists()
        assert not InvoicePaymentMethod.objects.exists()


def test_parent_group_after_child_in_file(client) -> None:
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "product_groups": [
                {"name": "Child", "parent": "Root"},
                {"name": "Root", "parent": None},
            ]
        },
    }
    assert post(client, "import", bundle).status_code == 200
    assert (
        ProductGroup.objects.get(name="Child").parent_id
        == ProductGroup.objects.get(name="Root").pk
    )


def test_circular_reference_rejected(client) -> None:
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "product_groups": [
                {"name": "A", "parent": "B"},
                {"name": "B", "parent": "A"},
            ]
        },
    }
    assert post(client, "import", bundle).status_code == 422
    assert not ProductGroup.objects.exists()


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        b"[]",
        b'"text"',
        b"{}",
        b'{"format_version": 99, "exported_at": "2026-01-01T00:00:00Z", "sections": {}}',
        b'{"format_version": 1, "sections": {}}',
        b'{"format_version": 1, "exported_at": "2026-01-01T00:00:00Z", "sections": []}',
        b"\xff\xfe",
    ],
)
def test_malformed_file_rejected(client, content) -> None:
    CustomerGroupFactory()
    before = counts()
    for action in ("import", "preview"):
        response = post(client, action, content)
        assert response.status_code == 422
        assert response.json()["success"] is False
    assert counts() == before


@pytest.mark.parametrize(
    "section, rows",
    [
        ("customer_groups", {"code": "x"}),
        ("customer_groups", ["text"]),
        ("customer_groups", [{"name": "no code"}]),
        ("price_groups", [{"code": "X", "name": "X", "discount_percent": "abc"}]),
        ("price_groups", [{"code": "X", "name": "X", "discount_percent": "500"}]),
        ("bank_accounts", [{"name": "B", "currency": "XXX"}]),
        ("global_settings", [1]),
        ("snapshot_schedules", [{"name": "S", "hour": 99}]),
        (
            "norms",
            [
                {
                    "type": "ISO",
                    "code": "1",
                    "equivalents": [{"type": "ISO", "code": "2"}],
                }
            ],
        ),
        ("global_settings", {"logo": {"filename": "a.png", "content_base64": "!!"}}),
        (
            "global_settings",
            {"logo": {"filename": "a.png", "content_base64": "aGVsbG8="}},
        ),
    ],
)
def test_invalid_section_rejected_without_changes(client, section, rows) -> None:
    CustomerGroupFactory(code="existing")
    before = counts()
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {"customer_groups": [{"code": "new", "name": "n"}], section: rows},
    }
    if section == "customer_groups":
        bundle["sections"] = {section: rows}

    response = post(client, "import", bundle)

    assert response.status_code == 422, response.content
    assert counts() == before


def test_unknown_section_and_field_warn(client) -> None:
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "mystery": [],
            "customer_groups": [{"code": "A", "name": "A", "shiny": True}],
        },
    }
    summary = post(client, "preview", bundle).json()["data"]
    assert len(summary["warnings"]) == 2


def test_unknown_shipping_type_not_exported(client) -> None:
    ShippingType.get_unknown()
    ShippingTypeFactory(name="PPL")
    rows = export(client)["sections"]["shipping_types"]
    assert [r["name"] for r in rows] == ["PPL"]


def test_equivalents_added_to_existing_norm(client) -> None:
    a, b = NormFactory(code="1"), NormFactory(type="ISO", code="2")
    bundle = {
        "format_version": 1,
        "exported_at": "2026-01-01T00:00:00Z",
        "sections": {
            "norms": [
                {
                    "type": a.type,
                    "code": a.code,
                    "equivalents": [{"type": b.type, "code": b.code}],
                },
                {"type": b.type, "code": b.code},
            ]
        },
    }
    summary = post(client, "import", bundle).json()["data"]
    assert summary["sections"][0] == {
        "key": "norms",
        "created": 0,
        "updated": 1,
        "unchanged": 1,
    }
    assert list(a.equivalents.all()) == [b]


def test_service_export_matches_endpoint(client) -> None:
    fill()
    assert settings_backup_service.export_bundle().sections.keys() == set(SECTION_KEYS)
