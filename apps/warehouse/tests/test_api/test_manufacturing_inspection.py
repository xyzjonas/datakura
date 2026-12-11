"""Manufacturing order item quality inspection table + extra item text fields."""

from decimal import Decimal
from typing import Any

import pytest
from ninja.testing import TestClient

from apps.warehouse.api.routes.manufacturing_orders import routes as mfg_routes
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.manufacturing import (
    ManufacturingOrderItem,
    ManufacturingOrderItemInspection,
    ManufacturingOrderState,
)
from apps.warehouse.tests.factories.manufacturing import (
    ManufacturingOrderFactory,
    ManufacturingOrderItemFactory,
    ManufacturingOrderItemInspectionFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory


@pytest.fixture
def client() -> TestClient:
    return TestClient(mfg_routes)


def _url(item: ManufacturingOrderItem) -> str:
    return f"/{item.order.code}/items/{item.pk}/inspection"


# ------------------------------------------------------------ item text fields


def _item_payload(**extra: Any) -> dict[str, Any]:
    in_product, out_product = StockProductFactory.it(), StockProductFactory.it()
    return {
        "in_product_code": in_product.code,
        "in_product_name": in_product.name,
        "in_amount": 1,
        "out_product_code": out_product.code,
        "out_product_name": out_product.name,
        "out_amount": 1,
        **extra,
    }


TEXT_FIELDS = [
    "part_number",
    "material",
    "surface",
    "tested_amount",
    "series_amount",
    "order_number",
]


def test_item_text_fields_roundtrip(client):
    order = ManufacturingOrderFactory.it(state=ManufacturingOrderState.DRAFT)
    values = {f: f"{f}-value" for f in TEXT_FIELDS}

    res = client.post(f"/{order.code}/items", json=_item_payload(**values))

    assert res.status_code == 200
    data = res.json()["data"]
    assert all(data[f] == values[f] for f in TEXT_FIELDS)
    assert data["inspection_status"] is None

    new_values = {f: None for f in TEXT_FIELDS}
    new_values["material"] = "steel"
    res = client.put(
        f"/{order.code}/items/{data['id']}", json=_item_payload(**new_values)
    )
    assert res.status_code == 200
    updated = res.json()["data"]
    assert updated["material"] == "steel"
    assert updated["part_number"] is None


def test_item_text_fields_default_to_none(client):
    order = ManufacturingOrderFactory.it(state=ManufacturingOrderState.DRAFT)

    data = client.post(f"/{order.code}/items", json=_item_payload()).json()["data"]

    assert all(data[f] is None for f in TEXT_FIELDS)


@pytest.mark.parametrize(
    ("value", "status"),
    [("x" * 255, 200), ("x" * 256, 422), ("", 200), (None, 200)],
)
def test_item_order_number_length(client, value, status):
    order = ManufacturingOrderFactory.it(state=ManufacturingOrderState.DRAFT)

    res = client.post(f"/{order.code}/items", json=_item_payload(order_number=value))

    assert res.status_code == status


# ------------------------------------------------------------------ get / put


def test_get_inspection_none_when_missing(client):
    item = ManufacturingOrderItemFactory.it()

    res = client.get(_url(item))

    assert res.status_code == 200
    assert res.json()["data"] is None


def test_put_creates_then_replaces_table(client):
    item = ManufacturingOrderItemFactory.it()

    res = client.put(
        _url(item), json={"columns": ["Ø", "len"], "rows": [[1, 2], [3, None]]}
    )
    assert res.status_code == 200
    assert res.json()["data"] == {
        "columns": ["Ø", "len"],
        "rows": [[1.0, 2.0], [3.0, None]],
        "status": "in_progress",
    }

    # grow
    client.put(_url(item), json={"columns": ["a"], "rows": [[1], [2], [3]]})
    # shrink
    res = client.put(_url(item), json={"columns": ["x", "y", "z"], "rows": []})
    assert res.json()["data"]["columns"] == ["x", "y", "z"]
    assert ManufacturingOrderItemInspection.objects.filter(item=item).count() == 1
    assert client.get(_url(item)).json()["data"]["rows"] == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.005", "1.01"),  # half-up
        ("1.004", "1.00"),
        ("-0.005", "-0.01"),  # half-up = away from zero
        ("2.675", "2.68"),
        (1.5, "1.50"),
        ("999999999999.994", "999999999999.99"),
    ],
)
def test_cells_rounded_half_up_to_two_places(client, raw, expected):
    item = ManufacturingOrderItemFactory.it()

    res = client.put(_url(item), json={"columns": ["a"], "rows": [[raw]]})

    assert res.status_code == 200
    stored = ManufacturingOrderItemInspection.objects.get(item=item).rows
    assert stored == [[expected]]
    assert Decimal(stored[0][0]) == Decimal(expected)


@pytest.mark.parametrize(
    "payload",
    [
        {"columns": ["a", "b"], "rows": [[1]]},  # ragged (short)
        {"columns": ["a"], "rows": [[1, 2]]},  # ragged (long)
        {"columns": ["a"], "rows": [[1], []]},
        {"columns": [""], "rows": []},  # blank column
        {"columns": ["  "], "rows": []},
        {"columns": ["a"], "rows": [["abc"]]},  # not a number
        {"columns": ["a"], "rows": [["1e999"]]},  # out of range
        {"columns": ["a"], "rows": [[1_000_000_000_000]]},  # out of range
        {"columns": ["a"], "rows": [["NaN"]]},
        {"columns": [f"c{i}" for i in range(51)], "rows": []},  # too many columns
        {"columns": ["a"], "rows": [[1]] * 501},  # too many rows
        {"rows": [[1]]},  # missing columns
    ],
)
def test_invalid_table_rejected_and_not_stored(client, payload):
    item = ManufacturingOrderItemFactory.it()

    res = client.put(_url(item), json=payload)

    assert res.status_code == 422
    assert not ManufacturingOrderItemInspection.objects.exists()


def test_columns_stored_verbatim(client):
    item = ManufacturingOrderItemFactory.it()
    name = "  Průměr [mm] "

    client.put(_url(item), json={"columns": [name], "rows": []})

    assert ManufacturingOrderItemInspection.objects.get(item=item).columns == [name]


def test_empty_table_is_allowed(client):
    item = ManufacturingOrderItemFactory.it()

    res = client.put(_url(item), json={"columns": [], "rows": []})

    assert res.status_code == 200
    assert res.json()["data"]["status"] == "pending"


# --------------------------------------------------------------------- status


@pytest.mark.parametrize(
    ("columns", "rows", "status"),
    [
        (["a"], [], "pending"),  # 0 cells
        ([], [], "pending"),
        (["a", "b"], [[None, None]], "pending"),
        (["a", "b"], [["1", None]], "in_progress"),
        (["a", "b"], [["1", "2"], [None, None]], "in_progress"),
        (["a", "b"], [["0", "0.00"]], "completed"),  # zero counts as filled
        (["a"], [["1"], ["2"]], "completed"),
    ],
)
def test_status_derived_on_inspection_and_item(client, columns, rows, status):
    item = ManufacturingOrderItemFactory.it(
        order=ManufacturingOrderFactory.it(state=ManufacturingOrderState.DRAFT)
    )
    ManufacturingOrderItemInspectionFactory.it(item=item, columns=columns, rows=rows)

    assert client.get(_url(item)).json()["data"]["status"] == status
    order = client.get(f"/{item.order.code}").json()
    # order detail embeds items with their derived status
    assert order["data"]["items"][0]["inspection_status"] == status


def test_item_without_inspection_has_no_status(client):
    item = ManufacturingOrderItemFactory.it()

    order = client.get(f"/{item.order.code}").json()

    assert order["data"]["items"][0]["inspection_status"] is None


# ------------------------------------------------------- any state / delete


@pytest.mark.parametrize("state", list(ManufacturingOrderState))
def test_inspection_editable_in_every_order_state(client, state):
    item = ManufacturingOrderItemFactory.it(
        order=ManufacturingOrderFactory.it(state=state)
    )

    assert (
        client.put(_url(item), json={"columns": ["a"], "rows": [[1]]}).status_code
        == 200
    )
    assert client.delete(_url(item)).status_code == 200
    assert not ManufacturingOrderItemInspection.objects.exists()


def test_delete_without_table_is_noop_and_not_audited(client):
    item = ManufacturingOrderItemFactory.it()

    res = client.delete(_url(item))

    assert res.status_code == 200
    assert not AuditLog.objects.exists()


def test_inspection_removed_with_item():
    inspection = ManufacturingOrderItemInspectionFactory.it()

    inspection.item.delete()

    assert not ManufacturingOrderItemInspection.objects.exists()


# ----------------------------------------------------------------- not found


def test_unknown_order_or_item(client):
    item = ManufacturingOrderItemFactory.it()
    other_order = ManufacturingOrderFactory.it()

    for method in (client.get, client.delete):
        with pytest.raises(ManufacturingOrderItem.DoesNotExist):
            method(f"/NOPE/items/{item.pk}/inspection")
        with pytest.raises(ManufacturingOrderItem.DoesNotExist):
            method(f"/{item.order.code}/items/999999/inspection")
        # item of another order
        with pytest.raises(ManufacturingOrderItem.DoesNotExist):
            method(f"/{other_order.code}/items/{item.pk}/inspection")
    with pytest.raises(ManufacturingOrderItem.DoesNotExist):
        client.put(
            f"/{other_order.code}/items/{item.pk}/inspection",
            json={"columns": [], "rows": []},
        )
    assert not ManufacturingOrderItemInspection.objects.exists()


# --------------------------------------------------------------------- audit


def test_create_update_delete_are_audited_on_the_order(client):
    item = ManufacturingOrderItemFactory.it()
    body = {"columns": ["a", "b"], "rows": [[1, 2], [3, 4], [5, 6]]}

    client.put(_url(item), json=body)
    client.put(_url(item), json=body)
    client.delete(_url(item))

    actions = list(
        AuditLog.objects.for_object(item.order)
        .order_by("pk")
        .values_list("action", flat=True)
    )
    assert actions == ["create", "update", "delete"]
    first = AuditLog.objects.for_object(item.order).order_by("pk").first()
    assert first is not None
    assert "2" in first.reason and "3" in first.reason  # column / row counts


@pytest.mark.parametrize(
    "rows, filled, total",
    [
        ([], 0, 0),
        ([[None, None]], 0, 2),
        ([[1, None], [None, 4]], 2, 4),
        ([[1, 2], [3, 4], [5, 6]], 6, 6),
    ],
)
def test_audit_message_contains_filled_and_total_cells(client, rows, filled, total):
    item = ManufacturingOrderItemFactory.it()

    client.put(_url(item), json={"columns": ["a", "b"], "rows": rows})

    entry = AuditLog.objects.for_object(item.order).order_by("pk").first()
    assert entry is not None
    assert f"{filled}/{total}" in entry.reason
