import io
import uuid

import pytest
from django.db import DatabaseError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from openpyxl import Workbook, load_workbook

from apps.warehouse.core.services.product_spreadsheet import XLSX_CONTENT_TYPE
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.product import StockProduct
from apps.warehouse.tests.factories.product import (
    NormFactory,
    ProductGroupFactory,
    ProductTypeFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.units import UnitOfMeasureFactory

URL = "/api/v1/products"
HEADER = [
    "code",
    "name",
    "type",
    "group",
    "unit",
    "unit_weight",
    "base_price",
    "purchase_price",
    "currency",
    "no_discount",
    "disallow_unpacking",
    "customs_declaration_group",
    "norm_type",
    "norm_code",
]


@pytest.fixture
def client(user, celery_inline) -> Client:
    client = Client()
    client.force_login(user)
    return client


def xlsx(rows: list[list], header: list | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    for row in [HEADER if header is None else header, *rows]:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def row(**overrides) -> list:
    values = {
        "code": "P-1",
        "name": "Bolt",
        "type": "Raw Material",
        "group": "",
        "unit": "KS",
        "unit_weight": 1,
        "base_price": 10,
        "purchase_price": 5,
        "currency": "",
        "no_discount": False,
        "disallow_unpacking": False,
        "customs_declaration_group": "",
        "norm_type": "",
        "norm_code": "",
    }
    values.update(overrides)
    return [values[column] for column in HEADER]


def upload(content: bytes, name="products.xlsx") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content, content_type=XLSX_CONTENT_TYPE)


def run_import(client: Client, content: bytes) -> dict:
    response = client.post(f"{URL}/import", {"file": upload(content)})
    assert response.status_code == 202, response.content
    job_id = response.json()["data"]["job_id"]
    status = client.get(f"{URL}/import/jobs/{job_id}")
    assert status.status_code == 200, status.content
    return status.json()["data"]


def export_rows(client: Client, **params) -> list[dict]:
    response = client.get(f"{URL}/export", params)
    assert response.status_code == 200, response.content
    ws = load_workbook(io.BytesIO(response.content)).active
    assert ws is not None
    header, *rows = list(ws.iter_rows(values_only=True))
    return [dict(zip(header, r)) for r in rows]


@pytest.mark.django_db
def test_requires_authentication(celery_inline):
    anonymous = Client()

    assert anonymous.get(f"{URL}/export").status_code == 401
    assert (
        anonymous.post(f"{URL}/import", {"file": upload(xlsx([]))}).status_code == 401
    )
    assert anonymous.get(f"{URL}/import/jobs/{uuid.uuid4()}").status_code == 401


# ---------------------------------------------------------------- export


@pytest.mark.django_db
def test_export_file_headers_and_columns(client):
    norm = NormFactory(type="DIN", code="933")
    StockProductFactory(
        code="X-1",
        name="Screw",
        attributes={"color": "red", "size": "M8"},
        norm=norm,
        customs_declaration_group="7318",
    )
    StockProductFactory(code="X-2", attributes={"color": "blue"})

    response = client.get(f"{URL}/export")

    assert response["Content-Type"] == XLSX_CONTENT_TYPE
    assert "attachment" in response["Content-Disposition"]
    rows = export_rows(client)
    assert [r["code"] for r in rows] == ["X-1", "X-2"]
    first, second = rows
    assert first["name"] == "Screw"
    assert (first["norm_type"], first["norm_code"]) == ("DIN", "933")
    assert first["customs_declaration_group"] == "7318"
    assert (first["attr:color"], first["attr:size"]) == ("red", "M8")
    assert second["attr:size"] in ("", None)
    assert "primary_barcode" in first


@pytest.mark.django_db
def test_export_is_not_limited_to_one_page(client):
    StockProductFactory.create_batch(25)

    assert len(export_rows(client)) == 25


@pytest.mark.django_db
def test_export_applies_filters_and_ordering(client):
    group = ProductGroupFactory(name="Fasteners")
    wanted_type = ProductTypeFactory(name="Hardware")
    StockProductFactory(code="B-2", name="Beta nut", type=wanted_type, group=group)
    StockProductFactory(code="A-1", name="Alpha nut", type=wanted_type, group=group)
    StockProductFactory(code="C-3", name="Gamma nut", group=group)
    StockProductFactory(code="D-4", name="Delta nut", type=wanted_type)

    assert [
        r["code"]
        for r in export_rows(
            client, product_type="Hardware", product_group="Fasteners", ordering="-code"
        )
    ] == ["B-2", "A-1"]
    assert [r["code"] for r in export_rows(client, search_term="gamma")] == ["C-3"]


@pytest.mark.django_db
def test_export_empty_result_has_header_only(client):
    assert export_rows(client, search_term="nothing-like-this") == []


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["=1+1", "+cmd", "-5", "@SUM(A1)"])
def test_export_never_writes_formulas(client, value):
    StockProductFactory(code="X-1", name=value)

    response = client.get(f"{URL}/export")

    ws = load_workbook(io.BytesIO(response.content)).active
    assert ws is not None
    cell = ws.cell(row=2, column=2)
    assert cell.value == value
    assert cell.data_type == "s"


@pytest.mark.django_db
def test_export_keeps_code_as_text(client):
    StockProductFactory(code="00123")

    ws = load_workbook(io.BytesIO(client.get(f"{URL}/export").content)).active

    assert ws.cell(row=2, column=1).value == "00123"


# ---------------------------------------------------------------- import


@pytest.mark.django_db
def test_import_creates_updates_and_skips_unchanged(client):
    unit = UnitOfMeasureFactory(name="KS")
    group = ProductGroupFactory(name="G")
    same = StockProductFactory(
        code="SAME",
        name="Same",
        unit_of_measure=unit,
        group=group,
        type=ProductTypeFactory(name="Raw Material"),
        base_price=10,
        purchase_price=5,
        unit_weight=1,
        attributes={},
        currency="CZK",
    )
    StockProductFactory(code="OLD", name="Old name", unit_of_measure=unit)
    untouched = StockProductFactory(code="MISSING")

    status = run_import(
        client,
        xlsx(
            [
                row(code="NEW", name="New product"),
                row(code="OLD", name="New name"),
                row(code="SAME", name="Same", group="G"),
            ]
        ),
    )

    assert status["state"] == "succeeded", status
    assert status["percent"] == 100
    result = status["result"]
    assert (result["created"], result["updated"], result["unchanged"]) == (1, 1, 1)
    assert result["failed"] == 0 and result["errors"] == []
    assert StockProduct.objects.get(code="NEW").name == "New product"
    assert StockProduct.objects.get(code="OLD").name == "New name"
    assert StockProduct.objects.filter(pk=untouched.pk).exists()  # never deleted
    assert StockProduct.objects.get(pk=same.pk).changed == same.changed
    assert AuditLog.objects.filter(object_id=StockProduct.objects.get(code="OLD").pk)


@pytest.mark.django_db
def test_import_applies_all_columns(client):
    status = run_import(
        client,
        xlsx(
            [
                row(
                    code="P-9",
                    group="Screws",
                    unit_weight=2.5,
                    base_price=12.5,
                    purchase_price=7,
                    currency="EUR",
                    no_discount=True,
                    disallow_unpacking=True,
                    customs_declaration_group="7318",
                    norm_type="DIN",
                    norm_code="933",
                )
            ]
        ),
    )

    assert status["result"]["created"] == 1
    product = StockProduct.objects.get(code="P-9")
    assert product.group.name == "Screws"  # type: ignore[union-attr]
    assert float(product.unit_weight) == 2.5
    assert float(product.base_price) == 12.5
    assert product.currency == "EUR"
    assert product.no_discount and product.disallow_unpacking
    assert product.customs_declaration_group == "7318"
    assert (product.norm.type, product.norm.code) == ("DIN", "933")  # type: ignore[union-attr]


@pytest.mark.django_db
def test_import_invalid_rows_are_reported_and_the_rest_succeeds(client):
    StockProductFactory(code="DUP")
    status = run_import(
        client,
        xlsx(
            [
                row(code="OK-1"),
                row(code="NEG", base_price=-1),
                row(code="NOTNUM", base_price="abc"),
                row(code="NOBOOL", no_discount="maybe"),
                row(code="", name="No code"),
                row(code="NONAME", name=""),
                row(code="NOUNIT", unit=""),
                row(code="BADNORM", norm_type="XXX", norm_code="1"),
                row(code="DUP", name="First"),
                row(code="DUP", name="Second"),
                row(code="OK-2"),
            ]
        ),
    )

    result = status["result"]
    assert status["state"] == "succeeded"
    assert (result["created"], result["updated"], result["failed"]) == (2, 1, 8)
    by_row = {e["row"]: e for e in result["errors"]}
    assert set(by_row) == {3, 4, 5, 6, 7, 8, 9, 11}
    assert by_row[3]["message"] == "base_price: must not be negative"
    assert "not a number" in by_row[4]["message"]
    assert "yes/no" in by_row[5]["message"]
    assert by_row[6]["message"] == "code: is required"
    assert by_row[7]["message"] == "name: is required"
    assert by_row[8]["message"] == "unit: is required"
    assert "norm_type" in by_row[9]["message"]
    assert by_row[11]["code"] == "DUP"
    assert "duplicate" in by_row[11]["message"]
    assert StockProduct.objects.get(code="DUP").name == "First"
    assert StockProduct.objects.filter(code__in=["OK-1", "OK-2"]).count() == 2
    assert not StockProduct.objects.filter(code__in=["NEG", "NONAME"]).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "cell, expected",
    [
        (12.5, 12.5),
        (12, 12.0),
        ("12,5", 12.5),
        ("1 200.5", 1200.5),
        (None, 0.0),
        ("", 0.0),
    ],
)
def test_import_number_cells(client, cell, expected):
    status = run_import(client, xlsx([row(code="N-1", base_price=cell)]))

    assert status["result"]["created"] == 1, status
    assert float(StockProduct.objects.get(code="N-1").base_price) == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    "cell, expected",
    [
        (True, True),
        (False, False),
        ("ano", True),
        ("1", True),
        ("", False),
        (None, False),
    ],
)
def test_import_bool_cells(client, cell, expected):
    run_import(client, xlsx([row(code="B-1", no_discount=cell)]))

    assert StockProduct.objects.get(code="B-1").no_discount is expected


@pytest.mark.django_db
def test_import_numeric_code_cell_is_not_mangled(client):
    run_import(client, xlsx([row(code=1001.0)]))

    assert StockProduct.objects.filter(code="1001").exists()


@pytest.mark.django_db
def test_import_attribute_columns_only_touch_their_keys(client):
    StockProductFactory(
        code="A-1",
        unit_of_measure=UnitOfMeasureFactory(name="KS"),
        type=ProductTypeFactory(name="Raw Material"),
        attributes={"color": "red", "size": "M8", "keep": "me"},
    )
    header = [*HEADER, "attr:color", "attr:size", "attr:new"]

    run_import(
        client,
        xlsx([[*row(code="A-1", name="x"), "blue", "", "yes"]], header=header),
    )

    assert StockProduct.objects.get(code="A-1").attributes == {
        "color": "blue",
        "keep": "me",
        "new": "yes",
    }


@pytest.mark.django_db
def test_import_ignores_read_only_and_unknown_columns(client):
    header = [*HEADER, "primary_barcode", "whatever"]

    status = run_import(
        client, xlsx([[*row(code="R-1"), "123456", "zzz"]], header=header)
    )

    assert status["result"]["created"] == 1


@pytest.mark.django_db
def test_import_skips_blank_rows(client):
    status = run_import(
        client, xlsx([row(code="A"), [None] * len(HEADER), row(code="B")])
    )

    assert status["result"]["created"] == 2
    assert status["result"]["failed"] == 0


@pytest.mark.django_db
def test_round_trip_export_import_changes_nothing(client):
    StockProductFactory.create_batch(5, attributes={"color": "red"})
    StockProductFactory(code="RT", norm=NormFactory(type="ISO", code="4017"))
    before = {
        p.code: (p.name, p.base_price, p.attributes, p.changed)
        for p in StockProduct.objects.all()
    }
    content = client.get(f"{URL}/export").content

    status = run_import(client, content)

    result = status["result"]
    assert result["unchanged"] == 6, result
    assert (result["created"], result["updated"], result["failed"]) == (0, 0, 0)
    assert {
        p.code: (p.name, p.base_price, p.attributes, p.changed)
        for p in StockProduct.objects.all()
    } == before


@pytest.mark.django_db
def test_import_is_isolated_per_row_when_saving_a_row_crashes(client, monkeypatch):
    from apps.warehouse.core.services.products import stock_product_service

    original = stock_product_service.create_product

    def flaky(params):
        if params.code == "BOOM":
            raise DatabaseError("boom")
        return original(params)

    monkeypatch.setattr(stock_product_service, "create_product", flaky)

    status = run_import(client, xlsx([row(code="BOOM"), row(code="FINE")]))

    result = status["result"]
    assert (result["created"], result["failed"]) == (1, 1)
    assert result["errors"] == [{"row": 2, "code": "BOOM", "message": "boom"}]
    assert StockProduct.objects.filter(code="FINE").exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "header, message",
    [
        (["code", "name", "type"], "Missing required columns: unit"),
        (["code", "code", "name", "type", "unit"], "Duplicate columns: code"),
    ],
)
def test_import_rejects_bad_header(client, header, message):
    response = client.post(f"{URL}/import", {"file": upload(xlsx([], header=header))})

    assert response.status_code == 400
    assert message in response.json()["error"]["exception"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name, content",
    [
        ("products.xlsx", b"definitely not a zip"),
        ("products.csv", b"code,name\n"),
        ("products.xlsx", b""),
    ],
)
def test_import_rejects_wrong_or_corrupt_files(client, name, content):
    response = client.post(f"{URL}/import", {"file": upload(content, name)})

    assert response.status_code == 400
    assert not StockProduct.objects.exists()


@pytest.mark.django_db
def test_import_without_file_is_rejected(client):
    assert client.post(f"{URL}/import").status_code == 422


@pytest.mark.django_db
def test_job_status_of_unknown_or_malformed_id(client):
    assert client.get(f"{URL}/import/jobs/not-a-uuid").status_code == 404
    status = client.get(f"{URL}/import/jobs/{uuid.uuid4()}").json()["data"]
    assert status["state"] == "pending"


@pytest.mark.django_db
def test_staged_file_is_removed_after_the_import(client, tmp_path):
    run_import(client, xlsx([row()]))

    assert not [p for p in (tmp_path / "data-import").rglob("*") if p.is_file()]
