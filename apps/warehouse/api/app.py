from django.core.exceptions import ObjectDoesNotExist
from ninja import NinjaAPI
from ninja.security import django_auth

from apps.warehouse.core.services.field_visibility import RedactingRenderer

from apps.warehouse.core.exceptions import ApiBaseException, NotFoundException
from apps.warehouse.core.schemas.base import BaseResponse, ErrorInformation
from .routes.auth import routes as auth_routes
from .routes.warehouse import routes as warehouse_routes
from .routes.warehouse_purge import routes as warehouse_purge_routes
from .routes.product import routes as product_routes
from .routes.group import routes as group_routes
from .routes.customer import routes as customer_routes
from .routes.customer_groups import routes as customer_group_routes
from .routes.inbound_orders import routes as orders_routes
from .routes.outbound_orders import routes as outbound_orders_routes
from .routes.outbound_calculations import routes as outbound_calculations_routes
from .routes.packaging import routes as packaging_routes
from .routes.credit_notes import routes as credit_notes_routes
from .routes.invoices import routes as invoice_routes
from .routes.analytics import routes as analytics_routes
from .routes.bank_accounts import routes as bank_account_routes
from .routes.invoice_payment_methods import routes as invoice_payment_method_routes
from .routes.shipping_types import routes as shipping_type_routes
from .routes.manufacturing_orders import routes as manufacturing_orders_routes
from .routes.printers import routes as printer_routes
from .routes.snapshot_schedules import routes as snapshot_schedule_routes
from .routes.data_import import routes as data_import_routes
from .routes.norms import routes as norm_routes
from .routes.pdf_jobs import routes as pdf_job_routes
from .routes.settings import routes as settings_routes
from .routes.email import routes as email_routes
from .routes.settings_backup import routes as settings_backup_routes
from .routes.gate_emails import routes as gate_email_routes
from .routes.users import routes as users_routes
from .routes.certifications import routes as certification_routes
from .routes.document_templates import routes as document_template_routes
from .routes.label_templates import routes as label_template_routes
from .routes.product_backups import routes as product_backup_routes
from .routes.settings_backups import routes as settings_backups_routes
from .routes.backup_jobs import routes as backup_job_routes
from .routes.warehouse_value_correction import routes as value_correction_routes
from .routes.stock_adjustments import routes as stock_adjustment_routes


api = NinjaAPI(
    auth=django_auth,
    renderer=RedactingRenderer(),
    urls_namespace="api/v1",
    version="0.1.5",
    title="DATAKURA",
    description="Datakura system API",
)

api.add_router(router=auth_routes, prefix="auth")
api.add_router(router=warehouse_routes, prefix="warehouse")
api.add_router(router=warehouse_purge_routes, prefix="warehouse-purge")
api.add_router(router=stock_adjustment_routes, prefix="stock-adjustments")
api.add_router(router=product_routes, prefix="products")
api.add_router(router=group_routes, prefix="groups")
api.add_router(router=customer_routes, prefix="customers")
api.add_router(router=customer_group_routes, prefix="customer-groups")
api.add_router(router=orders_routes, prefix="orders")
api.add_router(router=outbound_orders_routes, prefix="orders-outgoing")
api.add_router(router=outbound_calculations_routes, prefix="calculations-outgoing")
api.add_router(router=packaging_routes, prefix="packaging")
api.add_router(router=credit_notes_routes, prefix="credit-notes")
api.add_router(router=analytics_routes, prefix="analytics")
api.add_router(router=invoice_routes, prefix="invoices")
api.add_router(router=invoice_payment_method_routes, prefix="invoice-payment-methods")
api.add_router(router=bank_account_routes, prefix="bank-accounts")
api.add_router(router=shipping_type_routes, prefix="shipping-types")
api.add_router(router=manufacturing_orders_routes, prefix="manufacturing-orders")
api.add_router(router=printer_routes, prefix="printers")
api.add_router(
    router=snapshot_schedule_routes, prefix="analytics/inventory-snapshot-schedules"
)
api.add_router(router=data_import_routes, prefix="data-import")
api.add_router(router=norm_routes, prefix="norms")
api.add_router(router=pdf_job_routes, prefix="pdf-jobs")
api.add_router(router=settings_backup_routes, prefix="settings/backup")
api.add_router(router=settings_routes, prefix="settings")
api.add_router(router=email_routes, prefix="email-accounts")
api.add_router(router=gate_email_routes, prefix="gate-emails")
api.add_router(router=users_routes, prefix="users")
api.add_router(router=certification_routes, prefix="certifications")
api.add_router(router=document_template_routes, prefix="document-templates")
api.add_router(router=label_template_routes, prefix="label-templates")
api.add_router(router=product_backup_routes, prefix="backups/products")
api.add_router(router=settings_backups_routes, prefix="backups/settings")
api.add_router(router=backup_job_routes, prefix="backups/jobs")
api.add_router(router=value_correction_routes, prefix="warehouse-value-correction")


@api.exception_handler(ApiBaseException)
def handle_api_exceptions(request, exc: ApiBaseException):
    return api.create_response(
        request,
        BaseResponse(
            success=False,
            error=ErrorInformation(
                error_code=exc.code.code,
                message=exc.code.default_message,
                exception=str(exc),
            ),
        ).model_dump(),
        status=exc.http_status,
    )


@api.exception_handler(ObjectDoesNotExist)
def handle_not_found_exceptions(request, exc: ObjectDoesNotExist):
    return handle_api_exceptions(request, NotFoundException(str(exc)))


@api.exception_handler(NotImplementedError)
def handle_not_implemented(request, exc: NotImplementedError):
    return api.create_response(
        request,
        BaseResponse(
            success=False,
            error=ErrorInformation(
                error_code="FEATURE-MISSING",
                message="This functionality is not implemented yet.",
                exception="This functionality is not implemented yet.",
            ),
        ).model_dump(),
        status=500,
    )
