from decimal import Decimal

import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.stock_adjustment import (
    StockAdjustment,
    StockAdjustmentSnapshot,
    StockAdjustmentStatus,
)

from .user import UserFactory
from .warehouse import WarehouseItemFactory


class StockAdjustmentFactory(DjangoModelFactory[StockAdjustment]):
    """A raw row - the stock is NOT touched (use the service to apply it)"""

    class Meta:
        model = StockAdjustment

    item = factory.SubFactory(WarehouseItemFactory, amount=Decimal("10"))
    stock_product = factory.SelfAttribute("item.stock_product")
    location = factory.SelfAttribute("item.location")
    delta = Decimal("-1")
    status = StockAdjustmentStatus.PENDING
    requested_by = factory.SubFactory(UserFactory)


class StockAdjustmentSnapshotFactory(DjangoModelFactory[StockAdjustmentSnapshot]):
    class Meta:
        model = StockAdjustmentSnapshot

    period_from = factory.Faker("date_object")
    period_to = factory.Faker("date_object")
    summary = factory.LazyFunction(list)
