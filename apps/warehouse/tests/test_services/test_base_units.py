from decimal import Decimal

import pytest

from apps.warehouse.core.schemas.document_templates import (
    LayoutFieldSchema,
    LayoutPartSchema,
)
from apps.warehouse.core.services.document_data import SPECS, add_base_units
from apps.warehouse.core.services.label_templates import (
    default_layout,
    label_template_service,
)
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.label_template import LabelTarget
from apps.warehouse.tests.factories.product import StockProductFactory
from apps.warehouse.tests.factories.units import UnitOfMeasureFactory
from apps.warehouse.tests.factories.warehouse import InboundWarehouseOrderFactory


@pytest.fixture
def uoms(db):
    ks = UnitOfMeasureFactory(name="KS", amount_of_base_uom=1)
    hundred = UnitOfMeasureFactory(name="100KS", base_uom=ks, amount_of_base_uom=100)
    # a unit with a base but without the ratio cannot be recounted
    broken = UnitOfMeasureFactory(name="BAL", base_uom=ks, amount_of_base_uom=None)
    return ks, hundred, broken


@pytest.mark.parametrize(
    "amount, unit, base_amount, base_unit",
    [
        (5, "100KS", 500, "KS"),  # the point of it all
        (Decimal("2.5"), "100KS", 250, "KS"),
        (0, "100KS", 0, "KS"),
        (7, "KS", 7, "KS"),  # a base unit is its own base
        (7, "BAL", 7, "BAL"),  # no ratio -> untouched
        (7, "UNKNOWN", 7, "UNKNOWN"),
        (7, None, 7, None),
        (7, "", 7, ""),
        (None, "100KS", None, "100KS"),
    ],
)
def test_add_base_units(uoms, amount, unit, base_amount, base_unit) -> None:
    items = [{"amount": amount, "unit": unit}]

    add_base_units(items)

    assert items[0]["base_amount"] == base_amount
    assert items[0]["base_unit"] == base_unit
    assert (items[0]["amount"], items[0]["unit"]) == (amount, unit)  # never changed


def test_add_base_units_takes_one_query_for_all_items(uoms, django_assert_num_queries):
    items = [{"amount": i, "unit": "100KS"} for i in range(20)]

    with django_assert_num_queries(1):
        add_base_units(items)

    assert [i["base_amount"] for i in items[:3]] == [0, 100, 200]


def test_add_base_units_of_no_items(db) -> None:
    add_base_units([])


@pytest.mark.parametrize(
    "target", [t for t in DocumentTarget if "amount" in SPECS[t].fields_of("items")]
)
def test_every_document_with_amounts_offers_the_base_ones(target) -> None:
    fields = SPECS[target].fields_of("items")

    assert {"base_amount", "base_unit"} <= set(fields)
    assert fields["base_amount"].kind.value == "quantity"


@pytest.mark.parametrize(
    "target", [t for t in DocumentTarget if "amount" in SPECS[t].fields_of("items")]
)
def test_every_catalog_offers_the_base_amount(target) -> None:
    keys = {f.key for f in SPECS[target].item_columns}

    assert {"amount", "unit", "base_amount", "base_unit"} <= keys


def test_goods_receipt_item_carries_the_base_values(uoms) -> None:
    _, hundred, _ = uoms
    product = StockProductFactory(code="BASE-1", unit_of_measure=hundred)
    code = InboundWarehouseOrderFactory.create_complete(product=product, amount=5).code

    (item,) = SPECS[DocumentTarget.GOODS_RECEIPT].build(code).items

    assert (item["amount"], str(item["unit"])) == (5, "100KS")
    assert (item["base_amount"], item["base_unit"]) == (500, "KS")


def test_label_prints_the_base_amount(uoms) -> None:
    _, hundred, _ = uoms
    product = StockProductFactory(code="BASE-2", unit_of_measure=hundred)
    code = InboundWarehouseOrderFactory.create_complete(product=product, amount=5).code
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[2].columns = [
        [
            LayoutFieldSchema(
                show_label=False,
                separator=" ",
                parts=[
                    LayoutPartSchema(key="base_amount", show_label=False),
                    LayoutPartSchema(key="base_unit", show_label=False),
                ],
            ),
            LayoutFieldSchema(
                show_label=False,
                separator=" x ",
                parts=[
                    LayoutPartSchema(key="amount", show_label=False),
                    LayoutPartSchema(key="unit", show_label=False),
                ],
            ),
        ]
    ]

    zpl = label_template_service.render_preview(
        LabelTarget.GOODS_RECEIPT, code, 1, layout
    ).zpl

    assert "^FD500 KS^FS" in zpl
    assert "^FD5 x 100KS^FS" in zpl  # the original is still available


def test_label_of_a_unit_without_base_prints_the_plain_amount(uoms) -> None:
    ks, _, _ = uoms
    product = StockProductFactory(code="BASE-3", unit_of_measure=ks)
    code = InboundWarehouseOrderFactory.create_complete(product=product, amount=5).code
    layout = default_layout(LabelTarget.GOODS_RECEIPT)
    layout.sections[2].columns = [
        [
            LayoutFieldSchema(
                show_label=False,
                separator=" ",
                parts=[
                    LayoutPartSchema(key="base_amount", show_label=False),
                    LayoutPartSchema(key="base_unit", show_label=False),
                ],
            )
        ]
    ]

    zpl = label_template_service.render_preview(
        LabelTarget.GOODS_RECEIPT, code, 1, layout
    ).zpl

    assert "^FD5 KS^FS" in zpl
