from collections.abc import Mapping, Sequence
from typing import TypeVar

from django.db.models import Model, QuerySet
from django.db.models.expressions import Combinable
from django.db.models.functions import Lower

from apps.warehouse.core.exceptions import WarehouseItemBadRequestError

T = TypeVar("T", bound=Model)

# public sort key -> ORM field name(s) or expression(s)
OrderingMap = Mapping[str, str | Combinable | Sequence[str | Combinable]]

UNPROCESSABLE = 422


class OrderingService:
    """Whitelisted `ordering=-created,customer` query param -> `order_by`."""

    @staticmethod
    def parse(ordering: str | None) -> list[tuple[str, bool]]:
        """Parse `a,-b` into `[("a", False), ("b", True)]` (first key wins)."""
        parsed: list[tuple[str, bool]] = []
        seen: set[str] = set()
        for raw in (ordering or "").split(","):
            token = raw.strip()
            if not token:
                continue
            descending = token.startswith("-")
            key = token.removeprefix("-").strip()
            if not key:
                raise WarehouseItemBadRequestError(
                    "Invalid ordering: empty field name.", http_status=UNPROCESSABLE
                )
            if key in seen:
                continue
            seen.add(key)
            parsed.append((key, descending))
        return parsed

    @classmethod
    def apply(
        cls,
        qs: QuerySet[T],
        ordering: str | None,
        allowed: OrderingMap,
        default: Sequence[str] = ("-created",),
    ) -> QuerySet[T]:
        """Order `qs`; unknown keys raise 422. `pk` tiebreaker is always appended."""
        parsed = cls.parse(ordering)
        unknown = [key for key, _ in parsed if key not in allowed]
        if unknown:
            raise WarehouseItemBadRequestError(
                f"Invalid ordering field(s): {', '.join(unknown)}. "
                f"Allowed: {', '.join(sorted(allowed))}.",
                http_status=UNPROCESSABLE,
            )
        if not parsed:
            return qs.order_by(*default, "pk")

        expressions: list[Combinable | str] = []
        for key, descending in parsed:
            targets = allowed[key]
            if isinstance(targets, str | Combinable):
                targets = [targets]
            for target in targets:
                expressions.append(cls._direction(target, descending))
        expressions.append("pk")
        return qs.order_by(*expressions)

    @staticmethod
    def _direction(target: str | Combinable, descending: bool) -> Combinable | str:
        if isinstance(target, str):
            return f"-{target}" if descending else target
        return target.desc() if descending else target.asc()  # type: ignore[attr-defined]


def lower(field: str) -> Lower:
    """Case-insensitive sort expression for text columns."""
    return Lower(field)


ordering_service = OrderingService()
