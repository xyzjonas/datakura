"""Resolve a scanned / typed location code into a `WarehouseLocation`."""

import re

from django.db.models import Q, QuerySet

from apps.warehouse.models.warehouse import WarehouseLocation

_ALIAS_SPLIT = re.compile(r"[,\s]+")


class WarehouseLocationService:
    @staticmethod
    def find(
        code: str, queryset: QuerySet[WarehouseLocation] | None = None
    ) -> WarehouseLocation | None:
        """
        Look a location up by its code or alias. Returns None if unknown.

        Order: (1) exact code, (2) case-insensitive code, (3) one of the
        `code_alias` values (case-insensitive). A real code always wins over an alias.
        """
        code = code.strip()
        if not code:
            return None
        qs = queryset if queryset is not None else WarehouseLocation.objects.all()

        location = qs.filter(code=code).first() or qs.filter(code__iexact=code).first()
        if location is not None:
            return location

        wanted = code.casefold()
        for candidate in qs.filter(code_alias__icontains=code).order_by("pk"):
            aliases = _ALIAS_SPLIT.split(candidate.code_alias)
            if wanted in (alias.casefold() for alias in aliases):
                return candidate
        return None

    @staticmethod
    def search(
        term: str, queryset: QuerySet[WarehouseLocation] | None = None
    ) -> QuerySet[WarehouseLocation]:
        """Filter locations whose code or alias contains `term` (case-insensitive)."""
        qs = queryset if queryset is not None else WarehouseLocation.objects.all()
        term = term.strip()
        if not term:
            return qs
        return qs.filter(Q(code__icontains=term) | Q(code_alias__icontains=term))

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
