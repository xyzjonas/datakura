"""customer = requester (zadavatel), supplier = workplace (dodavatel / výrobce)."""

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.manufacturing_orders import routes as mfg_routes
from apps.warehouse.models.manufacturing import ManufacturingOrderState
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.manufacturing import ManufacturingOrderFactory


@pytest.fixture
def client() -> TestClient:
    return TestClient(mfg_routes)


@pytest.mark.django_db
class TestPartyRoles:
    @pytest.mark.parametrize("is_external", [False, True])
    def test_create_keeps_requester_and_workplace_separate(self, client, is_external):
        requester = CustomerFactory.it()
        workplace = CustomerFactory.it()
        res = client.post(
            "",
            json={
                "customer_code": requester.code,
                "supplier_code": workplace.code,
                "is_external": is_external,
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["customer"]["code"] == requester.code
        assert data["supplier"]["code"] == workplace.code

    def test_internal_order_has_same_party_in_both_roles(self, client):
        own = CustomerFactory.it()
        res = client.post(
            "",
            json={
                "customer_code": own.code,
                "supplier_code": own.code,
                "is_external": False,
            },
        )
        data = res.json()["data"]
        assert data["customer"]["code"] == data["supplier"]["code"] == own.code

    def test_missing_codes_fall_back_to_default_party(self, client):
        res = client.post("", json={})
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["customer"] is not None
        assert data["supplier"] is not None

    def test_detail_returns_both_roles(self, client):
        requester = CustomerFactory.it()
        workplace = CustomerFactory.it()
        order = ManufacturingOrderFactory.it(customer=requester, supplier=workplace)
        res = client.get(f"/{order.code}")
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["customer"]["code"] == requester.code
        assert data["supplier"]["code"] == workplace.code

    def test_update_without_codes_keeps_existing_parties(self, client):
        requester = CustomerFactory.it()
        workplace = CustomerFactory.it()
        order = ManufacturingOrderFactory.it(
            customer=requester, supplier=workplace, state=ManufacturingOrderState.DRAFT
        )
        res = client.put(f"/{order.code}", json={"description": "changed"})
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["customer"]["code"] == requester.code
        assert data["supplier"]["code"] == workplace.code
