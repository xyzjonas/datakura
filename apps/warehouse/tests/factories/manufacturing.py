from decimal import Decimal

import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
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
