from decimal import Decimal
from typing import cast
from datetime import datetime, timedelta

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.routes.product import routes
from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.schemas.product import ProductSchema, GetProductsResponse
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.warehouse import WarehouseService
from apps.warehouse.models.audit import AuditAction, AuditLog
from apps.warehouse.models.barcode import Barcode
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.product import PriceGroup
from apps.warehouse.models.product import StockProductPrice
from apps.warehouse.models.packaging import UnitOfMeasure

from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.product import (
    PriceGroupFactory,
    StockProductPriceFactory,
    StockProductPriceCustomerFactory,
)
from apps.warehouse.tests.factories.certification import CertificationFactory
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.packaging import BatchFactory, PackageTypeFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
)
from apps.warehouse.models.warehouse import InboundWarehouseOrderState


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def test_get_all_empty(db, client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.data == {
        "count": 0,
        "data": [],
        "error": None,
        "success": True,
        "next": None,
        "previous": None,
    }


def test_get_all_one_product(db, client):
    product = cast(StockProduct, StockProductFactory())
    response = client.get("/")
    assert response.status_code == 200
    assert (
        GetProductsResponse(**response.data).model_dump()
        == GetProductsResponse(
            **{
                "count": 1,
                "data": [
                    ProductSchema(
                        **{
                            "created": product.created,
                            "changed": product.changed,
                            "code": product.code,
                            "group": product.group.name,
                            "name": product.name,
                            "type": product.type.name,
                            "unit": product.unit_of_measure.name,
                            "unit_weight": product.unit_weight,
                            "base_price": product.base_price,
                            "purchase_price": product.purchase_price,
                            "base_price_changed": product.base_price_changed,
                            "purchase_price_changed": product.purchase_price_changed,
                            "no_discount": product.no_discount,
                            "disallow_unpacking": product.disallow_unpacking,
                            "currency": product.currency,
                            "attributes": product.attributes,
                        }
                    ).model_dump()
                ],
                "message": None,
                "next": None,
                "previous": None,
                "success": True,
            }
        ).model_dump()
    )


def test_get_all_pagination(db, client):
    item_count = 200
    StockProductFactory.create_batch(item_count)

    response = client.get("/?page_size=10")
    assert response.status_code == 200
    response = GetProductsResponse(**response.data)
    assert response.success
    assert len(response.data) == 10
    assert response.count == item_count
    assert response.next == 2
    assert response.previous is None

    response = client.get("/?page_size=10&page=2")
    assert response.status_code == 200
    response = GetProductsResponse(**response.data)
    assert len(response.data) == 10
    assert response.count == item_count
    assert response.next == 3
    assert response.previous == 1

    response = client.get(f"/?page_size={item_count}")
    assert response.status_code == 200
    response = GetProductsResponse(**response.data)
    assert len(response.data) == item_count
    assert response.count == item_count
    assert response.next is None
    assert response.previous is None

    response = client.get(f"/?page_size={item_count}&page=2")
    assert response.status_code == 200
    response = GetProductsResponse(**response.data)
    assert len(response.data) == 0
    assert response.count == item_count
    assert response.next is None
    assert response.previous == 1


@pytest.mark.parametrize("attr", ["code", "name"])
def test_get_all_search(db, client, attr):
    item_count = 200
    StockProductFactory.create_batch(item_count)

    product = StockProduct.objects.first()

    response = client.get(f"?search_term={getattr(product, attr)}")
    assert response.status_code == 200
    response = GetProductsResponse(**response.data)
    assert response.success
    assert len(response.data) == 1
    assert response.count == 1
    assert response.next is None
    assert response.previous is None


@pytest.mark.parametrize("attr", ["code", "name"])
def test_get_all_search_partial(db, client, attr):
    item_count = 200
    StockProductFactory.create_batch(item_count)

    product = StockProduct.objects.first()
    assert product is not None

    response = client.get(f"?search_term={getattr(product, attr)[-5:]}")
    assert response.status_code == 200
    response = GetProductsResponse(**response.data)
    assert response.success
    found = [prod for prod in response.data if prod.code == product.code]
    assert len(found) == 1


def test_search_prefix_matches_first(db, client):
    contains = StockProductFactory(code="6912-0801-06-030")
    prefix = StockProductFactory(code="912-0801-06-03")

    response = client.get("?search_term=912-0801")
    assert response.status_code == 200
    codes = [p.code for p in GetProductsResponse(**response.data).data]
    assert codes == [prefix.code, contains.code]


@pytest.mark.parametrize(
    "term, expected",
    [
        # exact > code prefix > code substring > name prefix > name substring
        ("ab", ["AB", "AB-10", "AB-2", "XAB", "ZZ1", "ZZ2"]),
        ("AB", ["AB", "AB-10", "AB-2", "XAB", "ZZ1", "ZZ2"]),  # case-insensitive
        ("nomatch", []),
    ],
)
def test_search_ranking(db, client, term, expected):
    StockProductFactory(code="XAB", name="other")
    StockProductFactory(code="AB-2", name="other")
    StockProductFactory(code="AB-10", name="other")
    StockProductFactory(code="AB", name="other")
    StockProductFactory(code="ZZ2", name="xx ab")  # name substring
    StockProductFactory(code="ZZ1", name="abc")  # name prefix

    response = client.get(f"?search_term={term}")
    assert response.status_code == 200
    codes = [p.code for p in GetProductsResponse(**response.data).data]
    assert codes == expected


@pytest.mark.parametrize(
    "term, expected",
    [
        ("8594000000011", ["A", "B"]),  # exact barcode first, then the code match
        ("8594000000011".lower(), ["A", "B"]),
        ("85940000000", ["A", "B", "C"]),  # partial barcode, alphabetical
        ("0000000000", []),  # unknown
    ],
)
def test_search_matches_product_barcodes(db, client, term, expected):
    a = StockProductFactory(code="A", name="x")
    StockProductFactory(code="B", name="x" + "8594000000011")
    c = StockProductFactory(code="C", name="x")
    StockProductFactory(code="D", name="x")  # no barcode
    a.attach_barcode("8594000000011")
    c.attach_barcode("8594000000028")

    response = client.get(f"?search_term={term}")

    assert response.status_code == 200
    codes = [p.code for p in GetProductsResponse(**response.data).data]
    assert codes == expected


def test_search_barcode_of_other_entity_is_not_a_product_match(db, client):
    StockProductFactory(code="A", name="x")
    batch = BatchFactory()
    batch.attach_barcode("BATCHBARCODE1")

    response = client.get("?search_term=BATCHBARCODE1")

    assert response.status_code == 200
    assert GetProductsResponse(**response.data).data == []


def test_add_product_barcode(db, client):
    product = cast(StockProduct, StockProductFactory())

    response = client.post(
        f"/{product.code}/barcodes",
        json={"code": "1234567890123", "is_primary": True},
    )

    assert response.status_code == 200
    barcode = Barcode.objects.get(code="1234567890123")
    assert barcode.is_primary is True
    assert barcode.content_object == product


def test_create_product(db, client):
    response = client.post(
        "/",
        json={
            "name": "Test Product",
            "code": "PRD-NEW-001",
            "type": "Finished Good",
            "unit": "KS",
            "group": "Main Group",
            "unit_weight": 123.45,
            "base_price": 100,
            "purchase_price": 80,
            "no_discount": True,
            "currency": "CZK",
            "customs_declaration_group": "ABC123",
            "attributes": {"color": "blue"},
        },
    )

    assert response.status_code == 200
    product = StockProduct.objects.get(code="PRD-NEW-001")
    assert product.name == "Test Product"
    assert product.type.name == "Finished Good"
    assert product.group.name == "Main Group"
    assert product.unit_of_measure.name == "KS"
    assert float(product.unit_weight) == 123.45
    assert float(product.base_price) == 100
    assert float(product.purchase_price) == 80
    assert product.no_discount is True
    assert product.currency == "CZK"
    assert product.customs_declaration_group == "ABC123"
    assert product.attributes == {"color": "blue"}


def test_update_product(db, client):
    product = cast(StockProduct, StockProductFactory(code="PRD-UPDATE-001"))
    UnitOfMeasure.objects.get_or_create(name="kg")

    response = client.put(
        f"/{product.code}",
        json={
            "name": "Updated Product",
            "code": "PRD-UPDATE-002",
            "type": "Raw Material",
            "unit": "kg",
            "group": "Updated Group",
            "unit_weight": 12,
            "base_price": 110,
            "purchase_price": 90,
            "no_discount": True,
            "currency": "CZK",
            "customs_declaration_group": "DEF456",
            "attributes": {"size": "L"},
        },
    )

    assert response.status_code == 200
    product.refresh_from_db()
    assert product.code == "PRD-UPDATE-002"
    assert product.name == "Updated Product"
    assert product.type.name == "Raw Material"
    assert product.group.name == "Updated Group"
    assert product.unit_of_measure.name == "kg"
    assert float(product.base_price) == 110
    assert float(product.purchase_price) == 90
    assert product.no_discount is True
    assert product.customs_declaration_group == "DEF456"
    assert product.attributes == {"size": "L"}


def test_duplicate_product(db, client):
    source = cast(StockProduct, StockProductFactory(code="PRD-SOURCE-001"))

    response = client.post(
        f"/{source.code}/duplicate",
        json={
            "name": "Duplicated Product",
            "code": "PRD-DUP-001",
            "type": source.type.name,
            "unit": source.unit_of_measure.name,
            "group": source.group.name if source.group else None,
            "unit_weight": float(source.unit_weight),
            "base_price": float(source.base_price),
            "purchase_price": float(source.purchase_price),
            "no_discount": source.no_discount,
            "currency": source.currency,
            "customs_declaration_group": source.customs_declaration_group,
            "attributes": source.attributes,
        },
    )

    assert response.status_code == 200
    duplicated = StockProduct.objects.get(code="PRD-DUP-001")
    assert duplicated.pk != source.pk
    assert duplicated.name == "Duplicated Product"
    assert duplicated.type.name == source.type.name
    assert duplicated.unit_of_measure.name == source.unit_of_measure.name


def test_get_product_warehouse_availability_includes_pending_inbound_putaway_stock(
    db, client
):
    product = cast(StockProduct, StockProductFactory())
    putaway_location = WarehouseLocationFactory(is_putaway=True)
    inbound_order = InboundWarehouseOrderFactory(
        state=InboundWarehouseOrderState.PENDING
    )
    WarehouseItemFactory(
        stock_product=product,
        amount=12,
        order_in=inbound_order,
        location=putaway_location,
    )

    response = client.get(f"/{product.code}/warehouse-availablity")

    assert response.status_code == 200
    assert response.json()["data"]["total_amount"] == "12"
    assert response.json()["data"]["available_amount"] == "12"


def _stock_item_with_batch(product, batch_code, amount=1, **kwargs):
    batch = BatchFactory.it()
    if batch_code:
        batch.attach_barcode(batch_code, is_primary=True)
    return WarehouseItemFactory(
        stock_product=product,
        amount=amount,
        batch=batch,
        order_in=InboundWarehouseOrderFactory(
            state=InboundWarehouseOrderState.COMPLETED
        ),
        location=WarehouseLocationFactory(is_putaway=False),
        **kwargs,
    )


def _item_ids(response) -> set[int]:
    return {
        item["id"]
        for warehouse in response.json()["data"]
        for location in warehouse["locations"]
        for item in location["items"]
    }


def test_get_product_warehouse_info_without_filters(db, client):
    product = cast(StockProduct, StockProductFactory())
    a = _stock_item_with_batch(product, "BAT-A")
    b = _stock_item_with_batch(product, None)

    response = client.get(f"/{product.code}/warehouse-info")

    assert response.status_code == 200
    assert _item_ids(response) == {a.pk, b.pk}


def test_get_product_warehouse_info_filters_by_batch_code(db, client):
    product = cast(StockProduct, StockProductFactory())
    wanted = _stock_item_with_batch(product, "BAT-A")
    _stock_item_with_batch(product, "BAT-B")
    _stock_item_with_batch(product, None)

    response = client.get(f"/{product.code}/warehouse-info?batch_code=BAT-A")

    assert response.status_code == 200
    assert _item_ids(response) == {wanted.pk}


@pytest.mark.parametrize("code", ["UNKNOWN", "bat-a"])
def test_get_product_warehouse_info_unknown_batch_code_is_empty(db, client, code):
    product = cast(StockProduct, StockProductFactory())
    _stock_item_with_batch(product, "BAT-A")

    response = client.get(f"/{product.code}/warehouse-info?batch_code={code}")

    assert response.status_code == 200
    assert _item_ids(response) == set()


def test_get_product_warehouse_info_batch_code_of_other_object_is_ignored(db, client):
    """A barcode with the same code that belongs to a product is not a batch."""
    product = cast(StockProduct, StockProductFactory())
    _stock_item_with_batch(product, "BAT-A")
    product.attach_barcode("SHARED-1", is_primary=True)

    response = client.get(f"/{product.code}/warehouse-info?batch_code=SHARED-1")

    assert response.status_code == 200
    assert _item_ids(response) == set()


def test_get_product_warehouse_info_filters_by_package_and_batch(db, client):
    product = cast(StockProduct, StockProductFactory())
    package = PackageTypeFactory(
        name="BAG-10", amount=10, unit_of_measure=product.unit_of_measure
    )
    batch_a = BatchFactory.it()
    batch_a.attach_barcode("BAT-A", is_primary=True)
    order_in = InboundWarehouseOrderFactory(state=InboundWarehouseOrderState.COMPLETED)
    location = WarehouseLocationFactory(is_putaway=False)

    def stock(batch, package_type):
        return WarehouseItemFactory(
            stock_product=product,
            amount=1,
            batch=batch,
            package_type=package_type,
            order_in=order_in,
            location=location,
        )

    wanted = stock(batch_a, package)
    stock(batch_a, None)  # right batch, no package
    stock(BatchFactory.it(), package)  # right package, other batch

    response = client.get(
        f"/{product.code}/warehouse-info?batch_code=BAT-A&package_type_name=BAG-10"
    )

    assert _item_ids(response) == {wanted.pk}


def test_get_product_warehouse_info_exposes_batch_certification(db, client):
    product = cast(StockProduct, StockProductFactory())
    item = _stock_item_with_batch(product, "BAT-A")
    cert = CertificationFactory.it(code="ISO-9001")
    item.batch.certification = cert
    item.batch.save()

    response = client.get(f"/{product.code}/warehouse-info")

    (row,) = [
        i
        for w in response.json()["data"]
        for loc in w["locations"]
        for i in loc["items"]
    ]
    assert row["batch"]["certification"] == {"id": cert.pk, "code": "ISO-9001"}


def test_add_product_barcode_switches_primary(db, client):
    product = cast(StockProduct, StockProductFactory())
    product.attach_barcode(code="1111111111111", is_primary=True)

    response = client.post(
        f"/{product.code}/barcodes",
        json={"code": "2222222222222", "is_primary": True},
    )

    assert response.status_code == 200
    old_barcode = Barcode.objects.get(code="1111111111111")
    new_barcode = Barcode.objects.get(code="2222222222222")
    assert old_barcode.is_primary is False
    assert new_barcode.is_primary is True


def test_get_product_audits(db, client) -> None:
    product = cast(StockProduct, StockProductFactory())

    older_log = audit_service.add_entry(
        product,
        action=AuditAction.CREATE,
        reason=AuditMessages.PRODUCT_CREATED.CS,
    )
    newer_log = audit_service.add_entry(
        product,
        action=AuditAction.UPDATE,
        reason=AuditMessages.PRODUCT_UPDATED.CS,
    )

    now = timezone.now()
    AuditLog.objects.filter(pk=older_log.pk).update(created=now - timedelta(minutes=10))  # type: ignore
    AuditLog.objects.filter(pk=newer_log.pk).update(created=now)  # type: ignore

    res = client.get(f"/{product.code}/audits")

    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data) == 2
    assert data[0]["source"] == "audit"
    assert data[0]["action"] == AuditAction.UPDATE
    assert data[1]["action"] == AuditAction.CREATE


def test_get_product_returns_dynamic_prices(db, client):
    product = cast(StockProduct, StockProductFactory())
    customer_for_override = CustomerFactory()
    StockProductPriceFactory(
        product=product,
        customer=customer_for_override,
        fixed_price=95,
    )
    customer_price = StockProductPriceCustomerFactory(
        product=product,
        fixed_price=90,
    )

    response = client.get(f"/{product.code}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["dynamic_prices"]) == 2
    codes = {item["customer"]["code"] for item in data["dynamic_prices"]}
    assert customer_price.customer.code in codes
    assert customer_for_override.code in codes
    assert all("fixed_price" in item for item in data["dynamic_prices"])
    assert all("discount_percent" in item for item in data["dynamic_prices"])


def test_get_product_includes_no_discount_flag(db, client):
    product = cast(StockProduct, StockProductFactory(no_discount=True))

    response = client.get(f"/{product.code}")

    assert response.status_code == 200
    assert response.json()["data"]["no_discount"] is True


def test_add_customer_dynamic_price(db, client):
    product = cast(StockProduct, StockProductFactory())
    customer = CustomerFactory()

    response = client.post(
        f"/{product.code}/prices",
        json={
            "fixed_price": 120,
            "customer_code": customer.code,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    added = next(
        item
        for item in data["dynamic_prices"]
        if item["customer"]["code"] == customer.code
    )
    assert added["customer"]["code"] == customer.code
    assert added["customer"]["name"] == customer.name
    assert added["fixed_price"] == 120.0


def test_update_dynamic_price(db, client):
    product = cast(StockProduct, StockProductFactory())
    price = StockProductPriceFactory(product=product, fixed_price=95)

    response = client.patch(
        f"/{product.code}/prices/{price.id}",
        json={
            "fixed_price": 80,
        },
    )

    assert response.status_code == 200
    price.refresh_from_db()
    assert float(price.fixed_price) == 80


def test_delete_dynamic_price(db, client):
    product = cast(StockProduct, StockProductFactory())
    price = StockProductPriceFactory(product=product, fixed_price=95)

    response = client.delete(f"/{product.code}/prices/{price.id}")

    assert response.status_code == 200
    assert StockProductPrice.objects.filter(id=price.id).exists() is False


@pytest.mark.parametrize(
    (
        "discount_mode",
        "discount_percent",
        "expected_source",
        "expected_reason_fragment",
    ),
    [
        ("customer", 15, "CUSTOMER_OVERRIDE", "Customer override"),
        ("group", 10, "CUSTOMER_GROUP", "Discount group"),
        ("none", 0, "BASE_PRICE", "Base selling price"),
    ],
)
def test_get_product_selling_price_lookup(
    db,
    client,
    discount_mode: str,
    discount_percent: int,
    expected_source: str,
    expected_reason_fragment: str,
):
    product = cast(StockProduct, StockProductFactory(base_price=200))
    customer = CustomerFactory.it()

    if discount_mode == "customer":
        StockProductPriceCustomerFactory(
            product=product,
            customer=customer,
            fixed_price=200 * (1 - discount_percent / 100),
        )
    elif discount_mode == "group":
        customer.discount_group = cast(
            PriceGroup,
            PriceGroupFactory(
                code="GROUP-LKP",
                name="Lookup Group",
                discount_percent=discount_percent,
            ),
        )
        customer.save(update_fields=["discount_group", "changed"])

    response = client.get(
        f"/{product.code}/selling-price?customer_code={customer.code}"
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["product_code"] == product.code
    assert data["customer_code"] == customer.code
    assert data["base_price"] == 200.0
    assert data["source"] == expected_source
    assert expected_reason_fragment in data["reason"]

    expected_price = round(200 * (1 - discount_percent / 100), 2)
    assert data["final_price"] == expected_price


def test_get_product_selling_price_lookup_customer_override_with_zero_base_price(
    db,
    client,
):
    product = cast(StockProduct, StockProductFactory(base_price=0))
    customer = CustomerFactory.it()
    StockProductPriceCustomerFactory(
        product=product,
        customer=customer,
        fixed_price=42,
    )

    response = client.get(
        f"/{product.code}/selling-price?customer_code={customer.code}"
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["base_price"] == 0.0
    assert data["final_price"] == 42.0
    assert data["discount_percent"] == 0.0


def test_get_product_selling_price_lookup_skips_discount_group_for_no_discount_product(
    db,
    client,
):
    product = cast(StockProduct, StockProductFactory(base_price=200, no_discount=True))
    customer = CustomerFactory.it()
    customer.discount_group = cast(
        PriceGroup,
        PriceGroupFactory(
            code="GROUP-NODISC",
            name="No Discount Group",
            discount_percent=25,
        ),
    )
    customer.save(update_fields=["discount_group", "changed"])

    response = client.get(
        f"/{product.code}/selling-price?customer_code={customer.code}"
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["base_price"] == 200.0
    assert data["final_price"] == 200.0
    assert data["discount_percent"] == 0.0
    assert data["source"] == "NO_DISCOUNT"
    assert "disabled" in data["reason"]


def test_get_product_selling_price_lookup_keeps_customer_override_for_no_discount_product(
    db,
    client,
):
    product = cast(StockProduct, StockProductFactory(base_price=200, no_discount=True))
    customer = CustomerFactory.it()
    customer.discount_group = cast(
        PriceGroup,
        PriceGroupFactory(
            code="GROUP-OVERRIDE",
            name="Override Group",
            discount_percent=25,
        ),
    )
    customer.save(update_fields=["discount_group", "changed"])
    StockProductPriceCustomerFactory(
        product=product,
        customer=customer,
        fixed_price=150,
    )

    response = client.get(
        f"/{product.code}/selling-price?customer_code={customer.code}"
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["final_price"] == 150.0
    assert data["source"] == "CUSTOMER_OVERRIDE"


def test_upsert_customer_price_override_creates_new_override(db, client):
    product = cast(StockProduct, StockProductFactory(base_price=200))
    customer = CustomerFactory.it()

    response = client.post(
        f"/{product.code}/selling-price/override",
        json={
            "customer_code": customer.code,
            "fixed_price": 150,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["source"] == "CUSTOMER_OVERRIDE"
    assert data["customer_code"] == customer.code
    assert data["final_price"] == 150.0

    stored = StockProductPrice.objects.get(product=product, customer=customer)
    assert float(stored.fixed_price) == 150.0


def test_upsert_customer_price_override_updates_existing_override(db, client):
    product = cast(StockProduct, StockProductFactory(base_price=200))
    customer = CustomerFactory.it()
    existing = StockProductPriceCustomerFactory(
        product=product,
        customer=customer,
        fixed_price=120,
    )

    response = client.post(
        f"/{product.code}/selling-price/override",
        json={
            "customer_code": customer.code,
            "fixed_price": 135,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["source"] == "CUSTOMER_OVERRIDE"
    assert data["final_price"] == 135.0

    existing.refresh_from_db()
    assert float(existing.fixed_price) == 135.0
    assert (
        StockProductPrice.objects.filter(product=product, customer=customer).count()
        == 1
    )


def test_discount_group_crud(db, client):
    create_response = client.post(
        "/pricing/discount-groups/D",
        json={
            "name": "Group D",
            "discount_percent": 17,
            "is_active": True,
        },
    )

    assert create_response.status_code == 200
    assert create_response.json()["data"]["code"] == "D"
    assert create_response.json()["data"]["discount_percent"] == 17.0

    update_response = client.patch(
        "/pricing/discount-groups/D",
        json={
            "name": "Group D Premium",
            "discount_percent": 18,
            "is_active": False,
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["data"]["name"] == "Group D Premium"
    assert update_response.json()["data"]["discount_percent"] == 18.0
    assert update_response.json()["data"]["is_active"] is False

    list_response = client.get("/pricing/discount-groups")
    assert list_response.status_code == 200
    assert any(group["code"] == "D" for group in list_response.json()["data"])

    delete_response = client.delete("/pricing/discount-groups/D")
    assert delete_response.status_code == 200
    assert all(group["code"] != "D" for group in delete_response.json()["data"])


def test_generate_barcode_ean13_default(db, client):
    response = client.post("/barcodes/generate", json={"barcode_type": "EAN13"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["barcode_type"] == "EAN13"
    assert len(data["code"]) == 13
    assert data["code"].isdigit()


def test_generate_barcode_ean13_with_prefix(db, client):
    response = client.post(
        "/barcodes/generate",
        json={"barcode_type": "EAN13", "prefix": "012345678901"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"] == "0123456789012"


def test_generate_barcode_ean13_with_country_code(db, client):
    response = client.post(
        "/barcodes/generate",
        json={"barcode_type": "EAN13", "country_code": "999"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"].startswith("999")
    assert len(data["code"]) == 13


def test_generate_barcode_ean8(db, client):
    response = client.post("/barcodes/generate", json={"barcode_type": "EAN8"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["barcode_type"] == "EAN8"
    assert len(data["code"]) == 8
    assert data["code"].isdigit()


def test_generate_barcode_upc(db, client):
    response = client.post("/barcodes/generate", json={"barcode_type": "UPC"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["barcode_type"] == "UPC"
    assert len(data["code"]) == 12
    assert data["code"].isdigit()


def test_generate_barcode_serial_with_prefix(db, client):
    response = client.post(
        "/barcodes/generate",
        json={
            "barcode_type": "SERIAL",
            "prefix": "SN",
            "length": 10,
            "numeric_only": True,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["barcode_type"] == "SERIAL"
    assert data["code"].startswith("SN")
    assert len(data["code"]) == 10
    assert data["code"][2:].isdigit()


def test_generate_barcode_serial_alphanumeric(db, client):
    response = client.post(
        "/barcodes/generate",
        json={
            "barcode_type": "SERIAL",
            "length": 12,
            "numeric_only": False,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["code"]) == 12
    assert data["code"].isalnum()


def test_generate_barcode_custom_digits_only(db, client):
    response = client.post(
        "/barcodes/generate",
        json={
            "barcode_type": "CUSTOM",
            "length": 15,
            "include_letters": False,
            "include_digits": True,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["code"]) == 15
    assert data["code"].isdigit()


def test_generate_barcode_custom_with_prefix(db, client):
    response = client.post(
        "/barcodes/generate",
        json={
            "barcode_type": "CUSTOM",
            "prefix": "PROD",
            "length": 12,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"].startswith("PROD")
    assert len(data["code"]) == 12


def test_update_product_customs_weight(db, client):
    product = cast(
        StockProduct,
        StockProductFactory(unit_weight=0, customs_declaration_group=None),
    )

    response = client.patch(
        f"/{product.code}/customs-weight",
        json={"unit_weight": 12.5, "customs_declaration_group": "  8471 30  "},
    )

    assert response.status_code == 200
    product.refresh_from_db()
    assert float(product.unit_weight) == 12.5
    assert product.customs_declaration_group == "8471 30"
    audit = AuditLog.objects.filter(action=AuditAction.UPDATE).last()
    assert audit is not None
    assert "unit_weight" in audit.changes


@pytest.mark.parametrize("code", ["", "   ", None])
def test_update_product_customs_weight_blank_code_becomes_none(db, client, code):
    product = cast(StockProduct, StockProductFactory(customs_declaration_group="X"))

    response = client.patch(
        f"/{product.code}/customs-weight",
        json={"unit_weight": 1, "customs_declaration_group": code},
    )

    assert response.status_code == 200
    product.refresh_from_db()
    assert product.customs_declaration_group is None


@pytest.mark.parametrize(
    "payload",
    [
        {"unit_weight": 0},
        {"unit_weight": -1},
        {},
        {"unit_weight": 1, "customs_declaration_group": "x" * 256},
    ],
)
def test_update_product_customs_weight_invalid(db, client, payload):
    product = cast(StockProduct, StockProductFactory(unit_weight=5))

    response = client.patch(f"/{product.code}/customs-weight", json=payload)

    assert response.status_code == 422
    product.refresh_from_db()
    assert float(product.unit_weight) == 5


def test_update_product_customs_weight_unknown_product(db, client):
    # 404 mapping lives in the global API exception handler, not the router
    with pytest.raises(StockProduct.DoesNotExist):
        client.patch("/NOPE/customs-weight", json={"unit_weight": 1})


def test_create_product_negative_weight_rejected(db, client):
    response = client.post(
        "/",
        json={
            "name": "Neg",
            "code": "PRD-NEG",
            "type": "Finished Good",
            "unit": "KS",
            "unit_weight": -1,
        },
    )

    assert response.status_code == 422


def _put_body(product: StockProduct, **overrides) -> dict:
    body = {
        "name": product.name,
        "code": product.code,
        "type": product.type.name,
        "unit": product.unit_of_measure.name,
        "base_price": float(product.base_price),
        "purchase_price": float(product.purchase_price),
    }
    return body | overrides


def _age_price_timestamps(product: StockProduct) -> datetime:
    old = timezone.now() - timedelta(days=30)
    StockProduct.objects.filter(pk=product.pk).update(
        purchase_price_changed=old, base_price_changed=old
    )
    return old


def test_create_product_sets_price_timestamps(db, client):
    before = timezone.now()
    response = client.post(
        "/",
        json={
            "name": "Stamped",
            "code": "PRD-STAMP-001",
            "type": "Finished Good",
            "unit": "KS",
            "base_price": 10,
            "purchase_price": 5,
        },
    )

    assert response.status_code == 200
    product = StockProduct.objects.get(code="PRD-STAMP-001")
    assert product.purchase_price_changed >= before
    assert product.base_price_changed >= before
    data = response.json()["data"]
    assert data["purchase_price_changed"]
    assert data["base_price_changed"]


@pytest.mark.parametrize(
    ("overrides", "purchase_bumped", "base_bumped"),
    [
        ({"purchase_price": 99}, True, False),
        ({"base_price": 99}, False, True),
        ({"purchase_price": 99, "base_price": 99}, True, True),
        ({"name": "Renamed"}, False, False),
        ({}, False, False),
    ],
)
def test_update_product_bumps_only_changed_price_timestamps(
    db, client, overrides, purchase_bumped, base_bumped
):
    product = cast(
        StockProduct,
        StockProductFactory(base_price=10, purchase_price=5),
    )
    old = _age_price_timestamps(product)

    response = client.put(f"/{product.code}", json=_put_body(product, **overrides))

    assert response.status_code == 200
    product.refresh_from_db()
    assert (product.purchase_price_changed > old) is purchase_bumped
    assert (product.base_price_changed > old) is base_bumped


def test_price_timestamp_ignores_sub_cent_noise(db):
    product = cast(StockProduct, StockProductFactory(purchase_price=5))
    old = _age_price_timestamps(product)

    product = StockProduct.objects.get(pk=product.pk)
    product.purchase_price = Decimal("5.001")  # persisted as 5.00
    product.save()

    product.refresh_from_db()
    assert product.purchase_price_changed == old


def test_price_timestamp_bumped_with_update_fields_and_repeated_saves(db):
    product = cast(StockProduct, StockProductFactory(purchase_price=5))
    old = _age_price_timestamps(product)

    product = StockProduct.objects.get(pk=product.pk)
    product.purchase_price = Decimal("7")
    product.save(update_fields=["purchase_price"])
    product.refresh_from_db()
    bumped = product.purchase_price_changed
    assert bumped > old

    # unchanged re-save must not bump again
    product.save()
    product.refresh_from_db()
    assert product.purchase_price_changed == bumped


def test_average_purchase_price_recalculation_bumps_timestamp(db):
    product = cast(StockProduct, StockProductFactory(purchase_price=10))
    old = _age_price_timestamps(product)

    WarehouseService.recalculate_average_purchase_price(
        product.code, Decimal("1"), Decimal("20"), RequestContext(user_id=None)
    )

    product.refresh_from_db()
    assert product.purchase_price_changed > old
    assert product.base_price_changed == old


def test_update_product_base_price(db, client):
    product = cast(StockProduct, StockProductFactory(base_price=100, purchase_price=70))

    response = client.patch(f"/{product.code}/base-price", json={"base_price": 123.45})

    assert response.status_code == 200
    assert response.json()["data"]["base_price"] == 123.45
    product.refresh_from_db()
    assert float(product.base_price) == 123.45
    # purchase price is never touched
    assert float(product.purchase_price) == 70
    audit = AuditLog.objects.filter(action=AuditAction.UPDATE).last()
    assert audit is not None
    assert "base_price" in audit.changes


def test_update_product_base_price_zero_allowed(db, client):
    product = cast(StockProduct, StockProductFactory(base_price=100))

    response = client.patch(f"/{product.code}/base-price", json={"base_price": 0})

    assert response.status_code == 200
    product.refresh_from_db()
    assert float(product.base_price) == 0


@pytest.mark.parametrize("payload", [{"base_price": -0.01}, {}, {"base_price": "abc"}])
def test_update_product_base_price_invalid(db, client, payload):
    product = cast(StockProduct, StockProductFactory(base_price=100))

    response = client.patch(f"/{product.code}/base-price", json=payload)

    assert response.status_code == 422
    product.refresh_from_db()
    assert float(product.base_price) == 100


def test_update_product_base_price_unknown_product(db, client):
    with pytest.raises(StockProduct.DoesNotExist):
        client.patch("/NOPE/base-price", json={"base_price": 1})


def test_update_product_base_price_bumps_only_base_price_timestamp(db, client):
    product = cast(StockProduct, StockProductFactory(base_price=100, purchase_price=70))
    old = _age_price_timestamps(product)

    response = client.patch(f"/{product.code}/base-price", json={"base_price": 120})

    assert response.status_code == 200
    product.refresh_from_db()
    assert product.base_price_changed > old
    assert product.purchase_price_changed == old
