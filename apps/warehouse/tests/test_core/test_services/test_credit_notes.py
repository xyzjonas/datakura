from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from unittest import mock

import pytest

from apps.warehouse.core.schemas.credit_notes import CreditNoteDirection
from apps.warehouse.core.services.credit_notes import credit_notes_service
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.models.orders import (
    CreditNoteState,
    CreditNoteToCustomer,
    CreditNoteToSupplier,
)
from apps.warehouse.models.settings import CodeSequence, GlobalSettings
from apps.warehouse.models.warehouse import InboundWarehouseOrderItem
from apps.warehouse.tests.factories.order import (
    CreditNoteCustomerFactory,
    CreditNoteSupplierFactory,
    InboundOrderFactory,
    OutboundOrderFactory,
)
from apps.warehouse.tests.factories.product import (
    ProductTypeFactory,
    StockProductFactory,
)
from apps.warehouse.tests.factories.settings import GlobalSettingsFactory
from apps.warehouse.tests.factories.warehouse import InboundWarehouseOrderFactory

ISSUED = CreditNoteDirection.ISSUED
RECEIVED = CreditNoteDirection.RECEIVED


def _freeze(year: int, month: int):
    return mock.patch(
        "apps.warehouse.core.services.code_sequence.timezone.now",
        return_value=datetime(year, month, 3, 12, tzinfo=dt_timezone.utc),
    )


def _use(sequence: CodeSequence) -> None:
    GlobalSettingsFactory()
    GlobalSettings.objects.filter(pk=1).update(code_sequence=sequence)


# --- codes ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("direction", "order_factory", "prefix"),
    [
        (ISSUED, OutboundOrderFactory, "DV"),
        (RECEIVED, InboundOrderFactory, "DP"),
    ],
)
@pytest.mark.parametrize(
    ("sequence", "expected_suffix"),
    [(CodeSequence.YEARLY, "202600001"), (CodeSequence.MONTHLY, "2026110001")],
)
def test_first_code(
    db, context, direction, order_factory, prefix, sequence, expected_suffix
):
    _use(sequence)

    with _freeze(2026, 11):
        note = credit_notes_service.create_credit_note(
            direction, order_factory.it(), context
        )

    assert note.code == f"{prefix}{expected_suffix}"
    assert note.state == CreditNoteState.WAITING
    assert note.confirmed_date is None


@pytest.mark.parametrize(
    ("direction", "order_factory", "prefix"),
    [
        (ISSUED, OutboundOrderFactory, "DV"),
        (RECEIVED, InboundOrderFactory, "DP"),
    ],
)
def test_sequence_counts_up_and_rolls_over_with_the_period(
    db, context, direction, order_factory, prefix
):
    _use(CodeSequence.MONTHLY)
    order = order_factory.it()

    with _freeze(2026, 11):
        first = credit_notes_service.create_credit_note(direction, order, context)
        second = credit_notes_service.create_credit_note(direction, order, context)
    with _freeze(2026, 12):
        december = credit_notes_service.create_credit_note(direction, order, context)

    assert [first.code, second.code, december.code] == [
        f"{prefix}2026110001",
        f"{prefix}2026110002",
        f"{prefix}2026120001",
    ]


def test_directions_count_independently(db, context):
    _use(CodeSequence.YEARLY)

    with _freeze(2026, 11):
        issued = credit_notes_service.create_credit_note(
            ISSUED, OutboundOrderFactory.it(), context
        )
        received = credit_notes_service.create_credit_note(
            RECEIVED, InboundOrderFactory.it(), context
        )

    assert issued.code.endswith("00001") and received.code.endswith("00001")


def test_old_codes_are_kept_and_ignored_by_the_sequence(db, context):
    _use(CodeSequence.YEARLY)
    old_customer = CreditNoteCustomerFactory.it(code="DO2026110001")
    old_supplier = CreditNoteSupplierFactory.it(code="DV2026110001")

    with _freeze(2026, 11):
        new = credit_notes_service.create_credit_note(
            ISSUED, OutboundOrderFactory.it(), context
        )

    old_customer.refresh_from_db()
    old_supplier.refresh_from_db()
    assert (old_customer.code, old_supplier.code) == ("DO2026110001", "DV2026110001")
    assert new.code == "DV202600001"


# --- warehouse independence ----------------------------------------------------------


def test_several_notes_for_one_order_both_directions(db, context):
    inbound, outbound = InboundOrderFactory.it(), OutboundOrderFactory.it()

    for _ in range(2):
        credit_notes_service.create_credit_note(RECEIVED, inbound, context)
        credit_notes_service.create_credit_note(ISSUED, outbound, context)

    assert CreditNoteToSupplier.objects.filter(order=inbound).count() == 2
    assert CreditNoteToCustomer.objects.filter(order=outbound).count() == 2


def test_new_item_takes_the_tax_rate_of_the_product_type(db, context):
    note = credit_notes_service.create_credit_note(
        RECEIVED, InboundOrderFactory.it(), context
    )
    product = StockProductFactory(type=ProductTypeFactory(tax_rate=Decimal("12")))

    credit_notes_service.add_item(RECEIVED, note, product, Decimal("2"), Decimal("5"))
    credit_notes_service.add_item(RECEIVED, note, product, Decimal("3"), Decimal("5"))

    [item] = note.items.all()
    assert (item.amount, item.tax_rate) == (Decimal("5"), Decimal("12"))


# --- discarding a receipt row into a credit note (warehouse flow) ---------------------


def _discard(receipt, amount, context):
    item = InboundWarehouseOrderItem.objects.filter(warehouse_order=receipt).first()
    assert item is not None
    return warehouse_service.remove_from_order_to_credit_note(
        receipt.code, item.pk, amount, context=context
    )


def test_discarding_twice_fills_one_waiting_note_of_the_receipt(db, context):
    receipt = InboundWarehouseOrderFactory.create_complete(amount=10, unit_price=5)

    _discard(receipt, 2, context)
    result = _discard(receipt, 3, context)

    [note] = CreditNoteToSupplier.objects.filter(warehouse_order=receipt)
    assert note.code.startswith("DP")
    assert note.order == receipt.order
    assert [i.amount for i in note.items.all()] == [Decimal("5")]
    assert result.credit_note.code == note.code


@pytest.mark.parametrize("state", [CreditNoteState.CONFIRMED, CreditNoteState.REJECTED])
def test_discarding_after_the_note_was_closed_opens_a_new_note(db, context, state):
    receipt = InboundWarehouseOrderFactory.create_complete(amount=10, unit_price=5)
    _discard(receipt, 2, context)
    closed = CreditNoteToSupplier.objects.get(warehouse_order=receipt)
    closed.state = state
    closed.save()

    result = _discard(receipt, 1, context)

    assert CreditNoteToSupplier.objects.filter(order=receipt.order).count() == 2
    assert result.credit_note.code != closed.code
    assert result.credit_note.state == "waiting_for_confirmation"
    closed.refresh_from_db()
    assert closed.state == state
    assert closed.items.get().amount == Decimal("2")


def test_two_receipts_of_one_order_get_their_own_notes(db, context):
    first = InboundWarehouseOrderFactory.create_complete(amount=10, unit_price=5)
    second = InboundWarehouseOrderFactory.create_complete(amount=10, unit_price=5)
    second.order = first.order
    second.save()

    _discard(first, 1, context)
    _discard(second, 1, context)

    assert CreditNoteToSupplier.objects.filter(order=first.order).count() == 2
