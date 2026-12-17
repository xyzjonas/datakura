"""Optional output unit price of a manufacturing order item (receipt valuation, profit)."""

from decimal import Decimal

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.manufacturing_orders import routes as mfg_routes
from apps.warehouse.core.exceptions import WarehouseOrderNotEditableError
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.manufacturing import (
    ManufacturingOrderItem,
    ManufacturingOrderState,
)
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrderItem,
    InboundWarehouseOrderState,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
)
from apps.warehouse.tests.factories.manufacturing import (
    ManufacturingOrderFactory,
    ManufacturingOrderItemFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import (
    InboundWarehouseOrderFactory,
    OutboundWarehouseOrderItemFactory,
    WarehouseItemFactory,
    WarehouseLocationFactory,
    WarehouseOrderOutFactory,
)

S = ManufacturingOrderState


@pytest.fixture
def client() -> TestClient:
    return TestClient(mfg_routes)


def _payload(**extra) -> dict:
    in_p, out_p = StockProductFactory.it(), StockProductFactory.it()
    return {
        "in_product_code": in_p.code,
        "in_product_name": in_p.name,
        "in_amount": 2,
        "out_product_code": out_p.code,
        "out_product_name": out_p.name,
        "out_amount": 4,
        **extra,
    }


def _pick(mfg_item, price: str, amount: int = 1) -> None:
    wo = WarehouseOrderOutFactory.it(
        order=None,
        manufacturing_order=mfg_item.order,
        state=OutboundWarehouseOrderState.COMPLETED,
    )
    OutboundWarehouseOrderItemFactory.it(
        warehouse_order=wo,
        source_order_item=None,
        source_manufacturing_item=mfg_item,
        stock_product=mfg_item.in_product,
        amount=amount,
        warehouse_item=WarehouseItemFactory.it(
            stock_product=mfg_item.in_product, amount=amount
        ),
        price_at_shipment=Decimal(price),
    )


def _arrive(mfg_order, context) -> InboundWarehouseOrderItem:
    location = WarehouseLocationFactory.it(is_putaway=True)
    inbound = InboundWarehouseOrderFactory.it(
        order=None,
        manufacturing_order=mfg_order,
        state=InboundWarehouseOrderState.IN_TRANSIT,
        pickup_location=location,
    )
    warehouse_service.confirm_arrival(inbound.code, location.code, context=context)
    return InboundWarehouseOrderItem.objects.get(warehouse_order=inbound)


class TestApi:
    @pytest.mark.parametrize(
        ("sent", "stored"),
        [(None, None), (0, Decimal("0")), (12.5, Decimal("12.5"))],
    )
    def test_add_and_update_item(self, db, client, sent, stored) -> None:
        order = ManufacturingOrderFactory.it(state=S.DRAFT)

        res = client.post(f"/{order.code}/items", json=_payload(out_unit_price=sent))

        assert res.status_code == 200
        data = res.json()["data"]
        assert data["out_unit_price"] == (None if sent is None else float(sent))
        item = ManufacturingOrderItem.objects.get(pk=data["id"])
        assert item.out_unit_price == stored

        res = client.put(f"/{order.code}/items/{item.pk}", json=_payload())
        assert res.status_code == 200
        assert res.json()["data"]["out_unit_price"] is None
        assert res.json()["data"]["profit"] is None
        item.refresh_from_db()
        assert item.out_unit_price is None

    def test_update_sets_price(self, db, client) -> None:
        item = ManufacturingOrderItemFactory.it(order__state=S.DRAFT)
        payload = _payload(out_unit_price=3)
        payload["in_product_code"] = item.in_product.code

        res = client.put(f"/{item.order.code}/items/{item.pk}", json=payload)

        assert res.status_code == 200
        item.refresh_from_db()
        assert item.out_unit_price == Decimal("3")

    @pytest.mark.parametrize("price", [-1, -0.01])
    def test_negative_price_rejected(self, db, client, price) -> None:
        order = ManufacturingOrderFactory.it(state=S.DRAFT)

        res = client.post(f"/{order.code}/items", json=_payload(out_unit_price=price))

        assert res.status_code == 422
        assert not order.items.exists()

    @pytest.mark.parametrize("state", [S.COMPLETED, S.CANCELLED])
    def test_not_editable_order_rejects_price(self, db, client, state) -> None:
        item = ManufacturingOrderItemFactory.it(order__state=state)

        with pytest.raises(WarehouseOrderNotEditableError):
            client.put(
                f"/{item.order.code}/items/{item.pk}", json=_payload(out_unit_price=5)
            )

        item.refresh_from_db()
        assert item.out_unit_price is None


class TestProfit:
    @pytest.mark.parametrize(
        ("out_price", "purchase", "picked", "expected"),
        [
            pytest.param(None, "10", None, None, id="no-override"),
            pytest.param("20", "10", None, 20 * 4 - 2 * 10, id="estimated-profit"),
            pytest.param("1", "10", None, 1 * 4 - 2 * 10, id="estimated-loss"),
            pytest.param("5", "10", "50", 5 * 4 - 50, id="picked-cost-wins"),
            pytest.param("0", "10", "30", -30, id="zero-override-is-loss"),
            pytest.param("10", "0", None, 40, id="no-purchase-price"),
        ],
    )
    def test_profit_in_order_detail(
        self, db, client, out_price, purchase, picked, expected
    ) -> None:
        in_p = StockProductFactory.it(purchase_price=Decimal(purchase))
        item = ManufacturingOrderItemFactory.it(
            in_product=in_p,
            in_amount=Decimal("2"),
            out_amount=Decimal("4"),
            out_unit_price=Decimal(out_price) if out_price is not None else None,
        )
        if picked:
            _pick(item, picked)

        res = client.get(f"/{item.order.code}")

        assert res.status_code == 200
        (row,) = res.json()["data"]["items"]
        assert row["profit"] == expected

    def test_picked_cost_is_per_item(self, db, client) -> None:
        order = ManufacturingOrderFactory.it()
        a = ManufacturingOrderItemFactory.it(
            order=order, index=0, out_unit_price=Decimal("10"), out_amount=Decimal("1")
        )
        b = ManufacturingOrderItemFactory.it(
            order=order, index=1, out_unit_price=Decimal("10"), out_amount=Decimal("1")
        )
        _pick(a, "3")
        _pick(b, "8")

        rows = client.get(f"/{order.code}").json()["data"]["items"]

        assert [r["profit"] for r in rows] == [7, 2]


class TestReceiptValuation:
    @pytest.mark.parametrize(
        ("override", "expected"),
        [
            pytest.param(None, Decimal("5"), id="derived-from-cost"),
            pytest.param(Decimal("0"), Decimal("0"), id="zero-override"),
            pytest.param(Decimal("9.5"), Decimal("9.5"), id="override"),
        ],
    )
    def test_receipt_unit_price(self, db, context, override, expected) -> None:
        item = ManufacturingOrderItemFactory.it(
            out_amount=Decimal("2"), out_unit_price=override
        )
        _pick(item, "10")  # frozen cost 10 / out_amount 2 = 5

        row = _arrive(item.order, context)

        assert row.unit_price_at_receipt == expected
        assert OutboundWarehouseOrderItem.objects.filter(
            source_manufacturing_item=item
        ).exists()
