import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.bank_accounts import routes
from apps.warehouse.api.routes.invoice_payment_methods import (
    routes as payment_method_routes,
)
from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.models.orders import BankAccount
from apps.warehouse.tests.factories.order import (
    BankAccountFactory,
    InvoiceFactory,
    InvoicePaymentMethodFactory,
)

VALID_IBAN = "CZ6508000000192000145399"


def test_list_bank_accounts_with_search(db) -> None:
    client = TestClient(routes)
    BankAccountFactory.it(name="Fio CZK")
    BankAccountFactory.it(name="Raiffeisen EUR")

    res = client.get("/?search_term=fio")

    assert res.status_code == 200
    assert [a["name"] for a in res.json()["data"]] == ["Fio CZK"]


def test_create_bank_account_normalizes_iban(db) -> None:
    client = TestClient(routes)

    res = client.post(
        "/",
        json={
            "name": " Fio ",
            "iban": "cz65 0800 0000 1920 0014 5399",
            "swift": "gibaczpx",
            "currency": "EUR",
        },
    )

    assert res.status_code == 200
    data = res.json()["data"]
    assert data["name"] == "Fio"
    assert data["iban"] == VALID_IBAN
    assert data["swift"] == "GIBACZPX"
    assert data["currency"] == "EUR"


@pytest.mark.parametrize(
    "iban",
    ["CZ6508000000192000145398", "XX", "12345", "CZ65 0800 0000 1920 0014 539"],
)
def test_create_bank_account_rejects_invalid_iban(db, iban) -> None:
    client = TestClient(routes)

    with pytest.raises(WarehouseItemBadRequestError):
        client.post("/", json={"name": "Fio", "iban": iban})

    assert not BankAccount.objects.exists()


def test_create_bank_account_without_iban_is_allowed(db) -> None:
    client = TestClient(routes)

    res = client.post("/", json={"name": "Local", "account_number": "123/0100"})

    assert res.status_code == 200
    assert res.json()["data"]["iban"] == ""


@pytest.mark.parametrize("name", ["", "   "])
def test_create_bank_account_rejects_blank_name(db, name) -> None:
    client = TestClient(routes)

    with pytest.raises(WarehouseItemBadRequestError):
        client.post("/", json={"name": name})


def test_create_bank_account_rejects_duplicate_name(db) -> None:
    client = TestClient(routes)
    BankAccountFactory.it(name="Fio")

    with pytest.raises(WarehouseItemBadRequestError):
        client.post("/", json={"name": "Fio"})


def test_update_bank_account(db) -> None:
    client = TestClient(routes)
    account = BankAccountFactory.it(name="Fio")

    res = client.put(f"/{account.id}", json={"name": "Fio 2", "bank_name": "Fio banka"})

    assert res.status_code == 200
    assert res.json()["data"]["name"] == "Fio 2"
    assert res.json()["data"]["iban"] == ""  # full replace


def test_update_bank_account_rejects_name_of_another(db) -> None:
    client = TestClient(routes)
    BankAccountFactory.it(name="A")
    other = BankAccountFactory.it(name="B")

    with pytest.raises(WarehouseItemBadRequestError):
        client.put(f"/{other.id}", json={"name": "A"})
    assert client.put(f"/{other.id}", json={"name": "B"}).status_code == 200


def test_delete_bank_account_nulls_references(db) -> None:
    client = TestClient(routes)
    account = BankAccountFactory.it()
    method = InvoicePaymentMethodFactory.it(bank_account=account)
    invoice = InvoiceFactory.it(bank_account=account)

    res = client.delete(f"/{account.id}")

    assert res.status_code == 200
    method.refresh_from_db()
    invoice.refresh_from_db()
    assert method.bank_account is None
    assert invoice.bank_account is None


def test_payment_method_links_bank_account(db) -> None:
    client = TestClient(payment_method_routes)
    account = BankAccountFactory.it(name="Fio")

    created = client.post("/", json={"name": "Bank", "bank_account_id": account.id})
    assert created.status_code == 200
    assert created.json()["data"]["bank_account"]["name"] == "Fio"

    method_id = created.json()["data"]["id"]
    cleared = client.put(f"/{method_id}", json={"name": "Bank"})
    assert cleared.json()["data"]["bank_account"] is None

    listed = client.put(
        f"/{method_id}", json={"name": "Bank", "bank_account_id": account.id}
    )
    assert listed.json()["data"]["bank_account"]["id"] == account.id


def test_payment_method_rejects_unknown_bank_account(db) -> None:
    client = TestClient(payment_method_routes)

    with pytest.raises(WarehouseItemBadRequestError):
        client.post("/", json={"name": "Bank", "bank_account_id": 9999})
