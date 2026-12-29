from __future__ import annotations

from typing import cast

from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from ninja import File, Router, Status
from ninja.files import UploadedFile
from ninja.pagination import paginate

from apps.warehouse.api.pagination import ProductTypePagination, StockProductPagination
from apps.warehouse.core.schemas.audit import GetAuditTimelineResponse
from apps.warehouse.core.schemas.type import (
    GetProductTypeResponse,
    ProductTypeCreateOrUpdateSchema,
    ProductTypeSchema,
)
from apps.warehouse.core.schemas.product import (
    CustomerPriceOverrideUpsertSchema,
    CustomerProductCodeUpdateSchema,
    CustomerProductCodeUpsertSchema,
    GetCustomerProductCodeResponse,
    GetCustomerProductCodesResponse,
    GetProductResponse,
    GetDiscountGroupResponse,
    GetDiscountGroupsResponse,
    GetSellingPriceLookupResponse,
    GetBarcodeGenerateResponse,
    ProductSchema,
    ProductCreateOrUpdateSchema,
    ProductBasePriceSchema,
    ProductCustomsWeightSchema,
    ProductDuplicateSchema,
    ProductBarcodeCreateSchema,
    ProductBarcodeUpdateSchema,
    BarcodeGenerateSchema,
    BarcodeGenerateResponseSchema,
    DiscountGroupCreateOrUpdateSchema,
    DynamicProductPriceCreateSchema,
    DynamicProductPriceUpdateSchema,
)
from apps.warehouse.core.schemas.product_spreadsheet import (
    ProductSpreadsheetJobStartedResponse,
    ProductSpreadsheetJobStatusResponse,
)
from apps.warehouse.core.schemas.product_base_price import (
    ProductBasePriceJobStartedResponse,
    ProductBasePriceJobStatusResponse,
    ProductBasePricePreviewResponse,
    ProductBasePriceRecalculationSchema,
)
from apps.warehouse.core.services import field_visibility
from apps.warehouse.core.services.product_base_price import product_base_price_service
from apps.warehouse.core.services.product_base_price_jobs import (
    ProductBasePriceJobService,
)
from apps.warehouse.core.services.product_spreadsheet import (
    XLSX_CONTENT_TYPE,
    ProductExportService,
)
from apps.warehouse.core.services.product_spreadsheet_jobs import (
    ProductSpreadsheetJobService,
)
from apps.warehouse.core.services.batches import batches_service
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.schemas.warehouse import (
    GetProductWarehouseInfoResponse,
    WarehouseExpandedSchema,
    GetProductWarehouseAvailabilityResponse,
    WarehouseLocationDetailSchema,
)
from apps.warehouse.core.services.warehouse import warehouse_service
from apps.warehouse.core.services.products import stock_product_service
from apps.warehouse.core.services.customer_codes import customer_product_codes_service
from apps.warehouse.core.services.barcode_generator import barcode_generator_service
from apps.warehouse.core.transformation import (
    customer_product_code_orm_to_schema,
    discount_group_orm_to_schema,
    get_product_by_code,
    product_type_orm_to_schema,
    warehouse_item_orm_to_schema,
    location_orm_to_schema,
)
from apps.warehouse.models.product import ProductType, StockProduct
from apps.warehouse.models.warehouse import WarehouseItem

routes = Router(tags=["product"])


@routes.get("/types", response={200: list[ProductTypeSchema]})
@paginate(ProductTypePagination)
def get_types(request: HttpRequest, search_term: str | None = None):
    qs = cast(QuerySet[ProductType], ProductType.objects.all())
    if search_term:
        search_term = search_term.lower()
        qs = qs.filter(name__icontains=search_term)

    return qs.all()


@routes.post("/types", response={200: GetProductTypeResponse})
def create_type(request: HttpRequest, body: ProductTypeCreateOrUpdateSchema):
    product_type = stock_product_service.create_type(body)
    return GetProductTypeResponse(data=product_type_orm_to_schema(product_type))


@routes.put("/types/{type_name}", response={200: GetProductTypeResponse})
def update_type(
    request: HttpRequest,
    type_name: str,
    body: ProductTypeCreateOrUpdateSchema,
):
    product_type = stock_product_service.update_type(type_name, body)
    return GetProductTypeResponse(data=product_type_orm_to_schema(product_type))


@routes.get("", response={200: list[ProductSchema]})
@paginate(StockProductPagination)
def get_products(
    request: HttpRequest,
    search_term: str | None = None,
    product_type: str | None = None,
    product_group: str | None = None,
    ordering: str | None = None,
):
    return stock_product_service.filtered(
        search_term, product_type, product_group, ordering
    )


@routes.get("/export", response={200: bytes})
def export_products(
    request: HttpRequest,
    search_term: str | None = None,
    product_type: str | None = None,
    product_group: str | None = None,
    ordering: str | None = None,
):
    """All products matching the list filters (not just one page) as an .xlsx file."""
    content = ProductExportService.build(
        stock_product_service.filtered(
            search_term, product_type, product_group, ordering
        )
    )
    response = HttpResponse(content, content_type=XLSX_CONTENT_TYPE)
    response["Content-Disposition"] = 'attachment; filename="products.xlsx"'
    return response


@routes.post("/import", response={202: ProductSpreadsheetJobStartedResponse})
def start_products_import(request: HttpRequest, file: UploadedFile = File(...)):
    """
    Queues the import of an .xlsx exported by `GET /export`: products are matched by
    code, updated or created, never deleted. Poll `GET /import/jobs/{job_id}`.
    """
    return Status(
        202,
        ProductSpreadsheetJobStartedResponse(
            data=ProductSpreadsheetJobService().start(file)
        ),
    )


@routes.get(
    "/import/jobs/{job_id}", response={200: ProductSpreadsheetJobStatusResponse}
)
def get_products_import_job(request: HttpRequest, job_id: str):
    return ProductSpreadsheetJobStatusResponse(
        data=ProductSpreadsheetJobService().get_status(job_id)
    )


@routes.post(
    "/base-price-recalculation/preview",
    response={200: ProductBasePricePreviewResponse},
)
def preview_base_price_recalculation(
    request: HttpRequest, body: ProductBasePriceRecalculationSchema
):
    return ProductBasePricePreviewResponse(
        data=product_base_price_service.preview(body)
    )


@routes.post(
    "/base-price-recalculation", response={202: ProductBasePriceJobStartedResponse}
)
def start_base_price_recalculation(
    request: HttpRequest, body: ProductBasePriceRecalculationSchema
):
    """
    Queues the recalculation of the base price (purchase price x coefficient) of all
    products matching the filters. Poll `GET /base-price-recalculation/jobs/{job_id}`.
    """
    return Status(
        202,
        ProductBasePriceJobStartedResponse(
            data=ProductBasePriceJobService().start(body)
        ),
    )


@routes.get(
    "/base-price-recalculation/jobs/{job_id}",
    response={200: ProductBasePriceJobStatusResponse},
)
def get_base_price_recalculation_job(request: HttpRequest, job_id: str):
    return ProductBasePriceJobStatusResponse(
        data=ProductBasePriceJobService().get_status(job_id)
    )


@routes.post("", response={200: GetProductResponse})
def create_product(request: HttpRequest, body: ProductCreateOrUpdateSchema):
    field_visibility.keep_cost_fields(request.user, body)
    return GetProductResponse(data=stock_product_service.create_product(body))


@routes.get("/{product_code}", response={200: GetProductResponse})
def get_product(request: HttpRequest, product_code: str):
    # user = authenticate(
    #     request, username=credentials.username, password=credentials.password
    # )
    return GetProductResponse(data=get_product_by_code(product_code))


@routes.get(
    "/{product_code}/selling-price", response={200: GetSellingPriceLookupResponse}
)
def get_product_selling_price(
    request: HttpRequest,
    product_code: str,
    customer_code: str | None = None,
):
    return GetSellingPriceLookupResponse(
        data=stock_product_service.get_selling_price_lookup(
            product_code=product_code,
            customer_code=customer_code,
        )
    )


@routes.post(
    "/{product_code}/selling-price/override",
    response={200: GetSellingPriceLookupResponse},
)
def upsert_product_customer_price_override(
    request: HttpRequest,
    product_code: str,
    body: CustomerPriceOverrideUpsertSchema,
):
    field_visibility.require_admin(request.user)
    return GetSellingPriceLookupResponse(
        data=stock_product_service.upsert_customer_price_override(product_code, body)
    )


@routes.put("/{product_code}", response={200: GetProductResponse})
def update_product(
    request: HttpRequest,
    product_code: str,
    body: ProductCreateOrUpdateSchema,
):
    field_visibility.keep_cost_fields(request.user, body, product_code)
    return GetProductResponse(
        data=stock_product_service.update_product(product_code, body)
    )


@routes.patch("/{product_code}/base-price", response={200: GetProductResponse})
def update_product_base_price(
    request: HttpRequest,
    product_code: str,
    body: ProductBasePriceSchema,
):
    return GetProductResponse(
        data=stock_product_service.update_base_price(product_code, body)
    )


@routes.patch("/{product_code}/customs-weight", response={200: GetProductResponse})
def update_product_customs_weight(
    request: HttpRequest,
    product_code: str,
    body: ProductCustomsWeightSchema,
):
    return GetProductResponse(
        data=stock_product_service.update_customs_and_weight(product_code, body)
    )


@routes.post("/{product_code}/duplicate", response={200: GetProductResponse})
def duplicate_product(
    request: HttpRequest,
    product_code: str,
    body: ProductDuplicateSchema,
):
    return GetProductResponse(
        data=stock_product_service.duplicate_product(product_code, body)
    )


@routes.get("/{product_code}/audits", response={200: GetAuditTimelineResponse})
def get_product_audits(request: HttpRequest, product_code: str):
    product = StockProduct.objects.get(code=product_code)
    return GetAuditTimelineResponse(data=audit_service.get_timeline_for_object(product))


@routes.post("/barcodes/generate", response={200: GetBarcodeGenerateResponse})
def generate_barcode(request: HttpRequest, body: BarcodeGenerateSchema):
    kwargs: dict = {}
    if body.prefix is not None:
        kwargs["prefix"] = body.prefix
    if body.length is not None:
        kwargs["length"] = body.length
    if body.country_code is not None:
        kwargs["country_code"] = body.country_code
    if body.numeric_only is not None:
        kwargs["numeric_only"] = body.numeric_only
    if body.include_letters is not None:
        kwargs["include_letters"] = body.include_letters
    if body.include_digits is not None:
        kwargs["include_digits"] = body.include_digits

    code = barcode_generator_service.generate(body.barcode_type, **kwargs)
    return GetBarcodeGenerateResponse(
        data=BarcodeGenerateResponseSchema(code=code, barcode_type=body.barcode_type)
    )


@routes.post("/{product_code}/barcodes", response={200: GetProductResponse})
def add_product_barcode(
    request: HttpRequest, product_code: str, body: ProductBarcodeCreateSchema
):
    return GetProductResponse(
        data=stock_product_service.add_barcode(product_code, body)
    )


@routes.put("/{product_code}/barcodes/{barcode_id}", response={200: GetProductResponse})
def update_product_barcode(
    request: HttpRequest,
    product_code: str,
    barcode_id: int,
    body: ProductBarcodeUpdateSchema,
):
    return GetProductResponse(
        data=stock_product_service.update_barcode(product_code, barcode_id, body)
    )


@routes.delete(
    "/{product_code}/barcodes/{barcode_id}", response={200: GetProductResponse}
)
def delete_product_barcode(
    request: HttpRequest,
    product_code: str,
    barcode_id: int,
):
    return GetProductResponse(
        data=stock_product_service.delete_barcode(product_code, barcode_id)
    )


@routes.post(
    "/{product_code}/barcodes/{barcode_id}/set-primary",
    response={200: GetProductResponse},
)
def set_primary_barcode(
    request: HttpRequest,
    product_code: str,
    barcode_id: int,
):
    return GetProductResponse(
        data=stock_product_service.set_primary_barcode(product_code, barcode_id)
    )


@routes.post("/{product_code}/prices", response={200: GetProductResponse})
def add_product_dynamic_price(
    request: HttpRequest,
    product_code: str,
    body: DynamicProductPriceCreateSchema,
):
    field_visibility.require_admin(request.user)
    return GetProductResponse(
        data=stock_product_service.add_dynamic_price(product_code, body)
    )


@routes.get(
    "/{product_code}/customer-codes", response={200: GetCustomerProductCodesResponse}
)
def get_product_customer_codes(request: HttpRequest, product_code: str):
    entries = customer_product_codes_service.list_for_product(product_code)
    return GetCustomerProductCodesResponse(
        data=[customer_product_code_orm_to_schema(entry) for entry in entries]
    )


@routes.post(
    "/{product_code}/customer-codes", response={200: GetCustomerProductCodeResponse}
)
def upsert_product_customer_code(
    request: HttpRequest,
    product_code: str,
    body: CustomerProductCodeUpsertSchema,
):
    entry = customer_product_codes_service.upsert_by_codes(
        product_code, body.customer_code, body.code
    )
    return GetCustomerProductCodeResponse(
        data=customer_product_code_orm_to_schema(entry)
    )


@routes.patch(
    "/{product_code}/customer-codes/{entry_id}",
    response={200: GetCustomerProductCodeResponse},
)
def update_product_customer_code(
    request: HttpRequest,
    product_code: str,
    entry_id: int,
    body: CustomerProductCodeUpdateSchema,
):
    entry = customer_product_codes_service.update(product_code, entry_id, body.code)
    return GetCustomerProductCodeResponse(
        data=customer_product_code_orm_to_schema(entry)
    )


@routes.delete(
    "/{product_code}/customer-codes/{entry_id}",
    response={200: GetCustomerProductCodesResponse},
)
def delete_product_customer_code(
    request: HttpRequest, product_code: str, entry_id: int
):
    customer_product_codes_service.delete(product_code, entry_id)
    entries = customer_product_codes_service.list_for_product(product_code)
    return GetCustomerProductCodesResponse(
        data=[customer_product_code_orm_to_schema(entry) for entry in entries]
    )


@routes.get("/pricing/discount-groups", response={200: GetDiscountGroupsResponse})
def get_discount_groups(request: HttpRequest):
    field_visibility.require_admin(request.user)
    groups = stock_product_service.list_discount_groups()
    return GetDiscountGroupsResponse(
        data=[discount_group_orm_to_schema(group) for group in groups]
    )


@routes.post(
    "/pricing/discount-groups/{group_code}",
    response={200: GetDiscountGroupResponse},
)
def create_discount_group(
    request: HttpRequest,
    group_code: str,
    body: DiscountGroupCreateOrUpdateSchema,
):
    field_visibility.require_admin(request.user)
    group = stock_product_service.create_discount_group(
        group_code=group_code,
        name=body.name,
        discount_percent=body.discount_percent,
        is_active=body.is_active,
    )
    return GetDiscountGroupResponse(data=discount_group_orm_to_schema(group))


@routes.patch(
    "/pricing/discount-groups/{group_code}",
    response={200: GetDiscountGroupResponse},
)
def update_discount_group(
    request: HttpRequest,
    group_code: str,
    body: DiscountGroupCreateOrUpdateSchema,
):
    field_visibility.require_admin(request.user)
    group = stock_product_service.update_discount_group(
        group_code=group_code,
        name=body.name,
        discount_percent=body.discount_percent,
        is_active=body.is_active,
    )
    return GetDiscountGroupResponse(data=discount_group_orm_to_schema(group))


@routes.delete(
    "/pricing/discount-groups/{group_code}", response={200: GetDiscountGroupsResponse}
)
def delete_discount_group(
    request: HttpRequest,
    group_code: str,
):
    field_visibility.require_admin(request.user)
    stock_product_service.delete_discount_group(group_code)
    groups = stock_product_service.list_discount_groups()
    return GetDiscountGroupsResponse(
        data=[discount_group_orm_to_schema(group) for group in groups]
    )


@routes.patch("/{product_code}/prices/{price_id}", response={200: GetProductResponse})
def update_product_dynamic_price(
    request: HttpRequest,
    product_code: str,
    price_id: int,
    body: DynamicProductPriceUpdateSchema,
):
    field_visibility.require_admin(request.user)
    return GetProductResponse(
        data=stock_product_service.update_dynamic_price(product_code, price_id, body)
    )


@routes.delete("/{product_code}/prices/{price_id}", response={200: GetProductResponse})
def delete_product_dynamic_price(
    request: HttpRequest,
    product_code: str,
    price_id: int,
):
    field_visibility.require_admin(request.user)
    return GetProductResponse(
        data=stock_product_service.delete_dynamic_price(product_code, price_id)
    )


@routes.get(
    "/{product_code}/warehouse-info",
    response={200: GetProductWarehouseInfoResponse},
)
def get_product_warehouse_info(
    request: HttpRequest,
    product_code: str,
    package_type_name: str | None = None,
    batch_code: str | None = None,
):
    items = (
        WarehouseItem.physical_stock.filter(stock_product__code=product_code)
        .prefetch_related(
            "package_type",
            "stock_product",
            "location",
            "location__warehouse",
            "batch",
            "batch__certification",
        )
        .all()
    )
    if package_type_name:
        items = items.filter(package_type__name=package_type_name)
    if batch_code:
        items = items.filter(
            batch_id__in=batches_service.get_batch_ids_by_barcode(batch_code)
        )

    warehouses: list[WarehouseExpandedSchema] = []
    warehouse_names = set()
    location_names = set()

    filtered_items = list(items)
    for item in filtered_items:
        if not item.location:
            # a live outbound assignment has to be non-null which also means location will always be null
            # this is here only to satisfy the type checker
            continue
        warehouse_model = item.location.warehouse
        if warehouse_model.name not in warehouse_names:
            warehouse = WarehouseExpandedSchema(
                name=warehouse_model.name,
                description=warehouse_model.description,
                created=warehouse_model.created,
                changed=warehouse_model.changed,
                locations=[],
            )
            warehouses.append(warehouse)
            warehouse_names.add(warehouse.name)
        else:
            warehouse = [war for war in warehouses if war.name == warehouse_model.name][
                0
            ]

        location_model = item.location
        if location_model.code not in location_names:
            location = WarehouseLocationDetailSchema(
                **location_orm_to_schema(location_model).model_dump(), items=[]
            )
            warehouse.locations.append(location)
            location_names.add(location.code)
        else:
            location = [
                loc for loc in warehouse.locations if loc.code == location_model.code
            ][0]

        location.items.append(warehouse_item_orm_to_schema(item))

    return GetProductWarehouseInfoResponse(data=warehouses)


@routes.get(
    "/{product_code}/warehouse-availablity",
    response={200: GetProductWarehouseAvailabilityResponse},
)
def get_product_warehouse_availability(request: HttpRequest, product_code: str):
    return GetProductWarehouseAvailabilityResponse(
        data=warehouse_service.get_total_availability(product_code)
    )
