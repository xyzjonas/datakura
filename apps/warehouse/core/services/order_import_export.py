"""
Single-order JSON export / import for OP (`OutboundOrder`), N (`OutboundCalculation`)
and OV (`InboundOrder`).

The file only carries the document itself (header + items); related objects are
referenced by natural keys. Runtime data (invoice, warehouse orders, transitions,
returns, certification/batch of OV items, calculation -> order link, attachments)
is neither exported nor imported. An import always creates ONE new order with the
next sequential code and the creation-default state, all-or-nothing.
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from pydantic import BaseModel, ValidationError

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.schemas.order_import_export import (
    FORMAT_VERSION,
    ExportedContactSchema,
    ExportedInboundItemSchema,
    ExportedInboundOrderSchema,
    ExportedOutboundDocumentSchema,
    ExportedOutboundItemSchema,
    Kind,
)
from apps.warehouse.core.schemas.orders import (
    InboundOrderSchema,
    OutboundCalculationSchema,
    OutboundOrderSchema,
)
from apps.warehouse.core.services import audit_service
from apps.warehouse.core.services.orders import inbound_orders_service
from apps.warehouse.core.services.outbound_calculations import (
    outbound_calculations_service,
)
from apps.warehouse.core.services.outbound_orders import outbound_orders_service
from apps.warehouse.core.transformation import inbound_order_orm_to_schema
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.barcode import Barcode
from apps.warehouse.models.customer import ContactPerson, Customer
from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderItem,
    InboundOrderState,
    OutboundCalculation,
    OutboundCalculationItem,
    OutboundOrder,
    OutboundOrderItem,
    OutboundOrderState,
)
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.warehouse import Batch

MAX_IMPORT_FILE_SIZE = 5 * 1024 * 1024


@dataclass
class _References:
    """Collects every natural key of a file, resolves them in bulk, reports misses."""

    products: set[str] = field(default_factory=set)
    customers: set[str] = field(default_factory=set)
    package_types: set[str] = field(default_factory=set)
    batches: set[str] = field(default_factory=set)
    contact: ExportedContactSchema | None = None
    contact_customer: str | None = None

    product_map: dict[str, StockProduct] = field(default_factory=dict)
    customer_map: dict[str, Customer] = field(default_factory=dict)
    package_type_map: dict[str, PackageType] = field(default_factory=dict)
    batch_map: dict[str, Batch] = field(default_factory=dict)
    contact_obj: ContactPerson | None = None

    def resolve(self) -> None:
        missing: dict[str, list[str]] = {}

        self.product_map = {
            p.code: p for p in StockProduct.objects.filter(code__in=self.products)
        }
        self.customer_map = {
            c.code: c for c in Customer.objects.filter(code__in=self.customers)
        }
        self.package_type_map = {
            p.name: p for p in PackageType.objects.filter(name__in=self.package_types)
        }
        for barcode in Barcode.objects.select_related("content_type").filter(
            code__in=self.batches
        ):
            if barcode.content_type.model_class() is Batch:
                self.batch_map[barcode.code] = barcode.content_object  # type: ignore[assignment]

        for label, wanted, found in (
            ("product", self.products, self.product_map),
            ("customer", self.customers, self.customer_map),
            ("package type", self.package_types, self.package_type_map),
            ("batch", self.batches, self.batch_map),
        ):
            absent = sorted(wanted - found.keys())
            if absent:
                missing[label] = absent

        if self.contact is not None and self.contact_customer in self.customer_map:
            # ambiguous duplicates: the first match wins
            self.contact_obj = (
                ContactPerson.objects.filter(
                    customer=self.customer_map[self.contact_customer],
                    first_name=self.contact.first_name,
                    last_name=self.contact.last_name,
                    is_deleted=False,
                )
                .order_by("pk")
                .first()
            )
            if self.contact_obj is None:
                missing["contact"] = [
                    f"{self.contact_customer}: "
                    f"{self.contact.first_name} {self.contact.last_name}"
                ]

        if missing:
            listing = "; ".join(f"{k}: {', '.join(v)}" for k, v in missing.items())
            raise WarehouseItemBadRequestError(
                f"Import failed, referenced objects do not exist - {listing}"
            )


def _bad_request(message: str) -> WarehouseItemBadRequestError:
    return WarehouseItemBadRequestError(message)


def _error_location(error: Any) -> str:
    return ".".join(str(part) for part in error["loc"])


class OrderImportExportService:
    # --- export --- #

    @staticmethod
    def _batch_code(batch: Batch | None) -> str | None:
        barcode = batch.get_primary_barcode() if batch else None
        return barcode.code if barcode else None

    @classmethod
    def _outbound_items(cls, items: Iterable) -> list[ExportedOutboundItemSchema]:
        return [
            ExportedOutboundItemSchema(
                product_code=item.stock_product.code,
                amount=item.amount,
                unit_price=item.unit_price,
                total_price=item.total_price,
                document_unit_price=item.document_unit_price,
                document_total_price=item.document_total_price,
                package_type=(
                    item.desired_package_type.name
                    if item.desired_package_type
                    else None
                ),
                batch_code=cls._batch_code(item.desired_batch),
                note=item.note,
                required_origin_country=item.required_origin_country,
            )
            for item in items
        ]

    @classmethod
    def _outbound_document(
        cls, kind: Kind, document: OutboundOrder | OutboundCalculation, items: Iterable
    ) -> ExportedOutboundDocumentSchema:
        return ExportedOutboundDocumentSchema(
            kind=kind,  # type: ignore[arg-type]
            external_code=document.external_code,
            description=document.description,
            note=document.note,
            currency=document.currency,
            document_currency=document.document_currency,
            exchange_rate=document.exchange_rate,
            customer_code=document.customer.code,
            supplier_code=document.supplier.code,
            contact=(
                ExportedContactSchema(
                    first_name=document.contact.first_name,
                    last_name=document.contact.last_name,
                )
                if document.contact
                else None
            ),
            requested_delivery_date=document.requested_delivery_date,
            items=cls._outbound_items(items),
        )

    @classmethod
    def _build_outbound_order(cls, code: str) -> ExportedOutboundDocumentSchema:
        order = OutboundOrder.objects.select_related(
            "customer", "supplier", "contact"
        ).get(code=code)
        # goods taken back are not part of what the customer orders
        items = (
            order.items.filter(is_returned=False)
            .select_related("stock_product", "desired_package_type", "desired_batch")
            .order_by("index")
        )
        return cls._outbound_document("outbound_order", order, items)

    @classmethod
    def _build_outbound_calculation(cls, code: str) -> ExportedOutboundDocumentSchema:
        calculation = (
            OutboundCalculation.objects.active()
            .select_related("customer", "supplier", "contact")
            .get(code=code)
        )
        items = calculation.items.select_related(
            "stock_product", "desired_package_type", "desired_batch"
        ).order_by("index")
        return cls._outbound_document("outbound_calculation", calculation, items)

    @classmethod
    def _build_inbound_order(cls, code: str) -> ExportedInboundOrderSchema:
        order = InboundOrder.objects.select_related("customer", "supplier").get(
            code=code
        )
        return ExportedInboundOrderSchema(
            external_code=order.external_code,
            description=order.description,
            note=order.note,
            currency=order.currency,
            customer_code=order.customer.code,
            supplier_code=order.supplier.code,
            requested_delivery_date=order.requested_delivery_date,
            items=[
                ExportedInboundItemSchema(
                    product_code=item.stock_product.code,
                    amount=item.amount,
                    unit_price=item.unit_price,
                    total_price=item.total_price,
                    requires_certification=item.requires_certification,
                    origin_country=item.origin_country,
                )
                for item in order.items.select_related("stock_product").order_by(
                    "index"
                )
            ],
        )

    @classmethod
    def export_outbound_order(cls, code: str) -> bytes:
        return cls._build_outbound_order(code).model_dump_json(indent=2).encode()

    @classmethod
    def export_outbound_calculation(cls, code: str) -> bytes:
        return cls._build_outbound_calculation(code).model_dump_json(indent=2).encode()

    @classmethod
    def export_inbound_order(cls, code: str) -> bytes:
        return cls._build_inbound_order(code).model_dump_json(indent=2).encode()

    # --- import --- #

    @staticmethod
    def _parse(content: bytes, expected_kind: Kind) -> dict[str, Any]:
        if len(content) > MAX_IMPORT_FILE_SIZE:
            raise _bad_request("Import file is too large (max 5 MB).")
        try:
            data = json.loads(content)
        except (UnicodeDecodeError, ValueError) as e:
            raise _bad_request("Import file is not a valid JSON.") from e
        if not isinstance(data, dict):
            raise _bad_request("Import file is not a valid order export.")
        if data.get("format_version") != FORMAT_VERSION:
            raise _bad_request(
                f"Unsupported format version '{data.get('format_version')}' "
                f"(supported: {FORMAT_VERSION})."
            )
        if data.get("kind") != expected_kind:
            raise _bad_request(
                f"Wrong order kind '{data.get('kind')}', expected '{expected_kind}'."
            )
        return data

    @staticmethod
    def _validate(model: type[BaseModel], data: dict[str, Any]) -> Any:
        try:
            return model.model_validate(data)
        except ValidationError as e:
            details = "; ".join(
                f"{_error_location(err)}: {err['msg']}" for err in e.errors()
            )
            raise _bad_request(f"Invalid import file - {details}") from e

    @classmethod
    def _outbound_references(
        cls, parsed: ExportedOutboundDocumentSchema
    ) -> _References:
        refs = _References(
            products={i.product_code for i in parsed.items},
            customers={parsed.customer_code, parsed.supplier_code},
            package_types={i.package_type for i in parsed.items if i.package_type},
            batches={i.batch_code for i in parsed.items if i.batch_code},
            contact=parsed.contact,
            contact_customer=parsed.customer_code,
        )
        refs.resolve()
        return refs

    @classmethod
    def _import_outbound_document(
        cls, content: bytes, kind: Kind, context: RequestContext
    ) -> OutboundOrder | OutboundCalculation:
        parsed: ExportedOutboundDocumentSchema = cls._validate(
            ExportedOutboundDocumentSchema, cls._parse(content, kind)
        )
        refs = cls._outbound_references(parsed)
        header: dict[str, Any] = dict(
            external_code=parsed.external_code,
            description=parsed.description,
            note=parsed.note,
            currency=parsed.currency,
            document_currency=parsed.document_currency,
            exchange_rate=parsed.exchange_rate,
            customer=refs.customer_map[parsed.customer_code],
            supplier=refs.customer_map[parsed.supplier_code],
            contact=refs.contact_obj,
            requested_delivery_date=parsed.requested_delivery_date,
        )

        def item_fields(index: int, item: ExportedOutboundItemSchema) -> dict[str, Any]:
            return dict(
                stock_product=refs.product_map[item.product_code],
                amount=item.amount,
                unit_price=item.unit_price,
                total_price=item.total_price,
                document_unit_price=item.document_unit_price,
                document_total_price=item.document_total_price,
                index=index,
                desired_package_type=(
                    refs.package_type_map[item.package_type]
                    if item.package_type
                    else None
                ),
                desired_batch=(
                    refs.batch_map[item.batch_code] if item.batch_code else None
                ),
                note=item.note,
                required_origin_country=item.required_origin_country,
            )

        with transaction.atomic():
            document: OutboundOrder | OutboundCalculation
            if kind == "outbound_order":
                document = OutboundOrder.objects.create(
                    code=outbound_orders_service.generate_next_outgoing_order_code(),
                    state=OutboundOrderState.SUBMITTED,
                    **header,
                )
                OutboundOrderItem.objects.bulk_create(
                    OutboundOrderItem(order=document, **item_fields(i, item))
                    for i, item in enumerate(parsed.items)
                )
                reason = AuditMessages.ORDER_CREATED.CS
            else:
                document = OutboundCalculation.objects.create(
                    code=outbound_calculations_service.generate_next_calculation_code(),
                    **header,
                )
                OutboundCalculationItem.objects.bulk_create(
                    OutboundCalculationItem(
                        calculation=document, **item_fields(i, item)
                    )
                    for i, item in enumerate(parsed.items)
                )
                reason = AuditMessages.CALCULATION_CREATED.CS
            audit_service.add_entry(
                document,
                action=AuditAction.CREATE,
                user=context.user_id,
                reason=reason,
                changes={"imported": True},
            )
        return document

    @classmethod
    def import_outbound_order(
        cls, content: bytes, context: RequestContext
    ) -> OutboundOrderSchema:
        document = cls._import_outbound_document(content, "outbound_order", context)
        return outbound_orders_service.get_outbound_order(document.code)

    @classmethod
    def import_outbound_calculation(
        cls, content: bytes, context: RequestContext
    ) -> OutboundCalculationSchema:
        document = cls._import_outbound_document(
            content, "outbound_calculation", context
        )
        return outbound_calculations_service.get_calculation(document.code)

    @classmethod
    def import_inbound_order(
        cls, content: bytes, context: RequestContext
    ) -> InboundOrderSchema:
        parsed: ExportedInboundOrderSchema = cls._validate(
            ExportedInboundOrderSchema, cls._parse(content, "inbound_order")
        )
        refs = _References(
            products={i.product_code for i in parsed.items},
            customers={parsed.customer_code, parsed.supplier_code},
        )
        refs.resolve()

        with transaction.atomic():
            order = InboundOrder.objects.create(
                code=inbound_orders_service.generate_next_incoming_order_code(),
                external_code=parsed.external_code,
                description=parsed.description,
                note=parsed.note,
                currency=parsed.currency,
                customer=refs.customer_map[parsed.customer_code],
                supplier=refs.customer_map[parsed.supplier_code],
                requested_delivery_date=parsed.requested_delivery_date,
                state=InboundOrderState.DRAFT,
            )
            InboundOrderItem.objects.bulk_create(
                InboundOrderItem(
                    order=order,
                    stock_product=refs.product_map[item.product_code],
                    amount=item.amount,
                    unit_price=item.unit_price,
                    total_price=item.total_price,
                    index=index,
                    requires_certification=item.requires_certification,
                    origin_country=item.origin_country,
                )
                for index, item in enumerate(parsed.items)
            )
            audit_service.add_entry(
                order,
                action=AuditAction.CREATE,
                user=context.user_id,
                reason=AuditMessages.NEW_INBOUND_ORDER_CREATED.CS,
                changes={"imported": True},
            )
        return inbound_order_orm_to_schema(order)


order_import_export_service = OrderImportExportService()
