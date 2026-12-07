"""Factory Boy factories for warehouse and stock models"""

from decimal import Decimal

import factory
from factory.django import DjangoModelFactory
from factory.fuzzy import FuzzyChoice

from apps.warehouse.models.product import (
    Norm,
    NormType,
    ProductType,
    ProductGroup,
    PriceGroup,
    StockProduct,
    CustomerProductCode,
    StockProductPrice,
)
from .customer import CustomerFactory
from .units import UnitOfMeasureFactory


class ProductTypeFactory(DjangoModelFactory):
    class Meta:
        model = ProductType
        django_get_or_create = ("name",)

    name = FuzzyChoice(
        ["Raw Material", "Finished Good", "Component", "Consumable", "Tool"]
    )
    tax_rate = Decimal("21")
    analytical_account = None


class ProductGroupFactory(DjangoModelFactory):
    class Meta:
        model = ProductGroup
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Product Group {n}")
    parent = None  # Can be overridden to create hierarchies


class NormFactory(DjangoModelFactory):
    class Meta:
        model = Norm
        django_get_or_create = ("type", "code")
        skip_postgeneration_save = True

    type = NormType.DIN
    code = factory.Sequence(lambda n: str(100 + n))

    @factory.post_generation
    def equivalents(self, create, extracted, **kwargs):
        if create and extracted:
            self.equivalents.add(*extracted)  # type: ignore


class StockProductFactory(DjangoModelFactory):
    class Meta:
        model = StockProduct
        django_get_or_create = ("code",)

    @classmethod
    def it(cls, **kwargs) -> StockProduct:
        return cls(**kwargs)  # type: ignore

    name = factory.Sequence(lambda n: f"Product {n}")
    code = factory.Sequence(lambda n: f"PRD-{n:05d}")
    type = factory.SubFactory(ProductTypeFactory)
    group = factory.SubFactory(ProductGroupFactory)
    unit_of_measure = factory.SubFactory(UnitOfMeasureFactory)
    attributes = factory.Dict({"color": factory.Faker("color_name")})
    base_price = factory.Faker(
        "pydecimal", left_digits=4, right_digits=2, min_value=1, max_value=10000
    )
    purchase_price = factory.Faker(
        "pydecimal", left_digits=4, right_digits=2, min_value=1, max_value=10000
    )
    no_discount = False
    unit_weight = Decimal("1.00")


class PriceGroupFactory(DjangoModelFactory):
    class Meta:
        model = PriceGroup
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"GRP{n:03d}")
    name = factory.Sequence(lambda n: f"Group {n}")
    discount_percent = factory.Faker(
        "pydecimal", left_digits=2, right_digits=2, min_value=0, max_value=100
    )
    is_active = True


class StockProductPriceFactory(DjangoModelFactory):
    class Meta:
        model = StockProductPrice

    product = factory.SubFactory(StockProductFactory)
    fixed_price = factory.Faker(
        "pydecimal", left_digits=4, right_digits=2, min_value=0, max_value=10000
    )
    customer = factory.SubFactory(CustomerFactory)
    min_amount = None


class StockProductPriceCustomerFactory(StockProductPriceFactory):
    customer = factory.SubFactory(CustomerFactory)  # type: ignore


class CustomerProductCodeFactory(DjangoModelFactory):
    class Meta:
        model = CustomerProductCode

    @classmethod
    def it(cls, **kwargs) -> CustomerProductCode:
        return cls(**kwargs)  # type: ignore

    product = factory.SubFactory(StockProductFactory)
    customer = factory.SubFactory(CustomerFactory)
    code = factory.Sequence(lambda n: f"CC-{n:05d}")
