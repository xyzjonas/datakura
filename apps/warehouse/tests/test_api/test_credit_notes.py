from datetime import date, timedelta
from typing import Any
from decimal import Decimal

import pytest
from django.utils import timezone
from ninja.testing import TestClient

from apps.warehouse.api.app import api
from apps.warehouse.models.audit import AuditLog
from apps.warehouse.models.orders import (
    CreditNoteState,
    CreditNoteToCustomer,
    CreditNoteToSupplier,
)
from apps.warehouse.models.warehouse import InboundWarehouseOrderItem
from apps.warehouse.tests.factories.customer import CustomerFactory
from apps.warehouse.tests.factories.order import (
    CreditNoteCustomerFactory,
    CreditNoteCustomerItemFactory,
    CreditNoteSupplierFactory,
    CreditNoteSupplierItemFactory,
    InboundOrderFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.warehouse import InboundWarehouseOrderFactory

DIRECTIONS = ["issued", "received"]
FACTORIES: dict[str, tuple[Any, Any]] = {
    "issued": (CreditNoteCustomerFactory, CreditNoteCustomerItemFactory),
    "received": (CreditNoteSupplierFactory, CreditNoteSupplierItemFactory),
}
MODELS: dict[str, Any] = {
    "issued": CreditNoteToCustomer,
    "received": CreditNoteToSupplier,
}
PREFIXES = {"issued": "DV", "received": "DP"}


@pytest.fixture
def client() -> TestClient:
    return TestClient(api)


def make_note(direction: str, *, items: int = 1, **kwargs: Any):
    note_factory, item_factory = FACTORIES[direction]
    note = note_factory.it(**kwargs)
    for _ in range(items):
        item_factory.it(credit_note=note)
    return note


def counterparty_kwargs(direction: str, customer) -> dict:
    """Order of the note, with `customer` as the party of the note's direction"""
    if direction == "issued":
        return {"order": OutboundOrderFactory.it(customer=customer)}
    return {"order": InboundOrderFactory.it(supplier=customer)}


def codes(response) -> list[str]:
    assert response.status_code == 200, response.content
    return [n["code"] for n in response.json()["data"]]


# --- list ----------------------------------------------------------------------------


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_returns_only_notes_of_the_direction(db, client, direction) -> None:
    mine = make_note(direction)
    make_note("received" if direction == "issued" else "issued")

    response = client.get(f"/credit-notes/{direction}")

    assert codes(response) == [mine.code]
    data = response.json()["data"][0]
    assert data["direction"] == direction
    assert data["state"] == "waiting_for_confirmation"
    assert data["confirmed_date"] is None


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_is_empty_without_notes(db, client, direction) -> None:
    response = client.get(f"/credit-notes/{direction}")

    assert response.status_code == 200
    assert response.json()["data"] == []
    assert response.json()["count"] == 0


def test_unknown_direction_is_422(db, client) -> None:
    assert client.get("/credit-notes/sideways").status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_paginates(db, client, direction) -> None:
    for _ in range(3):
        make_note(direction)

    response = client.get(f"/credit-notes/{direction}?page=2&page_size=2")

    body = response.json()
    assert len(body["data"]) == 1
    assert body["count"] == 3
    assert body["previous"] == 1 and body["next"] is None


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("NEEDLE-REASON", ["by_reason"]),
        ("needle-reason", ["by_reason"]),  # case-insensitive
        ("NEEDLE-CODE", ["by_code"]),
        ("Needle Co", ["by_party"]),
        ("NEEDLE-ORDER", ["by_order"]),
        ("no-such-thing", []),
    ],
)
def test_list_search(db, client, direction, term, expected) -> None:
    prefix = PREFIXES[direction]
    notes = {
        "by_reason": make_note(direction, reason="NEEDLE-REASON here"),
        "by_code": make_note(direction, code=f"{prefix}-NEEDLE-CODE"),
        "by_party": make_note(
            direction,
            **counterparty_kwargs(direction, CustomerFactory(name="Needle Company")),
        ),
        "by_order": make_note(direction),
        "other": make_note(direction),
    }
    type(notes["by_order"].order).objects.filter(pk=notes["by_order"].order.pk).update(
        code="NEEDLE-ORDER-1"
    )

    result = codes(client.get(f"/credit-notes/{direction}?search_term={term}"))

    assert sorted(result) == sorted(notes[key].code for key in expected)


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_filters_by_counterparty(db, client, direction) -> None:
    wanted_party = CustomerFactory()
    wanted = make_note(direction, **counterparty_kwargs(direction, wanted_party))
    make_note(direction)

    response = client.get(
        f"/credit-notes/{direction}?counterparty_code={wanted_party.code}"
    )

    assert codes(response) == [wanted.code]
    assert codes(client.get(f"/credit-notes/{direction}?counterparty_code=nope")) == []


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("waiting_for_confirmation", ["waiting"]),
        ("confirmed", ["confirmed"]),
        ("rejected", ["rejected"]),
    ],
)
def test_list_filters_by_state(db, client, direction, state, expected) -> None:
    notes = {
        "waiting": make_note(direction),
        "confirmed": make_note(
            direction,
            state=CreditNoteState.CONFIRMED,
            confirmed_date=date(2026, 1, 1),
        ),
        "rejected": make_note(direction, state=CreditNoteState.REJECTED),
    }

    result = codes(client.get(f"/credit-notes/{direction}?state={state}"))

    assert result == [notes[key].code for key in expected]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_invalid_state_is_422(db, client, direction) -> None:
    assert client.get(f"/credit-notes/{direction}?state=draft").status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    ("date_from", "date_to", "expected"),
    [
        (None, None, ["jan", "feb", "mar"]),
        ("2026-02-01", None, ["feb", "mar"]),
        (None, "2026-02-28", ["jan", "feb"]),
        ("2026-02-01", "2026-02-28", ["feb"]),
        ("2026-02-28", "2026-02-28", ["feb"]),  # both bounds are inclusive
        ("2026-02-15", "2026-02-15", []),
        ("2027-01-01", "2027-12-31", []),
    ],
)
def test_list_filters_by_confirmed_date_range(
    db, client, direction, date_from, date_to, expected
) -> None:
    notes = {
        key: make_note(direction, state=CreditNoteState.CONFIRMED, confirmed_date=day)
        for key, day in {
            "jan": date(2026, 1, 31),
            "feb": date(2026, 2, 28),
            "mar": date(2026, 3, 1),
        }.items()
    }
    waiting = make_note(direction)  # no confirmed date: only an open range lists it
    query = "&".join(
        f"{name}={value}"
        for name, value in (("confirmed_from", date_from), ("confirmed_to", date_to))
        if value
    )

    result = codes(client.get(f"/credit-notes/{direction}?{query}"))

    expected_codes = [notes[key].code for key in expected]
    if not query:
        expected_codes.append(waiting.code)
    assert sorted(result) == sorted(expected_codes)


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_confirmed_range_reversed_is_422(db, client, direction) -> None:
    response = client.get(
        f"/credit-notes/{direction}?confirmed_from=2026-03-01&confirmed_to=2026-02-01"
    )

    assert response.status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_confirmed_date_filter_with_invalid_date_is_422(
    db, client, direction
) -> None:
    response = client.get(f"/credit-notes/{direction}?confirmed_from=not-a-date")

    assert response.status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("year=2025", ["confirmed_2025"]),  # confirmed year is the default
        ("year=2025&year_of=confirmed", ["confirmed_2025"]),
        ("year=2026&year_of=confirmed", ["confirmed_2026"]),
        ("year=2020&year_of=created", ["created_2020"]),
        ("year=2030", []),
        ("year=2025&year_of=created", []),
    ],
)
def test_list_filters_by_year(db, client, direction, query, expected) -> None:
    notes = {
        "confirmed_2025": make_note(
            direction, state=CreditNoteState.CONFIRMED, confirmed_date=date(2025, 6, 1)
        ),
        "confirmed_2026": make_note(
            direction, state=CreditNoteState.CONFIRMED, confirmed_date=date(2026, 6, 1)
        ),
        "created_2020": make_note(direction),
    }
    old = timezone.now().replace(year=2020)
    type(notes["created_2020"]).objects.filter(pk=notes["created_2020"].pk).update(
        created=old
    )

    result = codes(client.get(f"/credit-notes/{direction}?{query}"))

    assert result == [notes[key].code for key in expected]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_invalid_year_of_is_422(db, client, direction) -> None:
    assert (
        client.get(f"/credit-notes/{direction}?year=2026&year_of=paid").status_code
        == 422
    )


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    ("ordering", "expected"),
    [
        ("code", ["1", "2", "3"]),
        ("-code", ["3", "2", "1"]),
        ("created", ["1", "3", "2"]),  # oldest first
        ("-created", ["2", "3", "1"]),
        ("", ["2", "3", "1"]),  # default: newest first
    ],
)
def test_list_sorts_server_side(db, client, direction, ordering, expected) -> None:
    prefix = PREFIXES[direction]
    now = timezone.now()
    for suffix, age in (("2", 0), ("3", 1), ("1", 2)):
        note = make_note(direction, code=f"{prefix}-{suffix}")
        type(note).objects.filter(pk=note.pk).update(created=now - timedelta(days=age))

    result = codes(client.get(f"/credit-notes/{direction}?ordering={ordering}"))

    assert result == [f"{prefix}-{suffix}" for suffix in expected]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_sorts_by_state(db, client, direction) -> None:
    rejected = make_note(direction, state=CreditNoteState.REJECTED)
    waiting = make_note(direction)

    assert codes(client.get(f"/credit-notes/{direction}?ordering=state")) == [
        waiting.code,
        rejected.code,
    ]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_sorts_by_confirmed_date_and_party(db, client, direction) -> None:
    late = make_note(
        direction,
        state=CreditNoteState.CONFIRMED,
        confirmed_date=date(2026, 5, 1),
        **counterparty_kwargs(direction, CustomerFactory(name="aaa")),
    )
    early = make_note(
        direction,
        state=CreditNoteState.CONFIRMED,
        confirmed_date=date(2026, 1, 1),
        **counterparty_kwargs(direction, CustomerFactory(name="Zzz")),
    )
    party = "customer" if direction == "issued" else "supplier"

    assert codes(client.get(f"/credit-notes/{direction}?ordering=confirmed_date")) == [
        early.code,
        late.code,
    ]
    assert codes(client.get(f"/credit-notes/{direction}?ordering=-confirmed_date")) == [
        late.code,
        early.code,
    ]
    assert codes(client.get(f"/credit-notes/{direction}?ordering={party}")) == [
        late.code,
        early.code,
    ]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_list_unknown_ordering_is_422(db, client, direction) -> None:
    assert client.get(f"/credit-notes/{direction}?ordering=bogus").status_code == 422


# --- detail --------------------------------------------------------------------------


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_detail_has_everything_to_print(db, client, direction) -> None:
    note = make_note(direction, items=0)
    product = StockProductFactory()
    item_factory = FACTORIES[direction][1]
    item_factory.it(
        credit_note=note,
        stock_product=product,
        amount=Decimal("3"),
        unit_price=Decimal("10.50"),
        tax_rate=Decimal("12"),
    )
    item_factory.it(
        credit_note=note,
        stock_product=StockProductFactory(),
        amount=Decimal("1"),
        unit_price=Decimal("100"),
        tax_rate=Decimal("21"),
    )

    response = client.get(f"/credit-notes/{direction}/{note.code}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["code"] == note.code
    assert data["order"]["code"] == note.order.code
    assert data["order"]["currency"] == note.order.currency
    first, second = data["items"]
    assert first["product"]["code"] == product.code
    assert (first["amount"], first["unit_price"], first["tax_rate"]) == (3, 10.5, 12)
    assert first["total_price"] == 31.5
    assert second["total_price"] == 100
    assert data["total_price"] == 131.5
    # net sums per rate (31.50 @ 12 % + 100 @ 21 %), taxed on their own
    assert data["total_price_with_tax"] == pytest.approx(35.28 + 121)


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_detail_of_a_note_linked_to_a_receipt(db, client, direction) -> None:
    receipt = InboundWarehouseOrderFactory.it(order=InboundOrderFactory.it())
    note = make_note(direction, warehouse_order=receipt)

    data = client.get(f"/credit-notes/{direction}/{note.code}").json()["data"]

    assert data["warehouse_order_code"] == receipt.code


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_detail_of_a_note_linked_to_the_order_only(db, client, direction) -> None:
    note = make_note(direction)

    data = client.get(f"/credit-notes/{direction}/{note.code}").json()["data"]

    assert data["warehouse_order_code"] is None


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_detail_unknown_code_is_404(db, client, direction) -> None:
    assert client.get(f"/credit-notes/{direction}/NOPE").status_code == 404


def test_detail_does_not_cross_directions(db, client) -> None:
    note = make_note("issued")

    assert client.get(f"/credit-notes/received/{note.code}").status_code == 404


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_several_notes_for_one_order(db, client, direction) -> None:
    first = make_note(direction)
    second = make_note(direction, order=first.order)

    result = codes(client.get(f"/credit-notes/{direction}"))

    assert sorted(result) == sorted([first.code, second.code])
    assert MODELS[direction].objects.filter(order=first.order).count() == 2


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_audits(db, client, direction) -> None:
    note = make_note(direction)
    client.put(
        f"/credit-notes/{direction}/{note.code}", json={"reason": "new", "note": None}
    )

    response = client.get(f"/credit-notes/{direction}/{note.code}/audits")

    assert response.status_code == 200
    assert any("upraven" in (e["reason"] or "") for e in response.json()["data"])


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_audits_unknown_code_is_404(db, client, direction) -> None:
    assert client.get(f"/credit-notes/{direction}/NOPE/audits").status_code == 404


# --- header edit ---------------------------------------------------------------------


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("state", [CreditNoteState.WAITING, CreditNoteState.REJECTED])
def test_update_header_while_not_confirmed(db, client, direction, state) -> None:
    note = make_note(direction, state=state)

    response = client.put(
        f"/credit-notes/{direction}/{note.code}",
        json={"reason": "Broken", "note": "Fragile"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["reason"], data["note"]) == ("Broken", "Fragile")
    note.refresh_from_db()
    assert (note.reason, note.note, note.state) == ("Broken", "Fragile", state)
    log = AuditLog.objects.filter(object_id=note.pk).latest("pk")
    assert set(log.changes) == {"reason", "note"}


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_header_without_changes_writes_no_audit(db, client, direction) -> None:
    note = make_note(direction, reason="r", note="n")

    response = client.put(
        f"/credit-notes/{direction}/{note.code}", json={"reason": "r", "note": "n"}
    )

    assert response.status_code == 200
    assert not AuditLog.objects.filter(object_id=note.pk).exists()


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_confirmed_date_of_confirmed_note(db, client, direction) -> None:
    note = make_note(
        direction, state=CreditNoteState.CONFIRMED, confirmed_date=date(2026, 1, 1)
    )

    response = client.put(
        f"/credit-notes/{direction}/{note.code}",
        json={"reason": note.reason, "note": note.note, "confirmed_date": "2026-02-02"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["confirmed_date"] == "2026-02-02"


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_confirmed_note_needs_a_confirmed_date(db, client, direction) -> None:
    note = make_note(
        direction, state=CreditNoteState.CONFIRMED, confirmed_date=date(2026, 1, 1)
    )

    response = client.put(
        f"/credit-notes/{direction}/{note.code}", json={"reason": "x"}
    )

    assert response.status_code == 422
    note.refresh_from_db()
    assert note.confirmed_date == date(2026, 1, 1)


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("state", [CreditNoteState.WAITING, CreditNoteState.REJECTED])
def test_not_confirmed_note_rejects_a_confirmed_date(
    db, client, direction, state
) -> None:
    note = make_note(direction, state=state)

    response = client.put(
        f"/credit-notes/{direction}/{note.code}",
        json={"reason": "x", "confirmed_date": "2026-02-02"},
    )

    assert response.status_code == 422
    note.refresh_from_db()
    assert note.confirmed_date is None


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_header_unknown_code_is_404(db, client, direction) -> None:
    response = client.put(f"/credit-notes/{direction}/NOPE", json={"reason": "x"})

    assert response.status_code == 404


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_header_invalid_date_is_422(db, client, direction) -> None:
    note = make_note(direction)

    response = client.put(
        f"/credit-notes/{direction}/{note.code}",
        json={"confirmed_date": "yesterday"},
    )

    assert response.status_code == 422


# --- items edit ----------------------------------------------------------------------


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    "state",
    [CreditNoteState.WAITING, CreditNoteState.CONFIRMED, CreditNoteState.REJECTED],
)
def test_update_items_in_every_state(db, client, direction, state) -> None:
    note = make_note(
        direction,
        state=state,
        confirmed_date=date(2026, 1, 1) if state == CreditNoteState.CONFIRMED else None,
    )
    item = note.items.get()

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={
            "items": [
                {"id": item.pk, "amount": 5, "unit_price": 19.999, "tax_rate": 15}
            ]
        },
    )

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["state"] == CreditNoteState.get_label(state)
    row = data["items"][0]
    # the unit price is exact to the cent, the row total is rounded
    assert (row["amount"], row["unit_price"], row["tax_rate"]) == (5, 20, 15)
    assert row["total_price"] == 100
    assert data["total_price"] == 100
    assert data["total_price_with_tax"] == 115
    item.refresh_from_db()
    assert item.amount == Decimal("5") and item.tax_rate == Decimal("15")
    log = AuditLog.objects.filter(object_id=note.pk).latest("pk")
    assert any(key.startswith("item ") for key in log.changes)


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_items_unchanged_writes_no_audit(db, client, direction) -> None:
    note = make_note(direction)
    item = note.items.get()

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={
            "items": [
                {
                    "id": item.pk,
                    "amount": float(item.amount),
                    "unit_price": float(item.unit_price),
                    "tax_rate": float(item.tax_rate),
                }
            ]
        },
    )

    assert response.status_code == 200
    assert not AuditLog.objects.filter(object_id=note.pk).exists()


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    "row",
    [
        {"amount": 0, "unit_price": 1, "tax_rate": 21},
        {"amount": -1, "unit_price": 1, "tax_rate": 21},
        {"amount": 1, "unit_price": -0.01, "tax_rate": 21},
        {"amount": 1, "unit_price": 1, "tax_rate": -1},
        {"amount": 1, "unit_price": 1, "tax_rate": 100.01},
        {"amount": 1, "unit_price": 1},
        {"amount": 1_000_000, "unit_price": 1, "tax_rate": 21},
        {"amount": 1, "unit_price": 1_000_000, "tax_rate": 21},
        {"amount": "many", "unit_price": 1, "tax_rate": 21},
    ],
)
def test_update_items_validation(db, client, direction, row) -> None:
    note = make_note(direction)
    item = note.items.get()

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={"items": [{"id": item.pk, **row}]},
    )

    assert response.status_code == 422
    item.refresh_from_db()
    assert item.amount == Decimal("2")


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("tax_rate, expected", [(0, 100), (100, 200), (10.5, 110.5)])
def test_update_items_tax_rate_bounds_are_allowed(
    db, client, direction, tax_rate, expected
) -> None:
    note = make_note(direction)
    item = note.items.get()

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={
            "items": [
                {"id": item.pk, "amount": 1, "unit_price": 100, "tax_rate": tax_rate}
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["data"]["total_price_with_tax"] == expected


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_items_empty_list_is_422(db, client, direction) -> None:
    note = make_note(direction)

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items", json={"items": []}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_items_of_another_note_is_422(db, client, direction) -> None:
    note = make_note(direction)
    foreign_item = make_note(direction).items.get()

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={
            "items": [
                {"id": foreign_item.pk, "amount": 9, "unit_price": 1, "tax_rate": 21}
            ]
        },
    )

    assert response.status_code == 422
    foreign_item.refresh_from_db()
    assert foreign_item.amount == Decimal("2")


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_items_duplicate_row_is_422(db, client, direction) -> None:
    note = make_note(direction)
    item = note.items.get()
    row = {"id": item.pk, "amount": 3, "unit_price": 1, "tax_rate": 21}

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items", json={"items": [row, row]}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_update_items_unknown_code_is_404(db, client, direction) -> None:
    response = client.put(
        f"/credit-notes/{direction}/NOPE/items",
        json={"items": [{"id": 1, "amount": 1, "unit_price": 1, "tax_rate": 21}]},
    )

    assert response.status_code == 404


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_editing_above_the_delivered_amount_is_allowed(db, client, direction) -> None:
    """Accounting only: the credit note does not look at the stock"""
    note = make_note(direction)
    item = note.items.get()

    response = client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={
            "items": [
                {"id": item.pk, "amount": 999_999, "unit_price": 1, "tax_rate": 21}
            ]
        },
    )

    assert response.status_code == 200


# --- transitions ---------------------------------------------------------------------


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_confirm_defaults_the_date_to_today(db, client, direction) -> None:
    note = make_note(direction)

    response = client.post(
        f"/credit-notes/{direction}/{note.code}/transition",
        json={"state": "confirmed"},
    )

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["state"] == "confirmed"
    assert data["confirmed_date"] == timezone.localdate().isoformat()
    log = AuditLog.objects.filter(object_id=note.pk).latest("pk")
    assert log.changes["state"] == {
        "old": CreditNoteState.WAITING,
        "new": CreditNoteState.CONFIRMED,
    }


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_confirm_with_a_given_date(db, client, direction) -> None:
    note = make_note(direction)

    response = client.post(
        f"/credit-notes/{direction}/{note.code}/transition",
        json={"state": "confirmed", "confirmed_date": "2025-12-31"},
    )

    assert response.json()["data"]["confirmed_date"] == "2025-12-31"


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_reject_keeps_the_date_empty(db, client, direction) -> None:
    note = make_note(direction)

    response = client.post(
        f"/credit-notes/{direction}/{note.code}/transition",
        json={"state": "rejected"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["state"], data["confirmed_date"]) == ("rejected", None)


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_reject_with_a_date_is_422(db, client, direction) -> None:
    note = make_note(direction)

    response = client.post(
        f"/credit-notes/{direction}/{note.code}/transition",
        json={"state": "rejected", "confirmed_date": "2026-01-01"},
    )

    assert response.status_code == 422
    note.refresh_from_db()
    assert note.state == CreditNoteState.WAITING


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize(
    ("start", "target"),
    [
        (CreditNoteState.CONFIRMED, "confirmed"),  # confirm twice
        (CreditNoteState.CONFIRMED, "rejected"),  # reject after confirm
        (CreditNoteState.REJECTED, "confirmed"),
        (CreditNoteState.REJECTED, "rejected"),
    ],
)
def test_invalid_transitions_are_422(db, client, direction, start, target) -> None:
    note = make_note(
        direction,
        state=start,
        confirmed_date=date(2026, 1, 1) if start == CreditNoteState.CONFIRMED else None,
    )

    response = client.post(
        f"/credit-notes/{direction}/{note.code}/transition", json={"state": target}
    )

    assert response.status_code == 422
    note.refresh_from_db()
    assert note.state == start


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("target", ["waiting_for_confirmation", "draft", "", None])
def test_transition_to_unknown_state_is_422(db, client, direction, target) -> None:
    note = make_note(direction)

    response = client.post(
        f"/credit-notes/{direction}/{note.code}/transition", json={"state": target}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_transition_unknown_code_is_404(db, client, direction) -> None:
    response = client.post(
        f"/credit-notes/{direction}/NOPE/transition", json={"state": "confirmed"}
    )

    assert response.status_code == 404


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_transition_and_edits_never_touch_the_warehouse(db, client, direction) -> None:
    receipt = InboundWarehouseOrderFactory.create_complete(amount=10, unit_price=5)
    order = receipt.order
    note_kwargs: dict[str, Any] = {"order": order, "warehouse_order": receipt}
    if direction == "issued":
        note_kwargs = {"order": OutboundOrderFactory.it(), "warehouse_order": receipt}
    note = make_note(direction, **note_kwargs)
    item = note.items.get()

    def snapshot():
        return (
            receipt.state,
            [
                (i.pk, i.amount)
                for i in InboundWarehouseOrderItem.objects.filter(
                    warehouse_order=receipt
                ).order_by("pk")
            ],
            type(order).objects.values_list("state", flat=True).get(pk=order.pk),
        )

    receipt.refresh_from_db()
    before = snapshot()

    client.put(
        f"/credit-notes/{direction}/{note.code}/items",
        json={"items": [{"id": item.pk, "amount": 99, "unit_price": 1, "tax_rate": 5}]},
    )
    client.post(
        f"/credit-notes/{direction}/{note.code}/transition",
        json={"state": "confirmed"},
    )

    receipt.refresh_from_db()
    assert snapshot() == before


# --- documents -----------------------------------------------------------------------


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_html(db, client, direction) -> None:
    note = make_note(direction, reason="Broken <goods>")

    response = client.get(f"/credit-notes/{direction}/{note.code}/html")

    assert response.status_code == 200
    html = response.content.decode()
    assert note.code in html
    assert "Dobropis" in html or "dobropis" in html
    assert "Broken <goods>" not in html  # escaped


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_html_unknown_code_is_404(db, client, direction) -> None:
    assert client.get(f"/credit-notes/{direction}/NOPE/html").status_code == 404


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_pdf(db, client, direction) -> None:
    note = make_note(direction)

    response = client.get(f"/credit-notes/{direction}/{note.code}/pdf")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert note.code in response["Content-Disposition"]
