from django import forms
from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse

from apps.warehouse.core.services.data_import.product_import_csv_legacy import (
    ProductCsvImportService,
)
from apps.warehouse.models.customer import ContactPerson, Customer, CustomerGroup
from apps.warehouse.models.shipping import OutboundOrderShipping, ShippingType
from apps.warehouse.models.orders import (
    InboundOrder,
    InboundOrderItem,
    OutboundCalculation,
    OutboundCalculationItem,
    OutboundOrder,
    OutboundOrderItem,
    Invoice,
    InvoicePaymentMethod,
)
from apps.warehouse.models.packaging import PackageType
from apps.warehouse.models.document_template import DocumentTemplate
from apps.warehouse.models.idempotency import IdempotencyRecord
from apps.warehouse.models.label_template import LabelTemplate
from apps.warehouse.models.printer import Printer, UserAppSettings
from apps.warehouse.models.settings import GlobalSettings
from apps.warehouse.models.product import (
    Norm,
    StockProduct,
    UnitOfMeasure,
    ProductType,
    ProductGroup,
    PriceGroup,
    StockProductPrice,
)
from apps.warehouse.models.warehouse import (
    WarehouseItem,
    Warehouse,
    WarehouseLocation,
    WarehouseMovement,
    InboundWarehouseOrder,
    InboundWarehouseOrderItem,
    OutboundWarehouseOrder,
    Batch,
)
from apps.warehouse.models.barcode import Barcode


class StockProductImportCsvForm(forms.Form):
    csv_file = forms.FileField(label="CSV file")


@admin.register(WarehouseItem)
class WarehouseItemAdmin(admin.ModelAdmin):
    autocomplete_fields = ["stock_product", "location", "batch"]

    # Standard optimizations
    list_display = ["id", "stock_product", "tracking_level"]
    list_filter = ["tracking_level"]  # Be careful with filters on huge sets!
    search_fields = ["id"]


@admin.register(Barcode)
class BarcodeAdmin(admin.ModelAdmin):
    pass


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    search_fields = ["code"]


admin.site.register(Warehouse)


@admin.register(WarehouseLocation)
class WarehouseLocationAdmin(admin.ModelAdmin):
    search_fields = ["code"]


@admin.register(PackageType)
class PackageTypeAdmin(admin.ModelAdmin):
    search_fields = ["code", "name"]


admin.site.register(WarehouseMovement)

admin.site.register(ProductType)
admin.site.register(ProductGroup)
admin.site.register(UnitOfMeasure)


@admin.register(PriceGroup)
class PriceGroupAdmin(admin.ModelAdmin):
    search_fields = ("code", "name")
    list_display = ["code", "name", "discount_percent", "is_active"]


@admin.register(Norm)
class NormAdmin(admin.ModelAdmin):
    list_display = ["type", "code"]
    list_filter = ["type"]
    search_fields = ["code"]
    filter_horizontal = ["equivalents"]


@admin.register(StockProductPrice)
class StockProductPriceAdmin(admin.ModelAdmin):
    autocomplete_fields = ["product", "customer"]
    list_display = [
        "id",
        "product",
        "fixed_price",
        "customer",
        "min_amount",
    ]


admin.site.register(ContactPerson)
admin.site.register(CustomerGroup)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    search_fields = ("code", "name")


admin.site.register(InboundOrder)
admin.site.register(InboundOrderItem)
admin.site.register(OutboundOrder)
admin.site.register(OutboundOrderItem)
admin.site.register(OutboundCalculation)
admin.site.register(OutboundCalculationItem)
admin.site.register(Invoice)
admin.site.register(InvoicePaymentMethod)
admin.site.register(ShippingType)
admin.site.register(OutboundOrderShipping)
admin.site.register(UserAppSettings)
admin.site.register(GlobalSettings)
admin.site.register(DocumentTemplate)
admin.site.register(LabelTemplate)


@admin.register(Printer)
class PrinterAdmin(admin.ModelAdmin):
    list_display = ["code", "printer_type", "ip", "status", "status_checked_at"]
    list_filter = ["printer_type", "status"]
    search_fields = ["code", "description"]


@admin.register(InboundWarehouseOrder)
class InboundWarehouseOrderAdmin(admin.ModelAdmin):
    search_fields = ["code"]


@admin.register(InboundWarehouseOrderItem)
class InboundWarehouseOrderItemAdmin(admin.ModelAdmin):
    autocomplete_fields = ["warehouse_order", "stock_product", "package_type"]
    list_display = [
        "id",
        "warehouse_order",
        "stock_product",
        "tracking_level",
        "amount",
    ]
    list_filter = ["tracking_level"]
    search_fields = [
        "warehouse_order__code",
        "stock_product__code",
        "stock_product__name",
    ]


admin.site.register(OutboundWarehouseOrder)


@admin.register(StockProduct)
class StockProductAdmin(admin.ModelAdmin):
    search_fields = ("name", "code")
    change_list_template = "admin/warehouse/stockproduct/change_list.html"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "import-csv/",
                self.admin_site.admin_view(self.import_csv_view),
                name="warehouse_stockproduct_import_csv",
            )
        ]
        return custom_urls + urls

    def import_csv_view(self, request: HttpRequest) -> HttpResponse:
        if not self.has_change_permission(request):
            raise PermissionDenied

        if request.method == "POST":
            form = StockProductImportCsvForm(request.POST, request.FILES)
            if form.is_valid():
                csv_file = form.cleaned_data["csv_file"]
                summary = ProductCsvImportService().import_from_uploaded_file(csv_file)

                if summary.errors:
                    self.message_user(
                        request,
                        "Import completed with warnings."
                        f" {summary.created_count} created, "
                        f"{summary.updated_count} updated, {summary.skipped_count} skipped.",
                        level=messages.WARNING,
                    )
                    for error in summary.errors[:10]:
                        self.message_user(request, error, level=messages.ERROR)
                    if len(summary.errors) > 10:
                        self.message_user(
                            request,
                            f"... and {len(summary.errors) - 10} more errors.",
                            level=messages.ERROR,
                        )
                else:
                    self.message_user(
                        request,
                        f"Import completed: {summary.created_count} created, "
                        f"{summary.updated_count} updated, {summary.skipped_count} skipped.",
                        level=messages.SUCCESS,
                    )

                return HttpResponseRedirect(
                    reverse("admin:warehouse_stockproduct_changelist")
                )
        else:
            form = StockProductImportCsvForm()

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Import products from CSV",
            "form": form,
        }
        return TemplateResponse(
            request,
            "admin/warehouse/stockproduct/import_csv.html",
            context,
        )


@admin.register(IdempotencyRecord)
class IdempotencyRecordAdmin(admin.ModelAdmin):
    """Read-only: outcomes of writes replayed by the client's offline write queue"""

    list_display = ("created", "user", "method", "path", "status_code")
    list_filter = ("method", "status_code")
    search_fields = ("key", "path")
    readonly_fields = [f.name for f in IdempotencyRecord._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False
