import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.core.services.order_import_export import MAX_IMPORT_FILE_SIZE
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderState,
    OutboundCalculation,
    OutboundCalculationState,
    OutboundOrder,
    OutboundOrderState,
)
from apps.warehouse.tests.factories.customer import (
    ContactPersonFactory,
    CustomerFactory,
)
from apps.warehouse.tests.factories.order import (
    InboundOrderFactory,
    InboundOrderItemFactory,
    OutboundCalculationFactory,
    OutboundCalculationItemFactory,
    OutboundOrderFactory,
    OutboundOrderItemFactory,
)
from apps.warehouse.tests.factories.packaging import BatchFactory, PackageTypeFactory


@dataclass
class Kind:
    name: str
    prefix: str
    model: Any
    create: Callable[..., Any]
    add_item: Callable[..., Any]
    items_attr: str
    default_state: Any


KINDS = [
    Kind(
        "outbound_order",
        "/orders-outgoing",
        OutboundOrder,
        OutboundOrderFactory.it,
        lambda doc, **kw: OutboundOrderItemFactory(order=doc, **kw),
        "items",
        OutboundOrderState.SUBMITTED,
    ),
    Kind(
        "outbound_calculation",
        "/calculations-outgoing",
        OutboundCalculation,
        OutboundCalculationFactory.it,
        lambda doc, **kw: OutboundCalculationItemFactory(calculation=doc, **kw),
        "items",
        OutboundCalculationState.OPEN,
    ),
    Kind(
        "inbound_order",
        "/orders",
        InboundOrder,
        InboundOrderFactory.it,
        lambda doc, **kw: InboundOrderItemFactory(order=doc, **kw),
        "items",
        InboundOrderState.DRAFT,
    ),
]
OUTBOUND_KINDS = KINDS[:2]
kinds = pytest.mark.parametrize("kind", KINDS, ids=lambda k: k.name)
outbound_kinds = pytest.mark.parametrize("kind", OUTBOUND_KINDS, ids=lambda k: k.name)


def _upload(content: bytes | dict, name: str = "order.json") -> dict:
    if isinstance(content, dict):
        content = json.dumps(content).encode()
    return {"file": SimpleUploadedFile(name, content, content_type="application/json")}


def _export(kind: Kind, code: str) -> dict:
    res = TestClient(api).get(f"{kind.prefix}/{code}/export")
    assert res.status_code == 200
    return json.loads(res.content)


def _import(kind: Kind, content: bytes | dict):
    return TestClient(api).post(f"{kind.prefix}/import", FILES=_upload(content))


def _doc_with_items(kind: Kind, n: int = 2):
    doc = kind.create()
    for _ in range(n):
        kind.add_item(doc)
    return doc


def _items(doc) -> list:
    return list(doc.items.order_by("index"))


# --- export --- #


@kinds
def test_export_downloads_json_named_after_code(db, kind: Kind) -> None:
    doc = _doc_with_items(kind)

    res = TestClient(api).get(f"{kind.prefix}/{doc.code}/export")

    assert res.status_code == 200
    assert res["Content-Disposition"] == f'attachment; filename="{doc.code}.json"'
    data = json.loads(res.content)
    assert data["kind"] == kind.name
    assert data["format_version"] == 1
    assert data["customer_code"] == doc.customer.code
    assert [i["product_code"] for i in data["items"]] == [
        i.stock_product.code for i in _items(doc)
    ]
    # natural keys only, never DB ids
    assert "id" not in data
    assert all("id" not in i for i in data["items"])


@kinds
def test_export_unknown_code_is_404(db, kind: Kind) -> None:
    res = TestClient(api).get(f"{kind.prefix}/NOPE/export")

    assert res.status_code == 404


def test_export_calculation_deleted_is_404(db) -> None:
    calculation = OutboundCalculationFactory.it(is_deleted=True)

    res = TestClient(api).get(f"/calculations-outgoing/{calculation.code}/export")

    assert res.status_code == 404


def test_export_outbound_order_skips_returned_rows(db) -> None:
    order = OutboundOrderFactory.it()
    kept = OutboundOrderItemFactory(order=order)
    OutboundOrderItemFactory(order=order, is_returned=True)

    data = _export(KINDS[0], order.code)

    assert [i["product_code"] for i in data["items"]] == [
        kept.stock_product.code  # type: ignore[attr-defined]
    ]


# --- round trip --- #


@kinds
def test_round_trip_creates_new_order_with_same_content(db, kind: Kind) -> None:
    source = _doc_with_items(kind, 3)
    exported = _export(kind, source.code)

    res = _import(kind, exported)

    assert res.status_code == 200
    new_code = res.json()["data"]["code"]
    assert new_code != source.code
    created = kind.model.objects.get(code=new_code)
    assert created.state == kind.default_state
    assert created.external_code == source.external_code
    assert created.note == source.note
    assert created.customer == source.customer
    assert getattr(created, "invoice_id", None) is None
    assert [
        (i.stock_product, i.amount, i.unit_price, i.total_price, i.index)
        for i in _items(created)
    ] == [
        (i.stock_product, i.amount, i.unit_price, i.total_price, i.index)
        for i in _items(source)
    ]
    # and the copy exports to the very same file (except nothing code-ish)
    assert _export(kind, new_code) == exported
    log = AuditLog.objects.for_object(created).get(action=AuditAction.CREATE)
    assert log.changes == {"imported": True}


@kinds
def test_import_ignores_exported_code_and_uses_next_sequential(db, kind: Kind) -> None:
    source = _doc_with_items(kind, 1)
    exported = _export(kind, source.code)
    exported["code"] = "FOO-1"

    first = _import(kind, exported).json()["data"]["code"]
    second = _import(kind, exported).json()["data"]["code"]

    assert "FOO-1" not in (first, second)
    assert first != second
    assert second > first


@outbound_kinds
def test_round_trip_keeps_outbound_references_and_prices(db, kind: Kind) -> None:
    customer = CustomerFactory()
    contact = ContactPersonFactory(customer=customer)
    package_type = PackageTypeFactory()
    batch = BatchFactory.it()
    batch.attach_barcode("BATCH-RT-1", is_primary=True)
    source = kind.create(
        customer=customer,
        contact=contact,
        currency="CZK",
        document_currency="EUR",
        exchange_rate=Decimal("24.5"),
    )
    kind.add_item(
        source,
        desired_package_type=package_type,
        desired_batch=batch,
        note="fragile",
        required_origin_country="CZ",
        document_unit_price=Decimal("1.5"),
        document_total_price=Decimal("3.0"),
    )

    res = _import(kind, _export(kind, source.code))

    created = kind.model.objects.get(code=res.json()["data"]["code"])
    assert (created.contact, created.document_currency, created.exchange_rate) == (
        contact,
        "EUR",
        Decimal("24.5"),
    )
    item = _items(created)[0]
    assert item.desired_package_type == package_type
    assert item.desired_batch == batch
    assert item.note == "fragile"
    assert item.required_origin_country == "CZ"
    assert (item.document_unit_price, item.document_total_price) == (
        Decimal("1.5"),
        Decimal("3.0"),
    )


def test_round_trip_inbound_keeps_certification_flag_only(db) -> None:
    kind = KINDS[2]
    source = kind.create()
    kind.add_item(source, requires_certification=True, origin_country="DE")

    res = _import(kind, _export(kind, source.code))

    item = _items(InboundOrder.objects.get(code=res.json()["data"]["code"]))[0]
    assert item.requires_certification is True
    assert item.origin_country == "DE"
    assert item.certification is None
    assert item.batch is None


@kinds
def test_import_empty_items_creates_empty_order(db, kind: Kind) -> None:
    source = kind.create()

    res = _import(kind, _export(kind, source.code))

    assert res.status_code == 200
    assert res.json()["data"]["items"] == []


def test_import_outbound_order_skips_returned_rows(db) -> None:
    kind = KINDS[0]
    order = OutboundOrderFactory.it()
    OutboundOrderItemFactory(order=order)
    OutboundOrderItemFactory(order=order, is_returned=True)

    res = _import(kind, _export(kind, order.code))

    assert len(res.json()["data"]["items"]) == 1


# --- missing references --- #


@outbound_kinds
def test_missing_references_all_reported_and_nothing_created(db, kind: Kind) -> None:
    source = kind.create(contact=ContactPersonFactory())
    kind.add_item(source, desired_package_type=PackageTypeFactory())
    kind.add_item(source)
    exported = _export(kind, source.code)
    exported["customer_code"] = "NO-CUST"
    exported["supplier_code"] = "NO-SUPP"
    exported["contact"] = {"first_name": "No", "last_name": "Body"}
    exported["items"][0]["package_type"] = "NO-PKG"
    exported["items"][0]["batch_code"] = "NO-BATCH"
    exported["items"][0]["product_code"] = "NO-PROD-A"
    exported["items"][1]["product_code"] = "NO-PROD-B"
    before = kind.model.objects.count()

    res = _import(kind, exported)

    assert res.status_code == 400
    message = res.json()["detail"] if "detail" in res.json() else json.dumps(res.json())
    for expected in (
        "product: NO-PROD-A, NO-PROD-B",
        "customer: NO-CUST, NO-SUPP",
        "package type: NO-PKG",
        "batch: NO-BATCH",
    ):
        assert expected in message
    assert kind.model.objects.count() == before


def test_missing_contact_reported_for_existing_customer(db) -> None:
    kind = KINDS[0]
    source = _doc_with_items(kind, 1)
    exported = _export(kind, source.code)
    exported["contact"] = {"first_name": "No", "last_name": "Body"}

    res = _import(kind, exported)

    assert res.status_code == 400
    assert "contact" in json.dumps(res.json())


def test_inbound_missing_product_and_supplier(db) -> None:
    kind = KINDS[2]
    source = _doc_with_items(kind, 1)
    exported = _export(kind, source.code)
    exported["supplier_code"] = "NO-SUPP"
    exported["items"][0]["product_code"] = "NO-PROD"
    before = InboundOrder.objects.count()

    res = _import(kind, exported)

    assert res.status_code == 400
    assert "NO-SUPP" in json.dumps(res.json())
    assert "NO-PROD" in json.dumps(res.json())
    assert InboundOrder.objects.count() == before


def test_contact_matched_by_customer_and_name_first_match(db) -> None:
    kind = KINDS[0]
    customer = CustomerFactory()
    first = ContactPersonFactory(customer=customer, first_name="Jan", last_name="Novak")
    ContactPersonFactory(customer=customer, first_name="Jan", last_name="Novak")
    ContactPersonFactory(first_name="Jan", last_name="Novak")  # other customer
    source = kind.create(customer=customer)
    exported = _export(kind, source.code)
    exported["contact"] = {"first_name": "Jan", "last_name": "Novak"}

    res = _import(kind, exported)

    created = OutboundOrder.objects.get(code=res.json()["data"]["code"])
    assert created.contact == first


# --- bad files --- #


@kinds
def test_wrong_kind_is_400(db, kind: Kind) -> None:
    other = next(k for k in KINDS if k is not kind)
    exported = _export(other, _doc_with_items(other).code)

    res = _import(kind, exported)

    assert res.status_code == 400
    assert "kind" in json.dumps(res.json())


@kinds
@pytest.mark.parametrize("version", [None, 0, 2, "1"], ids=str)
def test_unknown_format_version_is_400(db, kind: Kind, version) -> None:
    exported = _export(kind, kind.create().code)
    exported["format_version"] = version

    res = _import(kind, exported)

    assert res.status_code == 400
    assert "version" in json.dumps(res.json())


@kinds
@pytest.mark.parametrize(
    "content",
    [b"not json {", b"\xff\xfe", b"[]", b'"str"', b""],
    ids=["garbage", "not-utf8", "list", "string", "empty"],
)
def test_malformed_json_is_400(db, kind: Kind, content: bytes) -> None:
    res = _import(kind, content)

    assert res.status_code == 400


@kinds
def test_oversized_file_is_400(db, kind: Kind) -> None:
    res = _import(kind, b" " * (MAX_IMPORT_FILE_SIZE + 1))

    assert res.status_code == 400


@kinds
@pytest.mark.parametrize(
    "patch",
    [
        {"currency": "XXX"},
        {"customer_code": None},
        {"items": [{"product_code": "x", "amount": 0}]},
        {"items": [{"product_code": "x", "amount": "abc"}]},
        {"items": [{"product_code": "x", "amount": 1, "unit_price": -1}]},
        {"items": [{"amount": 1}]},
    ],
    ids=[
        "currency",
        "no-customer",
        "zero-amount",
        "nan-amount",
        "neg-price",
        "no-code",
    ],
)
def test_invalid_schema_is_400_and_creates_nothing(db, kind: Kind, patch) -> None:
    exported = _export(kind, kind.create().code)
    exported.update(patch)
    before = kind.model.objects.count()

    res = _import(kind, exported)

    assert res.status_code == 400
    assert kind.model.objects.count() == before


@kinds
def test_import_does_not_touch_source(db, kind: Kind) -> None:
    source = _doc_with_items(kind, 2)

    _import(kind, _export(kind, source.code))

    assert kind.model.objects.get(code=source.code).items.count() == 2
    assert kind.model.objects.count() == 2
