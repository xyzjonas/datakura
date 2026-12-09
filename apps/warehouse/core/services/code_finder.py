"""One place to resolve a scanned / typed code into the entity (or entities) it denotes."""

from collections.abc import Callable

from apps.warehouse.core.schemas.code_finder import (
    CodeEntityType,
    CodeFinderResponse,
    CodeMatchSchema,
)
from apps.warehouse.core.services.warehouse_locations import (
    warehouse_location_service,
)
from apps.warehouse.models.barcode import Barcode
from apps.warehouse.models.customer import Customer
from apps.warehouse.models.manufacturing import ManufacturingOrder
from apps.warehouse.models.orders import (
    CreditNoteToCustomer,
    CreditNoteToSupplier,
    InboundOrder,
    Invoice,
    OutboundCalculation,
    OutboundOrder,
)
from apps.warehouse.models.product import StockProduct
from apps.warehouse.models.warehouse import (
    Batch,
    InboundWarehouseOrder,
    OutboundWarehouseOrder,
    WarehouseItem,
    WarehouseLocation,
)

MAX_CODE_LENGTH = 100


def _by_code(model, entity_type: CodeEntityType, **extra) -> Callable[[str], list]:
    """Case-insensitive exact match on the unique `code` of a model with a detail page."""

    def finder(code: str) -> list[CodeMatchSchema]:
        qs = model.objects.filter(code__iexact=code, **extra)
        return [
            CodeMatchSchema(
                entity_type=entity_type,
                identifier=obj.code,
                code=obj.code,
                title=getattr(obj, "name", None),
            )
            for obj in qs[:5]
        ]

    return finder


def _barcode_match(barcode: Barcode) -> CodeMatchSchema | None:
    model = barcode.content_type.model_class()
    if model is None:
        return None
    obj = model._default_manager.filter(pk=barcode.object_id).first()
    if obj is None:
        return None

    if isinstance(obj, WarehouseItem):
        product = obj.stock_product
        return CodeMatchSchema(
            entity_type=CodeEntityType.WAREHOUSE_ITEM,
            identifier=str(obj.pk),
            code=barcode.code,
            title=product.name,
            subtitle=obj.location.code if obj.location else None,
        )
    if isinstance(obj, StockProduct):
        return CodeMatchSchema(
            entity_type=CodeEntityType.PRODUCT,
            identifier=obj.code,
            code=obj.code,
            title=obj.name,
        )
    if isinstance(obj, Batch):
        return CodeMatchSchema(
            entity_type=CodeEntityType.BATCH,
            identifier=str(obj.pk),
            code=barcode.code,
            title=obj.description,
        )
    if isinstance(obj, WarehouseLocation):
        return CodeMatchSchema(
            entity_type=CodeEntityType.LOCATION,
            code=obj.code,
            title=obj.warehouse.name,
        )
    return None


def _location(code: str) -> list[CodeMatchSchema]:
    loc = warehouse_location_service.find(
        code, WarehouseLocation.objects.select_related("warehouse")
    )
    if loc is None:
        return []
    return [
        CodeMatchSchema(
            entity_type=CodeEntityType.LOCATION,
            code=loc.code,
            title=loc.warehouse.name,
        )
    ]


_CODE_FINDERS: list[Callable[[str], list[CodeMatchSchema]]] = [
    _by_code(StockProduct, CodeEntityType.PRODUCT),
    _by_code(Customer, CodeEntityType.CUSTOMER, is_deleted=False),
    _by_code(InboundOrder, CodeEntityType.INBOUND_ORDER),
    _by_code(OutboundOrder, CodeEntityType.OUTBOUND_ORDER),
    _by_code(
        OutboundCalculation, CodeEntityType.OUTBOUND_CALCULATION, is_deleted=False
    ),
    _by_code(Invoice, CodeEntityType.INVOICE),
    _by_code(CreditNoteToSupplier, CodeEntityType.CREDIT_NOTE_SUPPLIER),
    _by_code(CreditNoteToCustomer, CodeEntityType.CREDIT_NOTE_CUSTOMER),
    _by_code(ManufacturingOrder, CodeEntityType.MANUFACTURING_ORDER),
    _by_code(InboundWarehouseOrder, CodeEntityType.WAREHOUSE_INBOUND_ORDER),
    _by_code(OutboundWarehouseOrder, CodeEntityType.WAREHOUSE_OUTBOUND_ORDER),
    _location,
]


class CodeFinderService:
    @staticmethod
    def find(code: str) -> CodeFinderResponse:
        """
        Resolve a barcode / generic code to everything it may denote.

        Barcodes are exact (unique) and win over the generic entity codes; the latter
        are matched case-insensitively. An empty `matches` list means "unknown code".
        """
        code = code.strip()
        if not code or len(code) > MAX_CODE_LENGTH:
            return CodeFinderResponse(code=code, matches=[])

        barcode = (
            Barcode.objects.select_related("content_type").filter(code=code).first()
        )
        if barcode is not None:
            match = _barcode_match(barcode)
            if match is not None:
                return CodeFinderResponse(code=code, matches=[match])

        matches: list[CodeMatchSchema] = []
        for finder in _CODE_FINDERS:
            matches.extend(finder(code))
        return CodeFinderResponse(code=code, matches=matches)


code_finder_service = CodeFinderService()
