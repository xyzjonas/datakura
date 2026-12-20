from decimal import Decimal

import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
    ManufacturingOrderItemInspection,
    ManufacturingOrderState,
)
from .order import OutboundOrderFactory
from .product import StockProductFactory


class ManufacturingOrderFactory(DjangoModelFactory):
    class Meta:
        model = ManufacturingOrder

    @classmethod
    def it(cls, **kwargs) -> ManufacturingOrder:
        return cls(**kwargs)  # type: ignore

    code = factory.Sequence(lambda n: f"PV{n:06d}")
    state = ManufacturingOrderState.IN_PROGRESS

    class Params:
        external = factory.Trait(is_external=True)
        with_outbound_order = factory.Trait(
            outbound_order=factory.SubFactory(OutboundOrderFactory)
        )


class ManufacturingOrderItemFactory(DjangoModelFactory):
    class Meta:
        model = ManufacturingOrderItem

    @classmethod
    def it(cls, **kwargs) -> ManufacturingOrderItem:
        return cls(**kwargs)  # type: ignore

    order = factory.SubFactory(ManufacturingOrderFactory)
    in_product = factory.SubFactory(StockProductFactory)
    in_amount = Decimal("1")
    out_product = factory.SubFactory(StockProductFactory)
    out_amount = Decimal("1")
    index = factory.Sequence(lambda n: n)

    class Params:
        # external order, contractor price not set yet (added_price stays None)
        external = factory.Trait(
            order=factory.SubFactory(ManufacturingOrderFactory, external=True)
        )


class ManufacturingOrderItemInspectionFactory(DjangoModelFactory):
    class Meta:
        model = ManufacturingOrderItemInspection

    @classmethod
    def it(cls, **kwargs) -> ManufacturingOrderItemInspection:
        return cls(**kwargs)  # type: ignore

    item = factory.SubFactory(ManufacturingOrderItemFactory)
    columns = factory.LazyFunction(lambda: ["A", "B"])
    rows = factory.LazyFunction(lambda: [["1.00", "2.00"], ["3.00", None]])
