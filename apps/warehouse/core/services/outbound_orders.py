import datetime
from decimal import Decimal
from enum import StrEnum
from collections.abc import Iterable
from typing import cast

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import (
    OutboundOrderHasPickedItemsError,
    QuickSellError,
    WarehouseItemBadRequestError,
)
from apps.warehouse.core.query_optimization import outbound_orders_for_schema
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.invoice import InvoiceStoreSchema
from apps.warehouse.core.schemas.orders import (
    OutboundOrderCreateOrUpdateSchema,
    OutboundOrderItemCreateSchema,
    OutboundOrderItemSchema,
    OutboundOrderSchema,
    QuickOrderSchema,
)
from apps.warehouse.core.services.ordering import OrderingMap, lower, ordering_service
from apps.warehouse.core.services import audit_service
from apps.warehouse.core.services.code_sequence import (
    generate_next_sequential_code,
)
from apps.warehouse.core.services.item_reorder import (
    compact_order_items,
    reorder_order_items,
)
from apps.warehouse.core.services.outbound_common import (
    apply_item_prices,
    build_item_pricing_details,
    diff_schemas,
    get_customer_contact_or_none,
    get_desired_batch_or_none,
    get_desired_package_or_none,
    has_completed_warehouse_order,
    reprice_items_for_document_currency,
    resolve_document_currencies,
    resolve_item_prices,
    validate_desired_packaging,
    outbound_order_schema,
    outbound_order_schema_with_pricing,
    with_pricing_details,
)
from apps.warehouse.core.services.customer_codes import customer_product_codes_service
from apps.warehouse.core.services.printing.auto_print import auto_print_service
from apps.warehouse.core.services.picking_planner import plan_for_order_item
from apps.warehouse.core.services.shipping import shipping_service
from apps.warehouse.core.services.gate_emails import gate_email_service
from apps.warehouse.models.settings import EmailGate
from apps.warehouse.core.services.warehouse_order_factory import (
    WarehouseOrderKind,
    create_warehouse_order,
)
from apps.warehouse.core.transformation import (
    customer_codes_of_items,
    outbound_order_item_orm_to_schema,
    outbound_order_orm_to_schema,
)
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.orders import (
    Invoice,
    InvoicePaymentMethod,
    OutboundOrder,
    OutboundOrderItem,
    OutboundOrderState,
)
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.warehouse import (
    Batch,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
    OutboundWarehouseOrderState,
    WarehouseItem,
)


ORDERS_ORDERING: OrderingMap = {
    "code": "code",
    "created": "created",
    "state": "state",
    "customer": lower("customer__name"),
    "currency": "currency",
    "calculation": "calculation__code",
    "requested_delivery_date": "requested_delivery_date",
    "expedition_date": "planned_expedition_date",
}


class OutboundInvoiceState(StrEnum):
    WITH_INVOICE = "with_invoice"
    WITHOUT_INVOICE = "without_invoice"


class OutboundOrdersService:
    _EDITABLE_WAREHOUSE_ORDER_STATES = (
        OutboundWarehouseOrderState.DRAFT,
        OutboundWarehouseOrderState.PENDING,
        OutboundWarehouseOrderState.STARTED,
    )

    @staticmethod
    def _has_physical_items(order: OutboundOrder) -> bool:
        return order.items.filter(
            stock_product__type__non_physical=False, is_returned=False
        ).exists()

    @staticmethod
    def _resolve_invoiced_state(invoice: Invoice) -> OutboundOrderState:
        if invoice.paid_date is not None:
            return OutboundOrderState.COMPLETED_PAID

        if invoice.due_date and invoice.due_date < timezone.localdate():
            return OutboundOrderState.WAITING_FOR_PAYMENT

        return OutboundOrderState.INVOICED

    @classmethod
    def sync_state_after_warehouse_completion(
        cls,
        order: OutboundOrder,
        context: RequestContext,
    ) -> None:
        if order.state == OutboundOrderState.CANCELLED:
            return

        target_state = OutboundOrderState.SENT
        if order.invoice_id is not None:
            invoice = order.invoice or Invoice.objects.get(pk=order.invoice_id)
            target_state = cls._resolve_invoiced_state(invoice)

        if order.state != target_state:
            cls.transition_order(
                order.code,
                context=context,
                target_state=target_state,
            )

    @classmethod
    def sync_state_from_invoice(
        cls,
        order: OutboundOrder,
        context: RequestContext,
    ) -> None:
        if order.state == OutboundOrderState.CANCELLED or order.invoice_id is None:
            return

        if not has_completed_warehouse_order(order):
            raise WarehouseItemBadRequestError(
                f"Outbound order '{order.code}' must have completed warehouse order before invoicing."
            )

        invoice = order.invoice or Invoice.objects.get(pk=order.invoice_id)
        target_state = cls._resolve_invoiced_state(invoice)
        if order.state != target_state:
            cls.transition_order(
                order.code,
                context=context,
                target_state=target_state,
            )

    @classmethod
    def _build_outbound_warehouse_order_items(
        cls,
        *,
        warehouse_order: OutboundWarehouseOrder,
    ) -> None:
        linked_order = warehouse_order.order
        if linked_order is None:
            raise WarehouseItemBadRequestError(
                f"Outbound warehouse order '{warehouse_order.code}' has no linked order."
            )

        next_index = 0
        for order_item in (
            linked_order.items.filter(
                stock_product__type__non_physical=False, is_returned=False
            )
            .select_related(
                "stock_product",
                "desired_package_type",
                "desired_batch",
            )
            .order_by("index", "created")
        ):
            for row_amount, reserved_item in cls._plan_rows(
                order_item, Decimal(str(order_item.amount))
            ):
                OutboundWarehouseOrderItem.objects.create(
                    warehouse_order=warehouse_order,
                    source_order_item=order_item,
                    stock_product=order_item.stock_product,
                    amount=row_amount,
                    desired_package_type=order_item.desired_package_type,
                    desired_batch=order_item.desired_batch,
                    required_origin_country=order_item.required_origin_country,
                    reserved_item=reserved_item,
                    reserved_amount=row_amount if reserved_item else Decimal("0"),
                    unavailable=reserved_item is None,
                    index=next_index,
                )
                next_index += 1

    @staticmethod
    def _plan_rows(
        order_item: OutboundOrderItem,
        amount: Decimal,
        exclude_reservations_of: Iterable[int] | None = None,
    ) -> list[tuple[Decimal, WarehouseItem | None]]:
        """Pick rows for `amount` of an OP item: one per proposal, orphan for the rest."""
        picking_plan = plan_for_order_item(
            stock_product_id=order_item.stock_product_id,
            package_type_id=order_item.desired_package_type_id,
            batch_id=order_item.desired_batch_id,
            amount=amount,
            exclude_reservations_of=exclude_reservations_of,
        )
        rows: list[tuple[Decimal, WarehouseItem | None]] = [
            (proposal.amount, proposal.item) for proposal in picking_plan.proposals
        ]
        if picking_plan.missing > 0:
            # not enough stock: unreserved orphan row, flagged "unavailable" in the UI
            rows.append((picking_plan.missing, None))
        return rows

    @staticmethod
    def get_outbound_order(code: str) -> OutboundOrderSchema:
        order = outbound_orders_for_schema().get(code=code)
        return with_pricing_details(outbound_order_orm_to_schema(order), order)

    @staticmethod
    def get_outbound_orders(
        search_term: str | None = None,
        stock_product_code: str | None = None,
        customer_code: str | None = None,
        include_all: bool = False,
        invoice_state: OutboundInvoiceState | None = None,
        shipped_from: datetime.date | None = None,
        shipped_to: datetime.date | None = None,
        ordering: str | None = None,
    ) -> QuerySet[OutboundOrder]:
        """
        `shipped_*` bounds are inclusive local (Europe/Prague) dates of `fulfilled_date`;
        orders not shipped yet are excluded when a bound is set. Any of the invoice /
        shipped filters lifts the default hiding of finished orders.
        """
        qs = outbound_orders_for_schema()
        has_extra_filter = bool(invoice_state or shipped_from or shipped_to)
        if not include_all and not search_term and not has_extra_filter:
            qs = qs.exclude(
                state__in=[
                    OutboundOrderState.CANCELLED,
                    OutboundOrderState.COMPLETED,
                    OutboundOrderState.COMPLETED_PAID,
                ]
            )

        if search_term:
            search_term = search_term.lower()
            qs = qs.filter(
                Q(code__iexact=search_term)
                | Q(code__icontains=search_term)
                | Q(calculation__code__icontains=search_term)
                | Q(customer__name__icontains=search_term)
                | Q(external_code__icontains=search_term)
            )

        if stock_product_code:
            qs = qs.filter(items__stock_product__code=stock_product_code).distinct()

        if customer_code:
            qs = qs.filter(customer__code=customer_code)

        if invoice_state == OutboundInvoiceState.WITH_INVOICE:
            qs = qs.filter(invoice__isnull=False)
        elif invoice_state == OutboundInvoiceState.WITHOUT_INVOICE:
            qs = qs.filter(invoice__isnull=True)

        if shipped_from:
            qs = qs.filter(fulfilled_date__date__gte=shipped_from)
        if shipped_to:
            qs = qs.filter(fulfilled_date__date__lte=shipped_to)

        return ordering_service.apply(qs, ordering, ORDERS_ORDERING)

    @staticmethod
    def _get_customer_or_none(customer_code: str | None) -> Customer | None:
        if not customer_code:
            return None
        return Customer.objects.get(code=customer_code)

    @classmethod
    def generate_next_outgoing_order_code(cls) -> str:
        return generate_next_sequential_code(
            queryset=OutboundOrder.objects.all(),
            prefix="OP",
        )

    @staticmethod
    def _assert_order_editable(order: OutboundOrder) -> None:
        if order.state in (
            OutboundOrderState.CANCELLED,
            OutboundOrderState.COMPLETED,
            OutboundOrderState.INVOICED,
            OutboundOrderState.WAITING_FOR_PAYMENT,
            OutboundOrderState.COMPLETED_PAID,
        ):
            raise WarehouseItemBadRequestError(
                f"Outbound order '{order.code}' can no longer be edited (state={order.state})."
            )

    @staticmethod
    def _assert_order_cancellable(order: OutboundOrder) -> None:
        """Editable and no goods physically picked (and not taken back) on any live V."""
        OutboundOrdersService._assert_order_editable(order)
        picked_codes = sorted(
            OutboundWarehouseOrderItem.objects.filter(
                warehouse_order__order=order,
                warehouse_item__isnull=False,
                returned_at__isnull=True,
            )
            .exclude(warehouse_order__state=OutboundWarehouseOrderState.CANCELLED)
            .values_list("warehouse_order__code", flat=True)
            .distinct()
        )
        if picked_codes:
            raise OutboundOrderHasPickedItemsError(
                f"Outbound order '{order.code}' cannot be cancelled, goods were already "
                f"picked on {', '.join(picked_codes)}. Use a return instead."
            )

    @classmethod
    def _cancel_warehouse_orders(
        cls, order: OutboundOrder, context: RequestContext
    ) -> None:
        """Cancel all live V of the order (all or nothing); refused once goods were picked."""
        from apps.warehouse.core.services.warehouse import warehouse_service

        with transaction.atomic():
            cls._assert_order_cancellable(order)
            for warehouse_order in order.warehouse_orders.exclude(
                state=OutboundWarehouseOrderState.CANCELLED
            ):
                warehouse_service.cancel_outbound_warehouse_order(
                    warehouse_order, context
                )

    @staticmethod
    def _requires_warehouse_sync(order: OutboundOrder) -> bool:
        return (
            order.warehouse_orders.exists()
            or order.state != OutboundOrderState.SUBMITTED
        )

    @classmethod
    def _find_open_warehouse_order(
        cls,
        order: OutboundOrder,
    ) -> OutboundWarehouseOrder | None:
        return (
            order.warehouse_orders.filter(
                state__in=cls._EDITABLE_WAREHOUSE_ORDER_STATES,
            )
            .order_by("-created", "-pk")
            .first()
        )

    @classmethod
    def _create_outbound_warehouse_order(
        cls,
        order: OutboundOrder,
        context: RequestContext,
        primary_order: OutboundWarehouseOrder | None = None,
    ) -> OutboundWarehouseOrder:
        if primary_order is None:
            warehouse_order = create_warehouse_order(
                WarehouseOrderKind.SALES_OUTBOUND,
                context,
                sales_order=order,
            )
        else:
            warehouse_order = create_warehouse_order(
                WarehouseOrderKind.CHILD_OUTBOUND,
                context,
                primary_order=primary_order,
            )

        # warning only logged here - there is no response to carry it
        auto_print_service.print_issue_note_on_commit(warehouse_order.code, context)

        outbound_orders_service.transition_order(
            order.code, context, target_state=OutboundOrderState.PICKING
        )

        return warehouse_order  # type: ignore[return-value]

    @classmethod
    def _ensure_editable_warehouse_order(
        cls,
        order: OutboundOrder,
        context: RequestContext,
    ) -> OutboundWarehouseOrder:
        open_order = cls._find_open_warehouse_order(order)
        if open_order is not None:
            return open_order

        latest_order = order.warehouse_orders.order_by("-created", "-pk").first()
        if latest_order is None:
            warehouse_order = cls._create_outbound_warehouse_order(order, context)
            cls._build_outbound_warehouse_order_items(warehouse_order=warehouse_order)
            return warehouse_order

        return cls._create_outbound_warehouse_order(
            order,
            context,
            primary_order=latest_order,
        )

    @staticmethod
    def _get_assigned_warehouse_requirements(
        order_item: OutboundOrderItem,
    ) -> QuerySet[OutboundWarehouseOrderItem]:
        return order_item.warehouse_order_items.filter(warehouse_item__isnull=False)

    @classmethod
    def _get_assigned_amount(cls, order_item: OutboundOrderItem) -> Decimal:
        return sum(
            (
                Decimal(str(requirement.amount))
                for requirement in cls._get_assigned_warehouse_requirements(order_item)
            ),
            Decimal(0),
        )

    @classmethod
    def _assert_assigned_requirements_compatible(
        cls,
        order_item: OutboundOrderItem,
    ) -> None:
        assigned_requirements = cls._get_assigned_warehouse_requirements(order_item)
        if not assigned_requirements.exists():
            return

        target_signature = (
            order_item.desired_package_type_id,
            order_item.desired_batch_id,
        )
        assigned_signatures = set(
            assigned_requirements.values_list(
                "desired_package_type_id",
                "desired_batch_id",
            )
        )
        if assigned_signatures != {target_signature}:
            raise WarehouseItemBadRequestError(
                "Assigned warehouse items prevent changing package or batch requirements."
            )

    @classmethod
    def _sync_order_item_to_warehouse_orders(
        cls,
        *,
        order: OutboundOrder,
        order_item: OutboundOrderItem,
        context: RequestContext,
    ) -> None:
        if not cls._requires_warehouse_sync(order):
            return

        # goods taken back from the customer are received, never picked
        if order_item.is_returned:
            return

        # non-physical products (services, fees...) are only invoiced, never picked
        if order_item.stock_product.type.non_physical:
            return

        cls._assert_assigned_requirements_compatible(order_item)

        assigned_amount = cls._get_assigned_amount(order_item)
        requested_amount = Decimal(str(order_item.amount))
        if requested_amount < assigned_amount:
            raise WarehouseItemBadRequestError(
                "Assigned warehouse items prevent decreasing amount below already assigned quantity."
            )

        remaining_amount = requested_amount - assigned_amount
        pending_requirements = list(
            order_item.warehouse_order_items.select_related("warehouse_order")
            .filter(
                warehouse_item__isnull=True,
                warehouse_order__state__in=cls._EDITABLE_WAREHOUSE_ORDER_STATES,
            )
            .order_by("created", "pk")
        )

        touched_warehouse_orders = {
            requirement.warehouse_order_id: requirement.warehouse_order
            for requirement in pending_requirements
        }

        if remaining_amount == 0:
            if pending_requirements:
                OutboundWarehouseOrderItem.objects.filter(
                    pk__in=[requirement.pk for requirement in pending_requirements]
                ).delete()
            cls._cancel_emptied_warehouse_orders(
                touched_warehouse_orders.values(), context
            )
            return

        target_order = cls._find_open_warehouse_order(order)
        if target_order is None:
            target_order = cls._ensure_editable_warehouse_order(order, context)

        # the plan is recomputed for the whole remaining amount (own old reservations
        # do not block themselves)
        rows = cls._plan_rows(
            order_item,
            remaining_amount,
            exclude_reservations_of=[r.pk for r in pending_requirements],
        )
        primary_requirement = pending_requirements[0] if pending_requirements else None
        if len(pending_requirements) > 1:
            OutboundWarehouseOrderItem.objects.filter(
                pk__in=[requirement.pk for requirement in pending_requirements[1:]]
            ).delete()

        for position, (row_amount, reserved_item) in enumerate(rows):
            values = {
                "warehouse_order": target_order,
                "stock_product": order_item.stock_product,
                "amount": row_amount,
                "desired_package_type": order_item.desired_package_type,
                "desired_batch": order_item.desired_batch,
                "required_origin_country": order_item.required_origin_country,
                "reserved_item": reserved_item,
                "reserved_amount": row_amount if reserved_item else Decimal("0"),
                "unavailable": reserved_item is None,
                "index": order_item.index,
            }
            if position == 0 and primary_requirement is not None:
                for field, value in values.items():
                    setattr(primary_requirement, field, value)
                primary_requirement.save(update_fields=[*values, "changed"])
            else:
                OutboundWarehouseOrderItem.objects.create(
                    source_order_item=order_item, **values
                )

        # requirements moved away / deduplicated may have left a V without rows
        cls._cancel_emptied_warehouse_orders(touched_warehouse_orders.values(), context)

    @staticmethod
    def _cancel_emptied_warehouse_orders(
        warehouse_orders: Iterable[OutboundWarehouseOrder],
        context: RequestContext,
    ) -> None:
        from apps.warehouse.core.services.warehouse import warehouse_service

        for warehouse_order in warehouse_orders:
            warehouse_service.cancel_if_empty(warehouse_order, context)

    @staticmethod
    def update_or_create_outgoing(
        params: OutboundOrderCreateOrUpdateSchema,
        context: RequestContext,
        code: str | None = None,
    ) -> OutboundOrderSchema:
        if code is None:
            code = OutboundOrdersService.generate_next_outgoing_order_code()

        previous_order_schema = None
        existing_order = OutboundOrder.objects.filter(code=code).first()
        if existing_order:
            OutboundOrdersService._assert_order_editable(existing_order)
            previous_order_schema = outbound_order_schema(existing_order)

        customer = Customer.objects.get(code=params.customer_code)
        contact = get_customer_contact_or_none(customer, params.contact_id)
        currency, document_currency, exchange_rate = resolve_document_currencies(
            existing_order, customer, params.document_currency
        )
        values = dict(
            external_code=params.external_code,
            description=params.description,
            note=params.note,
            currency=currency,
            document_currency=document_currency,
            exchange_rate=exchange_rate,
            customer=customer,
            contact=contact,
            requested_delivery_date=params.requested_delivery_date,
        )
        with transaction.atomic():
            order, created = OutboundOrder.objects.update_or_create(
                code=code, create_defaults=values, defaults=values
            )
            if (
                existing_order
                and existing_order.document_currency != order.document_currency
            ):
                reprice_items_for_document_currency(order)
            if (
                existing_order
                and existing_order.contact_id != order.contact_id
                and order.contact_id is not None
            ):
                # the shipping address follows the contact person
                shipping_service.sync_address_with_contact(order)
            if created:
                audit_service.add_entry(
                    order,
                    action=AuditAction.CREATE,
                    user=context.user_id,
                    reason=AuditMessages.ORDER_CREATED.CS,
                )
            else:
                if previous_order_schema:
                    audit_service.add_entry(
                        order,
                        user=context.user_id,
                        action=AuditAction.UPDATE,
                        reason=AuditMessages.ORDER_UPDATED.CS,
                        changes=diff_schemas(
                            previous_order_schema, outbound_order_schema(order)
                        ),
                    )

        return outbound_order_schema_with_pricing(order)

    @staticmethod
    def _store_customer_product_code(
        order: OutboundOrder,
        stock_product: StockProduct,
        item: OutboundOrderItemCreateSchema,
    ) -> None:
        """A code given with the item becomes the customer's code of the product."""
        customer_product_codes_service.upsert_if_given(
            stock_product, order.customer, item.customer_product_code
        )

    @staticmethod
    def _assert_quick_item_available(
        *,
        order: OutboundOrder,
        stock_product: StockProduct,
        amount: Decimal,
        desired_package_type: PackageType | None,
        desired_batch: Batch | None,
    ) -> None:
        """Quick sell goes out right away: reject what free stock cannot cover."""
        if order.state != OutboundOrderState.PICKING:
            raise QuickSellError(
                f"Rychlý prodej {order.code} je uzavřen, položky už nelze přidávat."
            )
        # services, fees... are never picked
        if stock_product.type.non_physical:
            return
        picking_plan = plan_for_order_item(
            stock_product_id=stock_product.pk,
            package_type_id=desired_package_type.pk if desired_package_type else None,
            batch_id=desired_batch.pk if desired_batch else None,
            amount=amount,
        )
        if picking_plan.missing > 0:
            available = amount - picking_plan.missing
            raise QuickSellError(
                f"Nedostatek volného zboží '{stock_product.code}': požadováno "
                f"{amount.normalize():f}, volně k dispozici {available.normalize():f}."
            )

    @classmethod
    def add_item(
        cls,
        code: str,
        item: OutboundOrderItemCreateSchema,
        context: RequestContext,
    ) -> OutboundOrderItemSchema:
        order = OutboundOrder.objects.prefetch_related("warehouse_orders").get(
            code=code
        )
        cls._assert_order_editable(order)
        stock_product = StockProduct.objects.get(code=item.product_code)
        desired_package_type = get_desired_package_or_none(
            item.desired_package_type_name
        )
        desired_batch = get_desired_batch_or_none(item.desired_batch_code)

        with transaction.atomic():
            # lock the order row to serialize concurrent index allocation
            OutboundOrder.objects.select_for_update().get(pk=order.pk)
            next_index = order.items.count()
            amount = Decimal(str(item.amount))
            prices = resolve_item_prices(order, item, amount)
            validate_desired_packaging(
                stock_product=stock_product,
                amount=amount,
                desired_package_type=desired_package_type,
            )
            if order.is_quick:
                cls._assert_quick_item_available(
                    order=order,
                    stock_product=stock_product,
                    amount=amount,
                    desired_package_type=desired_package_type,
                    desired_batch=desired_batch,
                )
            item_model = OutboundOrderItem.objects.create(
                stock_product=stock_product,
                amount=amount,
                order=order,
                total_price=prices.total_price,
                unit_price=prices.unit_price,
                document_total_price=prices.document_total_price,
                document_unit_price=prices.document_unit_price,
                index=item.index if item.index is not None else next_index,
                desired_package_type=desired_package_type,
                desired_batch=desired_batch,
                note=item.note,
                required_origin_country=item.required_origin_country,
            )
            if order.state != OutboundOrderState.SUBMITTED:
                cls._assert_origin_country_present(order, [item_model])
            cls._store_customer_product_code(order, stock_product, item)
            cls._sync_order_item_to_warehouse_orders(
                order=order,
                order_item=item_model,
                context=context,
            )
        pricing_details = build_item_pricing_details(
            order=order,
            stock_product=stock_product,
            selected_unit_price=prices.unit_price,
            total_price=prices.total_price,
        )
        return outbound_order_item_orm_to_schema(
            item_model,
            pricing_details=pricing_details,
            customer_codes=customer_codes_of_items(order.customer, [item_model]),
        )

    @classmethod
    def update_item(
        cls,
        code: str,
        item_index: int,
        item: OutboundOrderItemCreateSchema,
        context: RequestContext,
    ) -> OutboundOrderItemSchema:
        order = OutboundOrder.objects.prefetch_related("warehouse_orders").get(
            code=code
        )
        cls._assert_order_editable(order)
        item_model = OutboundOrderItem.objects.get(order=order, index=item_index)
        if item_model.is_returned:
            raise WarehouseItemBadRequestError(
                "Returned rows are read-only (goods were already taken back)."
            )
        desired_package_type = get_desired_package_or_none(
            item.desired_package_type_name
        )
        desired_batch = get_desired_batch_or_none(item.desired_batch_code)

        with transaction.atomic():
            amount = Decimal(str(item.amount))
            prices = resolve_item_prices(order, item, amount)
            validate_desired_packaging(
                stock_product=item_model.stock_product,
                amount=amount,
                desired_package_type=desired_package_type,
            )
            item_model.amount = amount
            apply_item_prices(item_model, prices)
            item_model.desired_package_type = desired_package_type
            item_model.desired_batch = desired_batch
            item_model.note = item.note
            item_model.required_origin_country = item.required_origin_country
            if item.index is not None:
                item_model.index = item.index
            if order.state != OutboundOrderState.SUBMITTED:
                cls._assert_origin_country_present(order, [item_model])
            item_model.save()
            cls._store_customer_product_code(order, item_model.stock_product, item)
            cls._sync_order_item_to_warehouse_orders(
                order=order,
                order_item=item_model,
                context=context,
            )
        pricing_details = build_item_pricing_details(
            order=order,
            stock_product=item_model.stock_product,
            selected_unit_price=item_model.unit_price,
            total_price=item_model.total_price,
        )
        return outbound_order_item_orm_to_schema(
            item_model,
            pricing_details=pricing_details,
            customer_codes=customer_codes_of_items(order.customer, [item_model]),
        )

    @classmethod
    def remove_item(
        cls,
        code: str,
        item_index: int,
        context: RequestContext,
    ) -> OutboundOrderSchema:
        order = OutboundOrder.objects.prefetch_related("warehouse_orders").get(
            code=code
        )
        cls._assert_order_editable(order)
        item_model = OutboundOrderItem.objects.get(
            order=order,
            index=item_index,
        )
        if item_model.is_returned or item_model.returned_items.exists():
            raise WarehouseItemBadRequestError(
                "Rows of returned goods cannot be removed."
            )
        if cls._get_assigned_warehouse_requirements(item_model).exists():
            raise WarehouseItemBadRequestError(
                "Assigned warehouse items prevent removing this order item."
            )

        with transaction.atomic():
            OutboundOrder.objects.select_for_update().get(pk=order.pk)
            affected_warehouse_orders = list(
                OutboundWarehouseOrder.objects.filter(
                    order_items__source_order_item=item_model,
                    state__in=cls._EDITABLE_WAREHOUSE_ORDER_STATES,
                ).distinct()
            )
            item_model.delete()
            compact_order_items(order.items.select_for_update())
            cls._cancel_emptied_warehouse_orders(affected_warehouse_orders, context)

        return cls.get_outbound_order(code)

    @staticmethod
    def _assert_origin_country_present(
        order: OutboundOrder, items: Iterable[OutboundOrderItem]
    ) -> None:
        """
        Customers flagged `requires_origin_country` need the origin country on every
        item of an order that is (about to be) handed over to the warehouse.
        """
        if not order.customer.requires_origin_country:
            return
        missing = sorted(i.index + 1 for i in items if not i.required_origin_country)
        if missing:
            rows = ", ".join(str(i) for i in missing)
            raise WarehouseItemBadRequestError(
                f"Origin country is required for item row(s): {rows}"
            )

    @classmethod
    def set_items_required_origin_country(
        cls, code: str, country: str | None, context: RequestContext
    ) -> OutboundOrderSchema:
        """Bulk: require the same origin country on every item of the order."""
        order = OutboundOrder.objects.prefetch_related("warehouse_orders").get(
            code=code
        )
        cls._assert_order_editable(order)
        with transaction.atomic():
            OutboundOrder.objects.select_for_update().get(pk=order.pk)
            items = list(order.items.filter(is_returned=False))
            now = timezone.now()
            for item in items:
                item.required_origin_country = country
                item.changed = now
            if order.state != OutboundOrderState.SUBMITTED:
                cls._assert_origin_country_present(order, items)
            OutboundOrderItem.objects.bulk_update(
                items, ["required_origin_country", "changed"]
            )
            for item in items:
                cls._sync_order_item_to_warehouse_orders(
                    order=order, order_item=item, context=context
                )
            audit_service.add_entry(
                order,
                action=AuditAction.UPDATE,
                user=context.user_id,
                reason=AuditMessages.ORDER_UPDATED.CS,
                changes={"required_origin_country": {"all_items": country}},
            )
        return cls.get_outbound_order(code)

    @classmethod
    def reorder_item(
        cls, code: str, item_index: int, new_index: int
    ) -> OutboundOrderSchema:
        order = OutboundOrder.objects.get(code=code)
        cls._assert_order_editable(order)
        with transaction.atomic():
            reorder_order_items(order.items.select_for_update(), item_index, new_index)

        return outbound_order_schema_with_pricing(order)

    @classmethod
    def transition_order(
        cls,
        code: str,
        context: RequestContext,
        action: str = "next",
        target_state: OutboundOrderState | None = None,
    ) -> OutboundOrderSchema:
        order = OutboundOrder.objects.get(code=code)
        old_state = OutboundOrderState(order.state)

        if target_state is None:
            if action == "cancel":
                new_state = OutboundOrderState.CANCELLED
                cls._cancel_warehouse_orders(order, context)
            elif action == "next":
                if old_state == OutboundOrderState.SUBMITTED:
                    if not order.items.exists():
                        raise WarehouseItemBadRequestError(
                            "Order must have at least one item before confirmation"
                        )
                    new_state = OutboundOrderState.PICKING
                elif old_state in (
                    OutboundOrderState.PICKING,
                    OutboundOrderState.PACKING,
                    OutboundOrderState.SHIPPING,
                ):
                    new_state = OutboundOrderState.SENT
                else:
                    raise WarehouseItemBadRequestError(
                        f"No next transition available from state '{old_state}'"
                    )
            else:
                raise WarehouseItemBadRequestError(
                    f"Unsupported transition action '{action}'"
                )
        else:
            new_state = target_state
            if new_state == OutboundOrderState.CANCELLED:
                cls._cancel_warehouse_orders(order, context)

        if new_state == OutboundOrderState.PICKING:
            cls._assert_origin_country_present(order, order.items.all())
        if new_state == OutboundOrderState.PICKING and old_state != new_state:
            customer_product_codes_service.assert_order_items_have_codes(order)

        print_warning: str | None = None
        with transaction.atomic():
            order.state = new_state

            if (
                new_state == OutboundOrderState.PICKING
                and not order.warehouse_orders.exists()
                and cls._has_physical_items(order)
            ):
                warehouse_order = cast(
                    OutboundWarehouseOrder,
                    create_warehouse_order(
                        WarehouseOrderKind.SALES_OUTBOUND,
                        context,
                        sales_order=order,
                    ),
                )
                cls._build_outbound_warehouse_order_items(
                    warehouse_order=warehouse_order  # type: ignore[arg-type]
                )
                print_warning = auto_print_service.print_issue_note_on_commit(
                    warehouse_order.code, context
                )

            if new_state in (
                OutboundOrderState.COMPLETED,
                OutboundOrderState.SENT,
                OutboundOrderState.INVOICED,
                OutboundOrderState.WAITING_FOR_PAYMENT,
                OutboundOrderState.COMPLETED_PAID,
            ):
                order.fulfilled_date = timezone.now()

            if new_state == OutboundOrderState.CANCELLED:
                order.cancelled_date = timezone.now()

            order.save()
            logger.info(
                f"Outbound order '{order.code}' transitioned: {old_state} -> {new_state}"
            )
            audit_service.add_entry(
                order,
                action=AuditAction.TRANSITION,
                user=context.user_id,
                reason=AuditMessages.OUTBOUND_ORDER_STATE_CHANGED.CS.format(
                    old_state=old_state, new_state=new_state
                ),
                changes={"state": {"old": old_state, "new": new_state}},
            )

        result = outbound_order_schema_with_pricing(order)
        result.print_warning = print_warning
        return result

    @classmethod
    def create_quick_order(
        cls, customer_code: str, context: RequestContext
    ) -> QuickOrderSchema:
        """
        Quick sell: create + confirm the OP and create its (empty) V in one transaction.
        No confirmation is sent and no issue note is printed.
        """
        customer = Customer.objects.get(code=customer_code)
        with transaction.atomic():
            created = cls.update_or_create_outgoing(
                OutboundOrderCreateOrUpdateSchema(
                    customer_code=customer.code,
                    customer_name=customer.name,
                    requested_delivery_date=timezone.now(),
                ),
                context,
            )
            order = OutboundOrder.objects.get(code=created.code)
            order.is_quick = True
            order.save(update_fields=["is_quick", "changed"])
            shipping_service.apply_quick_sell_shipping(order, context)
            # target_state skips the "at least one item" check of a regular confirm
            cls.transition_order(
                order.code, context, target_state=OutboundOrderState.PICKING
            )
            warehouse_order = create_warehouse_order(
                WarehouseOrderKind.SALES_OUTBOUND, context, sales_order=order
            )
        return QuickOrderSchema(
            order_code=order.code, warehouse_order_code=warehouse_order.code
        )

    @classmethod
    def close_quick_order(
        cls, code: str, context: RequestContext
    ) -> OutboundOrderSchema:
        """
        Finish a quick sell: an empty one is cancelled, otherwise the V is completed
        (the OP follows to SENT). Refused while rows are left unpicked.
        """
        from apps.warehouse.core.services.warehouse import warehouse_service

        with transaction.atomic():
            order = OutboundOrder.objects.select_for_update().get(code=code)
            if not order.is_quick:
                raise QuickSellError(f"Objednávka {code} není rychlý prodej.")
            if order.state != OutboundOrderState.PICKING:
                raise QuickSellError(f"Rychlý prodej {code} je již uzavřen.")

            open_orders = list(
                order.warehouse_orders.filter(
                    state__in=cls._EDITABLE_WAREHOUSE_ORDER_STATES
                )
            )
            rows = OutboundWarehouseOrderItem.objects.filter(
                warehouse_order__in=open_orders
            )
            if not rows.exists():
                return cls.transition_order(code, context, action="cancel")
            if rows.filter(warehouse_item__isnull=True).exists():
                raise QuickSellError(
                    "Rychlý prodej nelze uzavřít, některé položky nejsou vyskladněné."
                )
            for warehouse_order in open_orders:
                warehouse_service.complete_quick_warehouse_order(
                    warehouse_order, context
                )
            # the customer takes the goods right away: the delivery note follows
            # without a prompt (after the commit, a failure never undoes the close)
            transaction.on_commit(
                lambda: gate_email_service.auto_send(
                    EmailGate.DELIVERY_NOTE,
                    code,
                    context,
                    also_audit=open_orders,
                )
            )
        return cls.get_outbound_order(code)

    @classmethod
    def duplicate_outbound_order(
        cls, source_code: str, context: RequestContext
    ) -> OutboundOrderSchema:
        source = OutboundOrder.objects.prefetch_related(
            "items__stock_product",
            "items__desired_package_type",
            "items__desired_batch",
        ).get(code=source_code)
        new_code = cls.generate_next_outgoing_order_code()

        with transaction.atomic():
            new_order = OutboundOrder.objects.create(
                code=new_code,
                external_code=source.external_code,
                description=source.description,
                note=source.note,
                currency=source.currency,
                document_currency=source.document_currency,
                exchange_rate=source.exchange_rate,
                customer=source.customer,
                contact=source.contact,
                supplier=source.supplier,
                requested_delivery_date=source.requested_delivery_date,
                state=OutboundOrderState.SUBMITTED,
            )
            # goods taken back are not part of what the customer orders
            for index, item in enumerate(
                source.items.filter(is_returned=False).order_by("index")
            ):
                OutboundOrderItem.objects.create(
                    order=new_order,
                    stock_product=item.stock_product,
                    amount=item.amount,
                    unit_price=item.unit_price,
                    total_price=item.total_price,
                    document_unit_price=item.document_unit_price,
                    document_total_price=item.document_total_price,
                    index=index,
                    desired_package_type=item.desired_package_type,
                    desired_batch=item.desired_batch,
                    note=item.note,
                    required_origin_country=item.required_origin_country,
                )
            audit_service.add_entry(
                new_order,
                action=AuditAction.CREATE,
                user=context.user_id,
                reason=AuditMessages.ORDER_CREATED.CS,
                changes={"duplicated_from": source_code},
            )

        return outbound_order_schema_with_pricing(new_order)

    @classmethod
    def store_invoice(
        cls,
        order_code: str,
        params: InvoiceStoreSchema,
        context: RequestContext,
        invoice_file: UploadedFile | None = None,
    ) -> OutboundOrderSchema:
        order = (
            OutboundOrder.objects.select_related("invoice")
            .prefetch_related("warehouse_orders")
            .get(code=order_code)
        )
        previous_invoice_code = order.invoice.code if order.invoice else None

        if not has_completed_warehouse_order(order):
            raise WarehouseItemBadRequestError(
                f"Outbound order '{order.code}' must have completed warehouse order before invoicing."
            )

        customer = cls._get_customer_or_none(params.customer_code)
        supplier = cls._get_customer_or_none(params.supplier_code)
        payment_method = InvoicePaymentMethod.resolve(params.payment_method_name)

        from apps.warehouse.core.services.invoices import invoice_service

        with transaction.atomic():
            is_new_invoice = order.invoice is None
            if order.invoice:
                invoice = order.invoice
                audit_before = invoice_service.tracked_values(invoice)
            else:
                invoice = Invoice()
                audit_before = None

            invoice.customer = customer
            invoice.supplier = supplier
            invoice.code = params.code
            invoice.issued_date = params.issued_date
            invoice.due_date = params.due_date
            invoice.payment_method = payment_method
            invoice.external_code = params.external_code
            invoice.taxable_supply_date = params.taxable_supply_date
            invoice.paid_date = params.paid_date
            # PUT semantics: what is not sent falls back to the default
            invoice.currency = params.currency or order.document_currency
            invoice.note = params.note

            if invoice_file is not None:
                if invoice.pk and invoice.document:
                    invoice.document.delete(save=False)
                invoice.document = invoice_file

            invoice.save()

            if (order.invoice.pk if order.invoice else None) != invoice.pk:
                order.invoice = invoice
                order.save(update_fields=["invoice", "changed"])

            if is_new_invoice:
                invoice_service.snapshot_items(invoice, [order])
            invoice_service.log_invoice_stored(invoice, audit_before, context)

            audit_service.add_entry(
                order,
                user=context.user_id,
                action=AuditAction.UPDATE,
                reason=AuditMessages.INVOICE_STORED_FOR_OUTBOUND_ORDER.CS.format(
                    invoice_code=invoice.code
                ),
                changes={
                    "invoice": {
                        "old": previous_invoice_code,
                        "new": invoice.code,
                    }
                },
            )

            cls.sync_state_from_invoice(order, context)

        order.refresh_from_db()
        return outbound_order_schema_with_pricing(order)


outbound_orders_service = OutboundOrdersService()
