import factory
from factory.django import DjangoModelFactory

from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.warehouse import Batch
from .units import UnitOfMeasureFactory

PTYPES = {
    "B0100": 100,
    "B0200": 200,
    "B0400": 200,
    "B1000": 1000,
}


class PackageTypeFactory(DjangoModelFactory):
    class Meta:
        model = PackageType
        django_get_or_create = ("name",)

    name = factory.Iterator(PTYPES.keys())
    description = None
    amount = factory.LazyAttribute(lambda o: PTYPES[o.name])
    unit_of_measure = factory.SubFactory(UnitOfMeasureFactory)


def create_all_package_types():
    PackageTypeFactory.create_batch(size=4)


class BatchFactory(DjangoModelFactory):
    class Meta:
        model = Batch

    @classmethod
    def it(cls, **kwargs) -> Batch:
        return cls(**kwargs)  # type: ignore

    description = factory.Sequence(lambda n: f"Batch {n}")


def certified_batch_barcode(certification_code: str | None) -> str:
    """Barcode of a new batch, certified by a new certification (if code given)."""
    from apps.warehouse.tests.factories.certification import CertificationFactory

    cert = CertificationFactory(code=certification_code) if certification_code else None
    batch = BatchFactory.it(certification=cert)
    barcode = f"BATCH-{batch.pk}"
    batch.attach_barcode(barcode, is_primary=True)
    return barcode
