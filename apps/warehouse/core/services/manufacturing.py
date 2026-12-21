from calendar import monthrange
from datetime import datetime
from decimal import Decimal
from typing import cast

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import (
    WarehouseItemBadRequestError,
    WarehouseOrderNotEditableError,
)
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.manufacturing import (
    ManufacturingInspectionDataSchema,
    ManufacturingInspectionSchema,
    ManufacturingOrderCreateOrUpdateSchema,
    ManufacturingOrderItemCreateSchema,
    ManufacturingOrderItemSchema,
    ManufacturingOrderSchema,
)
from apps.warehouse.core.services.manufacturing_profit import price_editable
from apps.warehouse.core.services import audit_service
from apps.warehouse.core.services.printing.auto_print import auto_print_service
from apps.warehouse.core.services.outbound_common import (
    get_desired_batch_or_none,
    get_desired_package_or_none,
    validate_desired_packaging,
)
from apps.warehouse.core.services.code_sequence import (
    generate_next_sequential_code,
)
from apps.warehouse.core.services.warehouse_order_factory import (
    WarehouseOrderKind,
    create_warehouse_order,
)
from apps.warehouse.core.transformation import (
    manufacturing_order_item_orm_to_schema,
    inspection_status,
    manufacturing_order_orm_to_schema,
)
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.manufacturing import (
    ManufacturingOrder,
    ManufacturingOrderItem,
    ManufacturingOrderItemInspection,
    ManufacturingOrderState,
)
from apps.warehouse.models.orders import OutboundOrder
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.warehouse import (
    InboundWarehouseOrder,
    OutboundWarehouseOrder,
    OutboundWarehouseOrderItem,
)


def _get_end_of_month(date: datetime) -> datetime:
    last_day = monthrange(date.year, date.month)[1]
    return date.replace(day=last_day)


def _get_month_range(date: datetime) -> tuple[datetime, datetime]:
    last_day = _get_end_of_month(date)
    return date.replace(day=1, hour=0, minute=0, second=0, microsecond=0), last_day


class ManufacturingOrdersService:
    @staticmethod
    def generate_next_code() -> str:
        return generate_next_sequential_code(
            queryset=ManufacturingOrder.objects.all(), prefix="PV"
        )

    @staticmethod
    def get_manufacturing_orders(
        search_term: str | None = None,
        state: str | None = None,
        outbound_order_code: str | None = None,
        include_all: bool = False,
    ) -> QuerySet[ManufacturingOrder]:
        """Completed / cancelled orders only with `include_all`, a search or a state filter."""
        qs = ManufacturingOrder.objects.select_related(
            "customer", "outbound_order__customer"
        )
        if not (include_all or search_term or state):
            qs = qs.exclude(
                state__in=[
                    ManufacturingOrderState.CANCELLED,
                    ManufacturingOrderState.COMPLETED,
                ]
            )
        if search_term:
            qs = qs.filter(code__icontains=search_term)
        if outbound_order_code:
            qs = qs.filter(outbound_order__code=outbound_order_code)
        if state:
            state_map = {
                "draft": ManufacturingOrderState.DRAFT,
                "confirmed": ManufacturingOrderState.CONFIRMED,
                "in_progress": ManufacturingOrderState.IN_PROGRESS,
                "completed": ManufacturingOrderState.COMPLETED,
                "cancelled": ManufacturingOrderState.CANCELLED,
            }
            if state in state_map:
                qs = qs.filter(state=state_map[state])
        return qs

    @staticmethod
    def _is_editable(order: ManufacturingOrder) -> bool:
        return order.state == ManufacturingOrderState.DRAFT

    @classmethod
    def _ensure_editable(cls, order: ManufacturingOrder) -> None:
        if not cls._is_editable(order):
            raise WarehouseOrderNotEditableError(
                f"Manufacturing order '{order.code}' is not editable in state '{ManufacturingOrderState(order.state)}'."
            )

    @staticmethod
    def _resolve_outbound_order(code: str | None) -> OutboundOrder | None:
        """Empty / None = no customer order. Unknown code raises (404)."""
        if not code:
            return None
        return OutboundOrder.objects.get(code=code)

    @classmethod
    def set_outbound_order(
        cls,
        code: str,
        outbound_order_code: str | None,
        context: RequestContext,
    ) -> ManufacturingOrderSchema:
        """
        Attach / change / detach the customer order (OP). Pure metadata, so it is
        allowed in every state except CANCELLED.
        """
        order = ManufacturingOrder.objects.select_related("outbound_order").get(
            code=code
        )
        if order.state == ManufacturingOrderState.CANCELLED:
            raise WarehouseOrderNotEditableError(
                f"Manufacturing order '{order.code}' is cancelled."
            )
        new = cls._resolve_outbound_order(outbound_order_code)
        old_code = order.outbound_order.code if order.outbound_order else None
        new_code = new.code if new else None
        if old_code != new_code:
            with transaction.atomic():
                order.outbound_order = new
                order.save(update_fields=["outbound_order", "changed"])
                audit_service.add_entry(
                    order,
                    action=AuditAction.UPDATE,
                    user=context.user_id,
                    reason=AuditMessages.MANUFACTURING_ORDER_OUTBOUND_ORDER_CHANGED.CS.format(
                        old_code=old_code or "-", new_code=new_code or "-"
                    ),
                )
        return manufacturing_order_orm_to_schema(order)

    @classmethod
    def create_or_update(
        cls,
        params: ManufacturingOrderCreateOrUpdateSchema,
        context: RequestContext,
        code: str | None = None,
    ) -> ManufacturingOrderSchema:
        if code is None:
            code = cls.generate_next_code()

        existing = ManufacturingOrder.objects.filter(code=code).first()
        if existing:
            cls._ensure_editable(existing)

        # Both parties are NOT NULL: when a code is omitted keep the current value
        # (model default - the ghost customer - on create).
        parties: dict[str, Customer] = {}
        if params.customer_code:
            parties["customer"] = Customer.objects.get(code=params.customer_code)
        if params.supplier_code:
            parties["supplier"] = Customer.objects.get(code=params.supplier_code)

        outbound_order = cls._resolve_outbound_order(params.outbound_order_code)

        with transaction.atomic():
            order, created = ManufacturingOrder.objects.update_or_create(
                code=code,
                defaults=dict(
                    outbound_order=outbound_order,
                    description=params.description,
                    note=params.note,
                    is_external=params.is_external,
                    **parties,
                ),
            )
            if created:
                audit_service.add_entry(
                    order,
                    action=AuditAction.CREATE,
                    user=context.user_id,
                    reason=AuditMessages.NEW_MANUFACTURING_ORDER_CREATED.CS,
                )
            else:
                audit_service.add_entry(
                    order,
                    action=AuditAction.UPDATE,
                    user=context.user_id,
                    reason=AuditMessages.MANUFACTURING_ORDER_UPDATED.CS,
                )

        return manufacturing_order_orm_to_schema(order)

    @staticmethod
    def _out_unit_price(item: ManufacturingOrderItemCreateSchema) -> Decimal | None:
        return (
            Decimal(str(item.out_unit_price))
            if item.out_unit_price is not None
            else None
        )

    @classmethod
    def add_item(
        cls,
        code: str,
        item: ManufacturingOrderItemCreateSchema,
        context: RequestContext,
    ) -> ManufacturingOrderItemSchema:
        order = ManufacturingOrder.objects.get(code=code)
        cls._ensure_editable(order)

        in_product = StockProduct.objects.get(code=item.in_product_code)
        out_product = StockProduct.objects.get(code=item.out_product_code)
        in_amount = Decimal(str(item.in_amount))
        desired_package_type = get_desired_package_or_none(
            item.desired_package_type_name
        )
        desired_batch = get_desired_batch_or_none(item.desired_batch_code)
        validate_desired_packaging(
            stock_product=in_product,
            amount=in_amount,
            desired_package_type=desired_package_type,
        )

        with transaction.atomic():
            next_index = order.items.count()
            item_model = ManufacturingOrderItem.objects.create(
                order=order,
                in_product=in_product,
                in_amount=in_amount,
                out_product=out_product,
                out_amount=Decimal(str(item.out_amount)),
                index=item.index if item.index is not None else next_index,
                desired_package_type=desired_package_type,
                desired_batch=desired_batch,
                required_origin_country=item.required_origin_country,
                part_number=item.part_number,
                material=item.material,
                surface=item.surface,
                tested_amount=item.tested_amount,
                series_amount=item.series_amount,
                order_number=item.order_number,
                out_unit_price=cls._out_unit_price(item),
            )

        return manufacturing_order_item_orm_to_schema(item_model)

    @classmethod
    def update_item(
        cls,
        code: str,
        item_id: int,
        item: ManufacturingOrderItemCreateSchema,
        context: RequestContext,
    ) -> ManufacturingOrderItemSchema:
        order = ManufacturingOrder.objects.get(code=code)
        cls._ensure_editable(order)

        in_product = StockProduct.objects.get(code=item.in_product_code)
        out_product = StockProduct.objects.get(code=item.out_product_code)
        in_amount = Decimal(str(item.in_amount))
        desired_package_type = get_desired_package_or_none(
            item.desired_package_type_name
        )
        desired_batch = get_desired_batch_or_none(item.desired_batch_code)
        validate_desired_packaging(
            stock_product=in_product,
            amount=in_amount,
            desired_package_type=desired_package_type,
        )

        with transaction.atomic():
            item_model = ManufacturingOrderItem.objects.get(pk=item_id, order=order)
            item_model.in_product = in_product
            item_model.in_amount = in_amount
            item_model.desired_package_type = desired_package_type
            item_model.desired_batch = desired_batch
            item_model.required_origin_country = item.required_origin_country
            item_model.part_number = item.part_number
            item_model.material = item.material
            item_model.surface = item.surface
            item_model.tested_amount = item.tested_amount
            item_model.series_amount = item.series_amount
            item_model.order_number = item.order_number
            item_model.out_unit_price = cls._out_unit_price(item)
            item_model.out_product = out_product
            item_model.out_amount = Decimal(str(item.out_amount))
            if item.index is not None:
                item_model.index = item.index
            item_model.save()

        return manufacturing_order_item_orm_to_schema(item_model)

    @classmethod
    def remove_item(cls, code: str, item_id: int, context: RequestContext) -> bool:
        order = ManufacturingOrder.objects.get(code=code)
        cls._ensure_editable(order)
        with transaction.atomic():
            ManufacturingOrderItem.objects.filter(pk=item_id, order=order).delete()
        return True

    @classmethod
    def set_item_price(
        cls, code: str, item_id: int, added_price: Decimal, context: RequestContext
    ) -> ManufacturingOrderItemSchema:
        """Set the contractor surcharge (total, CZK) of a row of an external order."""
        with transaction.atomic():
            item = cls._get_item(code, item_id)
            order = item.order
            if not order.is_external:
                raise WarehouseItemBadRequestError(
                    f"Manufacturing order '{code}' is not external - it has no contractor price."
                )
            if not price_editable(order):
                raise WarehouseOrderNotEditableError(
                    f"Price of manufacturing order '{code}' can no longer be changed "
                    "(receipt confirmed or order cancelled)."
                )
            if added_price < 0:
                raise WarehouseItemBadRequestError("Price must not be negative.")
            item.added_price = added_price
            item.save(update_fields=["added_price", "changed"])
            audit_service.add_entry(
                order,
                action=AuditAction.UPDATE,
                user=context.user_id,
                reason=AuditMessages.MANUFACTURING_ITEM_PRICE_SET.CS.format(
                    item=item.index + 1, price=added_price
                ),
                changes={"added_price": str(added_price)},
            )
        return manufacturing_order_item_orm_to_schema(item)

    @staticmethod
    def _get_item(code: str, item_id: int) -> ManufacturingOrderItem:
        return ManufacturingOrderItem.objects.select_related("order").get(
            pk=item_id, order__code=code
        )

    @staticmethod
    def _inspection_to_schema(
        inspection: ManufacturingOrderItemInspection,
    ) -> ManufacturingInspectionDataSchema:
        return ManufacturingInspectionDataSchema(
            columns=inspection.columns,
            rows=[
                [None if cell is None else str(cell) for cell in row]
                for row in inspection.rows
            ],
            status=inspection_status(inspection.rows),
        )

    @classmethod
    def get_inspection(
        cls, code: str, item_id: int
    ) -> ManufacturingInspectionDataSchema | None:
        item = cls._get_item(code, item_id)
        inspection = ManufacturingOrderItemInspection.objects.filter(item=item).first()
        return cls._inspection_to_schema(inspection) if inspection else None

    @classmethod
    def save_inspection(
        cls,
        code: str,
        item_id: int,
        table: ManufacturingInspectionSchema,
        context: RequestContext,
    ) -> ManufacturingInspectionDataSchema:
        """Create or replace the inspection table. Intentionally allowed in any order state."""
        item = cls._get_item(code, item_id)
        with transaction.atomic():
            created = not ManufacturingOrderItemInspection.objects.filter(
                item=item
            ).exists()
            inspection, _ = ManufacturingOrderItemInspection.objects.update_or_create(
                item=item,
                defaults={
                    "columns": table.columns,
                    "rows": table.rows,
                },
            )
            audit_service.add_entry(
                item.order,
                action=AuditAction.CREATE if created else AuditAction.UPDATE,
                user=context.user_id,
                reason=AuditMessages.MANUFACTURING_INSPECTION_SAVED.CS.format(
                    item=item.index + 1,
                    columns=len(table.columns),
                    rows=len(table.rows),
                    filled=sum(cell is not None for row in table.rows for cell in row),
                    total=len(table.columns) * len(table.rows),
                ),
            )
        return cls._inspection_to_schema(inspection)

    @classmethod
    def delete_inspection(
        cls, code: str, item_id: int, context: RequestContext
    ) -> bool:
        item = cls._get_item(code, item_id)
        with transaction.atomic():
            deleted, _ = ManufacturingOrderItemInspection.objects.filter(
                item=item
            ).delete()
            if deleted:
                audit_service.add_entry(
                    item.order,
                    action=AuditAction.DELETE,
                    user=context.user_id,
                    reason=AuditMessages.MANUFACTURING_INSPECTION_DELETED.CS.format(
                        item=item.index + 1
                    ),
                )
        return True

    @classmethod
    def transition_order(
        cls,
        code: str,
        context: RequestContext,
        action: str = "next",
        print_receipt: bool | None = None,
    ) -> ManufacturingOrderSchema:
        order = ManufacturingOrder.objects.get(code=code)
        old_state = ManufacturingOrderState(order.state)

        if action == "cancel":
            if old_state in (
                ManufacturingOrderState.COMPLETED,
                ManufacturingOrderState.CANCELLED,
            ):
                raise WarehouseItemBadRequestError(
                    f"Cannot cancel manufacturing order '{code}' in state '{old_state}'."
                )
            new_state = ManufacturingOrderState.CANCELLED
        elif action == "next":
            if old_state == ManufacturingOrderState.DRAFT:
                if not order.items.exists():
                    raise WarehouseItemBadRequestError(
                        "Manufacturing order must have at least one item before confirmation."
                    )
                new_state = ManufacturingOrderState.CONFIRMED
            elif old_state == ManufacturingOrderState.CONFIRMED:
                new_state = ManufacturingOrderState.IN_PROGRESS
            elif old_state == ManufacturingOrderState.IN_PROGRESS:
                new_state = ManufacturingOrderState.COMPLETED
            else:
                raise WarehouseItemBadRequestError(
                    f"No next transition from state '{old_state}'."
                )
        else:
            raise WarehouseItemBadRequestError(f"Unsupported action '{action}'.")

        print_warning: str | None = None
        with transaction.atomic():
            order.state = new_state

            if new_state == ManufacturingOrderState.CANCELLED:
                order.cancelled_date = timezone.now()
            if new_state == ManufacturingOrderState.COMPLETED:
                order.completed_date = timezone.now()

            order.save()

            logger.info(
                f"Manufacturing order '{code}' transitioned: {old_state} -> {new_state}"
            )
            audit_service.add_entry(
                order,
                action=AuditAction.TRANSITION,
                user=context.user_id,
                reason=AuditMessages.MANUFACTURING_ORDER_STATE_CHANGED.CS.format(
                    old_state=old_state, new_state=new_state
                ),
                changes={"state": {"old": str(old_state), "new": str(new_state)}},
            )

            # On confirmation: create outbound warehouse order to dispatch IN products
            if new_state == ManufacturingOrderState.CONFIRMED:
                cls._create_outbound_warehouse_order(order, context)

            # On in_progress: create inbound warehouse order for OUT products return
            if new_state == ManufacturingOrderState.IN_PROGRESS:
                receipt = cls._create_inbound_warehouse_order(order, context)
                print_warning = auto_print_service.print_goods_receipt_on_commit(
                    receipt.code, context, print_receipt
                )

        order.refresh_from_db()
        result = manufacturing_order_orm_to_schema(order)
        result.print_warning = print_warning
        return result

    @classmethod
    def _create_outbound_warehouse_order(
        cls, order: ManufacturingOrder, context: RequestContext
    ) -> OutboundWarehouseOrder:
        warehouse_order = cast(
            OutboundWarehouseOrder,
            create_warehouse_order(
                WarehouseOrderKind.MFG_OUTBOUND,
                context,
                manufacturing_order=order,
            ),
        )

        for index, item in enumerate(
            order.items.filter(in_product__type__non_physical=False)
            .select_related("desired_package_type", "desired_batch")
            .order_by("index", "created")
        ):
            OutboundWarehouseOrderItem.objects.create(
                warehouse_order=warehouse_order,
                source_manufacturing_item=item,
                stock_product=item.in_product,
                amount=item.in_amount,
                desired_package_type=item.desired_package_type,
                desired_batch=item.desired_batch,
                required_origin_country=item.required_origin_country,
                index=index,
            )
        audit_service.add_entry(
            order,
            action=AuditAction.UPDATE,
            user=context.user_id,
            reason=AuditMessages.MANUFACTURING_OUTBOUND_ORDER_CREATED.CS.format(
                code=warehouse_order.code
            ),
            changes={"outbound_warehouse_order": {"created": warehouse_order.code}},
        )
        return warehouse_order  # type: ignore[return-value]

    @classmethod
    def _create_inbound_warehouse_order(
        cls, order: ManufacturingOrder, context: RequestContext
    ) -> InboundWarehouseOrder:
        warehouse_order = create_warehouse_order(
            WarehouseOrderKind.MFG_INBOUND,
            context,
            manufacturing_order=order,
        )
        audit_service.add_entry(
            order,
            action=AuditAction.UPDATE,
            user=context.user_id,
            reason=AuditMessages.MANUFACTURING_INBOUND_ORDER_CREATED.CS.format(
                code=warehouse_order.code
            ),
            changes={"inbound_warehouse_order": {"created": warehouse_order.code}},
        )
        return warehouse_order  # type: ignore[return-value]


manufacturing_orders_service = ManufacturingOrdersService()
