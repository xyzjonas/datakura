"""
Soft validation of the counterparty's order number (`external_code`).

The number is free text, so the same one can be entered twice by mistake. Duplicates are
only *reported* (never blocked): same normalized code (trimmed, case-insensitive, empty
ignored) within the same counterparty - the customer for outbound orders/calculations,
the supplier for inbound orders. Cancelled orders count, soft-deleted calculations don't.
"""

from dataclasses import dataclass
from typing import Literal

from django.db.models import Exists, OuterRef, Q, QuerySet, Value
from django.db.models.functions import Coalesce, Lower, Trim

from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderState,
    OutboundCalculation,
    OutboundCalculationState,
    OutboundOrder,
    OutboundOrderState,
)

DuplicateKind = Literal["inbound", "outbound"]

_NORMALIZED = Lower(Trim(Coalesce("external_code", Value(""))))


@dataclass(frozen=True)
class DuplicateRef:
    code: str
    state: str
    # "inbound_order" | "outbound_order" | "outbound_calculation"
    type: str


def normalize_code(external_code: str | None) -> str:
    return (external_code or "").strip().lower()


class ExternalCodeDuplicatesService:
    @staticmethod
    def _matching(
        qs: QuerySet, party_field: str, party_code: str, normalized: str
    ) -> QuerySet:
        return qs.annotate(_norm=_NORMALIZED).filter(
            **{"_norm": normalized, f"{party_field}__code": party_code}
        )

    def find(
        self,
        kind: DuplicateKind,
        external_code: str | None,
        party_code: str | None,
        exclude_code: str | None = None,
    ) -> list[DuplicateRef]:
        """Records of the counterparty already using `external_code`."""
        normalized = normalize_code(external_code)
        if not normalized or not party_code:
            return []

        if kind == "inbound":
            inbound = self._matching(
                InboundOrder.objects.all(), "supplier", party_code, normalized
            )
            if exclude_code:
                inbound = inbound.exclude(code=exclude_code)
            return [
                DuplicateRef(
                    o.code, InboundOrderState.get_label(o.state), "inbound_order"
                )
                for o in inbound.order_by("created", "pk")
            ]

        excluded = self._outbound_exclusions(exclude_code)
        orders = self._matching(
            OutboundOrder.objects.all(), "customer", party_code, normalized
        ).exclude(code__in=excluded)
        calculations = self._matching(
            OutboundCalculation.objects.active(), "customer", party_code, normalized
        ).exclude(code__in=excluded)
        return [
            DuplicateRef(
                o.code, OutboundOrderState.get_label(o.state), "outbound_order"
            )
            for o in orders.order_by("created", "pk")
        ] + [
            DuplicateRef(
                c.code,
                OutboundCalculationState.get_label(c.state),
                "outbound_calculation",
            )
            for c in calculations.order_by("created", "pk")
        ]

    @staticmethod
    def _outbound_exclusions(code: str | None) -> set[str]:
        """The record itself plus its calculation <-> order twin (a mirror copy)."""
        if not code:
            return set()
        excluded = {code}
        for calc in OutboundCalculation.objects.filter(code=code).select_related(
            "order"
        ):
            if calc.order:
                excluded.add(calc.order.code)
        for order in OutboundOrder.objects.filter(code=code).select_related(
            "calculation"
        ):
            twin = getattr(order, "calculation", None)
            if twin:
                excluded.add(twin.code)
        return excluded

    def for_record(
        self, record: InboundOrder | OutboundOrder | OutboundCalculation
    ) -> list[DuplicateRef]:
        if isinstance(record, InboundOrder):
            return self.find(
                "inbound", record.external_code, record.supplier.code, record.code
            )
        return self.find(
            "outbound", record.external_code, record.customer.code, record.code
        )

    def annotate(
        self, qs: QuerySet, kind: Literal["inbound", "order", "calculation"]
    ) -> QuerySet:
        """Annotate `has_duplicate_external_code` (single `Exists`, no N+1 on lists)."""
        party = "supplier" if kind == "inbound" else "customer"

        def twin(model, active=False):
            base = model.objects.active() if active else model.objects.all()
            return (
                base.annotate(_n=_NORMALIZED)
                .filter(_n=OuterRef("_norm"), **{party: OuterRef(party)})
                .exclude(_n="")
            )

        exists: Exists | Q
        if kind == "inbound":
            exists = Exists(twin(InboundOrder).exclude(pk=OuterRef("pk")))
        elif kind == "calculation":
            exists = Exists(
                twin(OutboundOrder).exclude(calculation__pk=OuterRef("pk"))
            ) | Exists(twin(OutboundCalculation, True).exclude(pk=OuterRef("pk")))
        else:
            exists = Exists(twin(OutboundOrder).exclude(pk=OuterRef("pk"))) | Exists(
                twin(OutboundCalculation, True).exclude(order__pk=OuterRef("pk"))
            )
        return qs.annotate(_norm=_NORMALIZED).annotate(
            has_duplicate_external_code=exists & ~Q(_norm="")
        )


external_code_duplicates_service = ExternalCodeDuplicatesService()
