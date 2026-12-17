from factory.django import DjangoModelFactory

from apps.warehouse.models.warehouse import InventorySnapshot


class InventorySnapshotFactory(DjangoModelFactory[InventorySnapshot]):
    class Meta:
        model = InventorySnapshot
