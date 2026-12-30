from typing import cast

import pytest
from ninja.testing import TestClient

from apps.warehouse.core.exceptions import WarehouseGenericError
from apps.warehouse.core.schemas.customer import GetCustomersResponse
from apps.warehouse.models.customer import Customer
from apps.warehouse.tests.factories.product import PriceGroupFactory
from apps.warehouse.tests.factories.customer import CustomerFactoryWithContacts
from apps.warehouse.tests.factories.order import (
    BankAccountFactory,
    InvoicePaymentMethodFactory,
)
from apps.warehouse.api.routes.customer import routes


@pytest.fixture
def client() -> TestClient:
    return TestClient(routes)


def test_get_all_customers(db, client) -> None:
    customer_model = cast(Customer, CustomerFactoryWithContacts())

    res = client.get("/")
    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1

    customer = response.data[0]
    assert customer.name == customer_model.name
    assert customer.customer_type == customer_model.customer_type
    assert customer.code == customer_model.code


def test_get_self_customer(db, client) -> None:
    self_customer = cast(Customer, CustomerFactoryWithContacts(is_self=True))

    res = client.get("/self")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["code"] == self_customer.code
    assert data["is_self"] is True


def test_get_customers_filter_self_returns_paginated_single_item(db, client) -> None:
    self_customer = cast(Customer, CustomerFactoryWithContacts(is_self=True))
    CustomerFactoryWithContacts(is_self=False)

    res = client.get("/?is_self=true")

    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1
    assert response.data[0].code == self_customer.code
    assert response.data[0].is_self is True


def test_get_customers_filter_self_returns_empty_array_when_missing(db, client) -> None:
    CustomerFactoryWithContacts(is_self=False)

    res = client.get("/?is_self=true")

    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 0
    assert response.next is None
    assert response.previous is None
    assert response.data == []


@pytest.mark.parametrize("flag", ["false", "False", "0"])
def test_get_all_customers_active(db, client, flag) -> None:
    inactive = cast(Customer, CustomerFactoryWithContacts(is_valid=False))
    active = cast(Customer, CustomerFactoryWithContacts(is_valid=True))

    res = client.get("/")
    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1

    customer = response.data[0]
    assert customer.name == active.name
    assert customer.customer_type == active.customer_type
    assert customer.code == active.code

    res = client.get(f"/?is_active={flag}")
    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1

    customer = response.data[0]
    assert customer.name == inactive.name
    assert customer.customer_type == inactive.customer_type
    assert customer.code == inactive.code


@pytest.mark.parametrize("flag", ["true", "True", "1"])
def test_get_all_customers_deleted(db, client, flag) -> None:
    active = cast(Customer, CustomerFactoryWithContacts(is_deleted=False))
    deleted = cast(Customer, CustomerFactoryWithContacts(is_deleted=True))

    res = client.get("/")
    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1

    customer = response.data[0]
    assert customer.name == active.name
    assert customer.customer_type == active.customer_type
    assert customer.code == active.code

    res = client.get(f"/?is_deleted={flag}")
    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1

    customer = response.data[0]
    assert customer.name == deleted.name
    assert customer.customer_type == deleted.customer_type
    assert customer.code == deleted.code


@pytest.mark.parametrize(
    "attr", ["name", "code", "tax_identification", "identification"]
)
def test_get_all_customers_search_by_attribute(db, client, attr) -> None:
    CustomerFactoryWithContacts.create_batch(10)
    customer_model = cast(
        Customer, CustomerFactoryWithContacts(**{attr: "Test123456Customer"})
    )

    res = client.get("/?search_term=123456")
    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert response.count == 1
    assert response.next is None
    assert response.previous is None
    assert len(response.data) == 1

    customer = response.data[0]
    assert customer.name == customer_model.name
    assert customer.customer_type == customer_model.customer_type
    assert customer.code == customer_model.code


def test_assign_customer_discount_group(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())
    discount_group = PriceGroupFactory(code="A", name="Group A", discount_percent=5)

    res = client.patch(
        f"/{customer.code}/discount-group",
        json={"discount_group_code": discount_group.code},
    )

    assert res.status_code == 200
    assert res.json()["data"]["discount_group"]["code"] == "A"
    assert res.json()["data"]["discount_group"]["discount_percent"] == 5.0


def test_unassign_customer_discount_group(db, client) -> None:
    discount_group = PriceGroupFactory(code="B", name="Group B", discount_percent=10)
    customer = cast(
        Customer, CustomerFactoryWithContacts(discount_group=discount_group)
    )

    res = client.patch(
        f"/{customer.code}/discount-group",
        json={"discount_group_code": None},
    )

    assert res.status_code == 200
    assert res.json()["data"]["discount_group"] is None


# ============ CRUD TESTS ============


def test_create_customer(db, client) -> None:
    """Test creating a new customer"""
    from apps.warehouse.tests.factories.customer import CustomerGroupFactory

    group = CustomerGroupFactory()
    payment_method = InvoicePaymentMethodFactory.it(name="Bank transfer")

    res = client.post(
        "/",
        json={
            "code": "NEWCUST001",
            "name": "New Customer Inc.",
            "customer_type": "FIRMA",
            "price_type": "FIRMY",
            "customer_group_code": group.code,
            "email": "contact@newcust.com",
            "phone": "+420123456789",
            "street": "Main St 123",
            "city": "Prague",
            "postal_code": "11000",
            "state": "CZ",
            "is_self": True,
            "default_payment_method_name": payment_method.name,
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["code"] == "NEWCUST001"
    assert data["name"] == "New Customer Inc."
    assert data["customer_type"] == "FIRMA"
    assert data["group"]["code"] == group.code
    assert data["is_self"] is True
    assert data["default_payment_method"]["name"] == payment_method.name


def test_update_customer(db, client) -> None:
    """Test updating an existing customer"""
    customer = cast(Customer, CustomerFactoryWithContacts())
    payment_method = InvoicePaymentMethodFactory.it(name="Cash")

    res = client.put(
        f"/{customer.code}",
        json={
            "code": customer.code,
            "name": "Updated Customer Name",
            "customer_type": customer.customer_type,
            "price_type": customer.price_type,
            "customer_group_code": customer.customer_group.code,  # type: ignore[union-attr]
            "email": "newemail@example.com",
            "phone": "+999999999",
            "is_self": True,
            "default_payment_method_name": payment_method.name,
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["name"] == "Updated Customer Name"
    assert data["email"] == "newemail@example.com"
    assert data["phone"] == "+999999999"
    assert data["is_self"] is True
    assert data["default_payment_method"]["name"] == payment_method.name


@pytest.mark.parametrize("with_account", [True, False])
def test_customer_default_payment_method_exposes_bank_account(
    db, client, with_account
) -> None:
    account = BankAccountFactory.it() if with_account else None
    method = InvoicePaymentMethodFactory.it(name="Transfer", bank_account=account)
    customer = cast(Customer, CustomerFactoryWithContacts())
    customer.default_payment_method = method
    customer.save()

    res = client.get(f"/{customer.code}")

    assert res.status_code == 200
    payment = res.json()["data"]["default_payment_method"]
    assert payment["bank_account_id"] == (account.pk if account else None)


def test_delete_customer_soft_delete(db, client) -> None:
    """Test deleting a customer (soft delete)"""
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.delete(f"/{customer.code}")

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["is_deleted"] is True

    # Verify in DB
    customer.refresh_from_db()
    assert customer.is_deleted is True


def test_create_contact_person(db, client) -> None:
    """Test creating a new contact person"""
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.post(
        f"/{customer.code}/contacts",
        json={
            "first_name": "John",
            "last_name": "Doe",
            "email": "john@example.com",
            "phone": "+420123456789",
            "title_pre": "Ing.",
            "birth_date": "1990-01-15",
        },
    )

    assert res.status_code == 200
    data = res.json()
    assert data["first_name"] == "John"
    assert data["last_name"] == "Doe"
    assert data["email"] == "john@example.com"


def test_create_contact_person_minimal(db, client) -> None:
    """Test creating contact person with minimal required fields"""
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.post(
        f"/{customer.code}/contacts",
        json={
            "first_name": "Jane",
            "last_name": "Smith",
        },
    )

    assert res.status_code == 200
    data = res.json()
    assert data["first_name"] == "Jane"
    assert data["last_name"] == "Smith"


def test_update_contact_person(db, client) -> None:
    """Test updating an existing contact person"""

    customer = cast(Customer, CustomerFactoryWithContacts())
    contact = customer.contacts.first()
    assert contact is not None

    res = client.put(
        f"/{customer.code}/contacts/{contact.id}",
        json={
            "first_name": contact.first_name,
            "last_name": "UpdatedLastName",
            "email": "updated@example.com",
            "phone": contact.phone,
        },
    )

    assert res.status_code == 200
    data = res.json()
    assert data["last_name"] == "UpdatedLastName"
    assert data["email"] == "updated@example.com"


def test_delete_contact_person_soft_delete(db, client) -> None:
    """Test deleting a contact person (soft delete)"""
    customer = cast(Customer, CustomerFactoryWithContacts())
    contact = customer.contacts.first()
    assert contact is not None
    contact_id = contact.id

    res = client.delete(f"/{customer.code}/contacts/{contact_id}")

    assert res.status_code == 200
    data = res.json()
    assert data["is_deleted"] is True

    # Verify in DB
    contact.refresh_from_db()
    assert contact.is_deleted is True


def test_get_customer_contacts(db, client) -> None:
    """Test getting all contact persons for a customer"""
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.get(f"/{customer.code}/contacts")

    assert res.status_code == 200
    contacts = res.json()
    assert len(contacts) == 2  # CustomerFactoryWithContacts creates 2 contacts
    assert all(not c["is_deleted"] for c in contacts)


def test_contact_fields_validation(db, client) -> None:
    """Test that contact creation validates required fields"""
    customer = cast(Customer, CustomerFactoryWithContacts())

    # Missing required first_name
    res = client.post(
        f"/{customer.code}/contacts",
        json={
            "last_name": "Doe",
        },
    )

    assert res.status_code != 200


def _customer_payload(customer: Customer, **overrides) -> dict:
    return {
        "code": customer.code,
        "name": customer.name,
        "customer_type": customer.customer_type,
        "price_type": customer.price_type,
        "customer_group_code": (
            customer.customer_group.code if customer.customer_group else None
        ),
        **overrides,
    }


def test_customer_is_buyer_by_default(db, client) -> None:
    from apps.warehouse.tests.factories.customer import CustomerGroupFactory

    group = CustomerGroupFactory()
    res = client.post(
        "/",
        json={
            "code": "NEWBUYER",
            "name": "Buyer",
            "customer_type": "FIRMA",
            "price_type": "FIRMY",
            "customer_group_code": group.code,
        },
    )

    assert res.status_code == 200
    assert res.json()["data"]["is_supplier"] is False
    assert Customer.objects.get(code="NEWBUYER").is_supplier is False


@pytest.mark.parametrize("is_supplier", [True, False])
def test_update_customer_is_supplier(db, client, is_supplier) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(is_supplier=not is_supplier))

    res = client.put(
        f"/{customer.code}",
        json=_customer_payload(customer, is_supplier=is_supplier),
    )

    assert res.status_code == 200
    assert res.json()["data"]["is_supplier"] is is_supplier
    customer.refresh_from_db()
    assert customer.is_supplier is is_supplier


def test_update_customer_without_is_supplier_resets_to_buyer(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(is_supplier=True))

    res = client.put(f"/{customer.code}", json=_customer_payload(customer))

    assert res.status_code == 200
    assert res.json()["data"]["is_supplier"] is False


def test_customer_minimum_item_value_defaults(db, client) -> None:
    from apps.warehouse.tests.factories.customer import CustomerGroupFactory

    group = CustomerGroupFactory()
    res = client.post(
        "/",
        json={
            "code": "NEWMIN",
            "name": "Min",
            "customer_type": "FIRMA",
            "price_type": "FIRMY",
            "customer_group_code": group.code,
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["minimum_item_value_enabled"] is True
    assert data["minimum_item_value"] is None


@pytest.mark.parametrize(
    "enabled, minimum",
    [(True, None), (True, 0), (True, 12.5), (False, None), (False, 12.5)],
)
def test_update_customer_minimum_item_value(db, client, enabled, minimum) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.put(
        f"/{customer.code}",
        json=_customer_payload(
            customer, minimum_item_value_enabled=enabled, minimum_item_value=minimum
        ),
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["minimum_item_value_enabled"] is enabled
    assert data["minimum_item_value"] == minimum
    customer.refresh_from_db()
    assert customer.minimum_item_value_enabled is enabled
    assert (
        None
        if customer.minimum_item_value is None
        else float(customer.minimum_item_value)
    ) == minimum


def test_update_customer_rejects_negative_minimum_item_value(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.put(
        f"/{customer.code}",
        json=_customer_payload(customer, minimum_item_value=-1),
    )

    assert res.status_code == 422


@pytest.mark.parametrize("flag", [True, False])
def test_update_customer_requires_own_codes(db, client, flag) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(requires_own_codes=not flag))

    res = client.put(
        f"/{customer.code}",
        json=_customer_payload(customer, requires_own_codes=flag),
    )

    assert res.status_code == 200
    assert res.json()["data"]["requires_own_codes"] is flag
    customer.refresh_from_db()
    assert customer.requires_own_codes is flag


@pytest.mark.parametrize(
    "raw, stored",
    [
        ("", ""),
        ("   ", ""),
        ("a@x.cz", "a@x.cz"),
        ("a@x.cz,b@y.cz", "a@x.cz, b@y.cz"),
        ("  a@x.cz ,\t b@y.cz  ", "a@x.cz, b@y.cz"),
        ("a@x.cz, a@x.cz,b@y.cz,a@x.cz", "a@x.cz, b@y.cz"),
        ("a@x.cz,, ,", "a@x.cz"),
    ],
)
def test_update_customer_invoice_emails_are_normalised(db, client, raw, stored) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.put(
        f"/{customer.code}", json=_customer_payload(customer, invoice_emails=raw)
    )

    assert res.status_code == 200
    assert res.json()["data"]["invoice_emails"] == stored
    customer.refresh_from_db()
    assert customer.invoice_emails == stored


@pytest.mark.parametrize(
    "raw",
    [
        "not-an-address",
        "a@x.cz, nope",
        "a@x.cz;b@y.cz",
        "a@",
        "@x.cz",
        # normalised value ("a@x.cz, ...") exceeds the 500 chars column
        ",".join(f"u{i:03d}@example.com" for i in range(30)),
    ],
)
def test_update_customer_rejects_bad_invoice_emails(db, client, raw) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(invoice_emails="ok@x.cz"))

    res = client.put(
        f"/{customer.code}", json=_customer_payload(customer, invoice_emails=raw)
    )

    assert res.status_code == 422
    customer.refresh_from_db()
    assert customer.invoice_emails == "ok@x.cz"


def test_create_customer_invoice_emails(db, client) -> None:
    from apps.warehouse.tests.factories.customer import CustomerGroupFactory

    group = CustomerGroupFactory()
    payload = {
        "code": "BILLING",
        "name": "Billing",
        "customer_type": "FIRMA",
        "price_type": "FIRMY",
        "customer_group_code": group.code,
    }

    res = client.post("/", json={**payload, "invoice_emails": " a@x.cz,b@y.cz "})
    assert res.status_code == 200
    assert res.json()["data"]["invoice_emails"] == "a@x.cz, b@y.cz"
    assert Customer.objects.get(code="BILLING").invoice_emails == "a@x.cz, b@y.cz"

    res = client.post("/", json={**payload, "code": "BAD", "invoice_emails": "nope"})
    assert res.status_code == 422
    assert not Customer.objects.filter(code="BAD").exists()


def test_customer_invoice_emails_default_blank(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())

    res = client.get(f"/{customer.code}")

    assert res.json()["data"]["invoice_emails"] == ""


def test_get_inactive_customers_never_returns_deleted(db, client) -> None:
    inactive = cast(
        Customer, CustomerFactoryWithContacts(is_valid=False, is_deleted=False)
    )
    CustomerFactoryWithContacts(is_valid=False, is_deleted=True)

    res = client.get("/?is_active=false")

    assert res.status_code == 200
    response = GetCustomersResponse(**res.data)
    assert [c.code for c in response.data] == [inactive.code]


@pytest.mark.parametrize(("term", "expected"), [("Alpha", 1), ("Beta", 0)])
def test_get_inactive_customers_respects_search_term(
    db, client, term, expected
) -> None:
    CustomerFactoryWithContacts(is_valid=False, name="Alpha Inactive")
    CustomerFactoryWithContacts(is_valid=True, name="Beta Active")

    res = client.get(f"/?is_active=false&search_term={term}")

    assert res.status_code == 200
    assert GetCustomersResponse(**res.data).count == expected


# ============ PATCH /flags ============

FLAG_FIELDS = [
    "is_self",
    "is_supplier",
    "requires_origin_country",
    "requires_own_codes",
    "requires_order_email",
    "minimum_item_value_enabled",
    "data_collection_agreement",
    "marketing_data_use_agreement",
    "is_valid",
    "is_deleted",
]


def _audit_count(customer: Customer) -> int:
    from apps.warehouse.models.audit import AuditLog

    return AuditLog.objects.for_object(customer).count()


@pytest.mark.parametrize("field", FLAG_FIELDS)
@pytest.mark.parametrize("value", [True, False])
def test_patch_customer_flag(db, client, field, value) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(**{field: not value}))
    others = {f: getattr(customer, f) for f in FLAG_FIELDS if f != field}

    res = client.patch(f"/{customer.code}/flags", json={field: value})

    assert res.status_code == 200
    assert res.json()["data"][field] is value
    customer.refresh_from_db()
    assert getattr(customer, field) is value
    assert {f: getattr(customer, f) for f in others} == others
    assert _audit_count(customer) == 1


def test_patch_customer_flags_leaves_other_fields_untouched(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(is_supplier=False))
    name, email = customer.name, customer.email

    client.patch(f"/{customer.code}/flags", json={"is_supplier": True})

    customer.refresh_from_db()
    assert (customer.name, customer.email) == (name, email)


@pytest.mark.parametrize("body", [{}, {"is_supplier": None}])
def test_patch_customer_flags_empty_is_noop(db, client, body) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(is_supplier=False))

    res = client.patch(f"/{customer.code}/flags", json=body)

    assert res.status_code == 200
    assert res.json()["data"]["is_supplier"] is False
    assert _audit_count(customer) == 0


def test_patch_customer_flags_unchanged_value_writes_no_audit(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(is_supplier=True))

    res = client.patch(f"/{customer.code}/flags", json={"is_supplier": True})

    assert res.status_code == 200
    assert _audit_count(customer) == 0


def test_patch_customer_flags_unknown_code(db, client) -> None:
    with pytest.raises(Customer.DoesNotExist):
        client.patch("/nope/flags", json={"is_supplier": True})


def test_patch_customer_flags_rejects_second_self(db, client) -> None:
    from apps.warehouse.core.exceptions import WarehouseGenericError

    CustomerFactoryWithContacts(is_self=True)
    other = cast(Customer, CustomerFactoryWithContacts(is_self=False))

    with pytest.raises(WarehouseGenericError, match="Only one"):
        client.patch(f"/{other.code}/flags", json={"is_self": True})

    other.refresh_from_db()
    assert other.is_self is False
    assert _audit_count(other) == 0


def test_patch_customer_flags_self_on_deleted_customer_allowed(db, client) -> None:
    CustomerFactoryWithContacts(is_self=True)
    other = cast(Customer, CustomerFactoryWithContacts(is_deleted=True))

    res = client.patch(f"/{other.code}/flags", json={"is_self": True})

    assert res.status_code == 200


def test_patch_customer_flags_undelete_second_self_rejected(db, client) -> None:
    from apps.warehouse.core.exceptions import WarehouseGenericError

    CustomerFactoryWithContacts(is_self=True)
    other = cast(Customer, CustomerFactoryWithContacts(is_self=True, is_deleted=True))

    with pytest.raises(WarehouseGenericError):
        client.patch(f"/{other.code}/flags", json={"is_deleted": False})


def test_assign_discount_group_unknown_group(db, client) -> None:
    from apps.warehouse.core.exceptions import WarehouseGenericError

    customer = cast(Customer, CustomerFactoryWithContacts())

    with pytest.raises(WarehouseGenericError):
        client.patch(
            f"/{customer.code}/discount-group", json={"discount_group_code": "ZZZ"}
        )


@pytest.mark.parametrize("group_code", [None, ""])
def test_create_customer_without_group(db, client, group_code) -> None:
    payload = {
        "code": "NOGRP001",
        "name": "No Group Inc.",
        "customer_type": "FIRMA",
        "price_type": "FIRMY",
        "customer_group_code": group_code,
    }
    if group_code is None:
        payload.pop("customer_group_code")  # omitted entirely

    res = client.post("/", json=payload)

    assert res.status_code == 200
    assert res.json()["data"]["group"] is None
    assert Customer.objects.get(code="NOGRP001").customer_group is None


def test_create_customer_unknown_group_fails(db, client) -> None:
    with pytest.raises(WarehouseGenericError):
        client.post(
            "/",
            json={
                "code": "BADGRP001",
                "name": "Bad Group",
                "customer_type": "FIRMA",
                "price_type": "FIRMY",
                "customer_group_code": "does-not-exist",
            },
        )

    assert not Customer.objects.filter(code="BADGRP001").exists()


@pytest.mark.parametrize("group_code", [None, ""])
def test_update_customer_clears_group(db, client, group_code) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts())
    assert customer.customer_group is not None

    res = client.put(
        f"/{customer.code}",
        json=_customer_payload(customer, customer_group_code=group_code),
    )

    assert res.status_code == 200
    assert res.json()["data"]["group"] is None
    customer.refresh_from_db()
    assert customer.customer_group is None


def test_update_customer_sets_group_on_groupless_customer(db, client) -> None:
    from apps.warehouse.tests.factories.customer import CustomerGroupFactory

    customer = cast(Customer, CustomerFactoryWithContacts(customer_group=None))
    group = CustomerGroupFactory()

    res = client.put(
        f"/{customer.code}",
        json=_customer_payload(customer, customer_group_code=group.code),
    )

    assert res.status_code == 200
    assert res.json()["data"]["group"]["code"] == group.code


def test_get_customers_with_and_without_group(db, client) -> None:
    CustomerFactoryWithContacts(customer_group=None)
    CustomerFactoryWithContacts()

    res = client.get("/")

    assert res.status_code == 200
    groups = [c["group"] for c in res.json()["data"]]
    assert len(groups) == 2
    assert groups.count(None) == 1


def test_get_customer_detail_without_group(db, client) -> None:
    customer = cast(Customer, CustomerFactoryWithContacts(customer_group=None))

    res = client.get(f"/{customer.code}")

    assert res.status_code == 200
    assert res.json()["data"]["group"] is None
