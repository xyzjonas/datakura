"""Resolve a scanned / typed location code into a `WarehouseLocation`."""

from django.db.models import QuerySet

from apps.warehouse.models.warehouse import WarehouseLocation

PREFIX_SEPARATOR = "-"


class WarehouseLocationService:
    @staticmethod
    def find(
        code: str, queryset: QuerySet[WarehouseLocation] | None = None
    ) -> WarehouseLocation | None:
        """
        Look a location up by its code. Returns None if unknown.

        Order: (1) exact code, (2) case-insensitive code, (3) legacy label form
        `<warehouse name>-<code>` (e.g. `C-AA-00-01`), where the location must really
        belong to the named warehouse. A direct code match always wins over the prefix form.
        """
        code = code.strip()
        if not code:
            return None
        qs = queryset if queryset is not None else WarehouseLocation.objects.all()

        location = qs.filter(code=code).first() or qs.filter(code__iexact=code).first()
        if location is not None:
            return location

        warehouse_name, separator, rest = code.partition(PREFIX_SEPARATOR)
        rest = rest.strip()
        if not separator or not warehouse_name.strip() or not rest:
            return None
        return qs.filter(
            warehouse__name__iexact=warehouse_name.strip(), code__iexact=rest
        ).first()

    @classmethod
    def resolve(
        cls, code: str, queryset: QuerySet[WarehouseLocation] | None = None
    ) -> WarehouseLocation:
        """Like `find` but raises `WarehouseLocation.DoesNotExist` for unknown codes."""
        location = cls.find(code, queryset)
        if location is None:
            raise WarehouseLocation.DoesNotExist(
                f"Warehouse location '{code}' does not exist."
            )
        return location


warehouse_location_service = WarehouseLocationService()
