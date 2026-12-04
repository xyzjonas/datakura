from datetime import date
from decimal import Decimal
from importlib import import_module

import pytest
from django.apps import apps

from apps.warehouse.models.orders import CreditNoteState
from apps.warehouse.tests.factories.order import (
    CreditNoteCustomerFactory,
    CreditNoteCustomerItemFactory,
    CreditNoteSupplierFactory,
    CreditNoteSupplierItemFactory,
)
from apps.warehouse.tests.factories.product import (
    ProductTypeFactory,
    StockProductFactory,
)

migration = import_module("apps.warehouse.migrations.0127_credit_notes_overhaul")


def test_old_draft_value_is_the_waiting_state() -> None:
    # rows saved as 1 ("draft") must read as "waiting for confirmation" after the migration
    assert CreditNoteState.WAITING == 1 and CreditNoteState.CONFIRMED == 2
    assert CreditNoteState.get_label(1) == "waiting_for_confirmation"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("note_factory", "item_factory"),
    [
        (CreditNoteCustomerFactory, CreditNoteCustomerItemFactory),
        (CreditNoteSupplierFactory, CreditNoteSupplierItemFactory),
    ],
)
def test_backfill_tax_rate_takes_the_rate_of_the_product_type(
    note_factory, item_factory
) -> None:
    product = StockProductFactory(type=ProductTypeFactory(tax_rate=Decimal("12")))
    item = item_factory.it(
        credit_note=note_factory.it(), stock_product=product, tax_rate=Decimal("21")
    )

    migration.backfill_tax_rates(apps, None)

    item.refresh_from_db()
    assert item.tax_rate == Decimal("12")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "note_factory", [CreditNoteCustomerFactory, CreditNoteSupplierFactory]
)
def test_backfill_confirmed_date_only_for_confirmed_notes(note_factory) -> None:
    confirmed = note_factory.it(state=CreditNoteState.CONFIRMED)
    waiting = note_factory.it(state=CreditNoteState.WAITING)

    migration.backfill_confirmed_dates(apps, None)

    confirmed.refresh_from_db()
    waiting.refresh_from_db()
    assert confirmed.confirmed_date == confirmed.changed.date()
    assert isinstance(confirmed.confirmed_date, date)
    assert waiting.confirmed_date is None
