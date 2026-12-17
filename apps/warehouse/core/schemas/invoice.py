from datetime import date
from enum import StrEnum
from typing import Literal

from ninja import Schema
from pydantic import Field

from apps.warehouse.core.schemas.base import BaseSchema, PaginatedResponse, Response
from apps.warehouse.core.schemas.base import MediaFileSchema
from apps.warehouse.core.schemas.customer import CustomerSchema


class BankAccountSchema(BaseSchema):
    id: int
    name: str
    account_number: str
    iban: str
    bank_code: str
    bank_name: str
    swift: str
    currency: str
    note: str


class BankAccountCreateOrUpdateSchema(Schema):
    name: str
    account_number: str = ""
    iban: str = ""
    bank_code: str = ""
    bank_name: str = ""
    swift: str = ""
    currency: str = "CZK"
    note: str = ""


class GetBankAccountResponse(Response[BankAccountSchema]): ...


class GetBankAccountsResponse(PaginatedResponse[BankAccountSchema]): ...


class InvoicePaymentMethodSchema(BaseSchema):
    id: int
    name: str
    bank_account: BankAccountSchema | None = None


class InvoicePaymentMethodCreateOrUpdateSchema(Schema):
    name: str
    bank_account_id: int | None = None


class GetInvoicePaymentMethodResponse(Response[InvoicePaymentMethodSchema]): ...


class GetInvoicePaymentMethodsResponse(
    PaginatedResponse[InvoicePaymentMethodSchema]
): ...


InvoiceStatus = Literal["awaiting_confirmation", "confirmed", "paid"]


class InvoiceSchema(BaseSchema):
    code: str
    # derived: paid_date set -> paid, else DUZP set -> confirmed, else awaiting_confirmation
    status: InvoiceStatus
    customer: CustomerSchema | None = None
    supplier: CustomerSchema | None = None
    issued_date: date | None = None
    due_date: date | None = None
    payment_method: InvoicePaymentMethodSchema | None = None
    # per-invoice override of the payment method's account
    bank_account: BankAccountSchema | None = None
    # override, else the account of the payment method
    effective_bank_account: BankAccountSchema | None = None
    external_code: str | None = None
    taxable_supply_date: date | None = None
    paid_date: date | None = None
    currency: str
    note: str | None = None
    codes: str | None = None
    document: MediaFileSchema | None = None
    # item rows were corrected by hand, they may differ from the invoiced orders
    is_manually_edited: bool = False
    # outcome of the last e-mail delivery, null = never attempted
    email_status: Literal["sent", "failed"] | None = None


class InvoiceStoreBaseSchema(Schema):
    customer_code: str | None = None
    supplier_code: str | None = None
    issued_date: date | None = None
    due_date: date | None = None
    payment_method_name: str | None = None
    bank_account_id: int | None = None
    external_code: str | None = None
    taxable_supply_date: date | None = None
    paid_date: date | None = None
    # null = the document currency of the invoiced order(s), else the base currency
    currency: str | None = None
    note: str | None = None
    codes: str | None = None


class InvoiceStoreSchema(InvoiceStoreBaseSchema):
    code: str


class InboundInvoiceStoreSchema(InvoiceStoreBaseSchema):
    # ignored: the system generates the code (FP...) once, re-saving keeps it
    code: str | None = None


class OutboundInvoiceCreateSchema(Schema):
    order_codes: list[str] = Field(default_factory=list)
    issued_date: date
    due_date: date | None = None
    payment_method_name: str | None = None
    bank_account_id: int | None = None
    external_code: str | None = None
    # ignored: the DUZP is filled when the invoice gets confirmed
    taxable_supply_date: date | None = None
    paid_date: date | None = None
    note: str | None = None
    # null = default to the comma-separated invoiced order codes
    codes: str | None = None


class InvoiceItemSchema(BaseSchema):
    id: int
    index: int
    order_code: str | None = None
    product_code: str
    product_name: str
    unit: str | None = None
    amount: float
    # exact to 2 decimal places, the row total is NOT derived from these on read
    unit_price: float
    total_price: float
    # goods taken back from the customer: subtracted from the invoice total
    is_returned: bool = False


class InvoiceItemUpdateSchema(Schema):
    id: int
    amount: float = Field(gt=0)
    unit_price: float = Field(ge=0)


class InvoiceItemsUpdateSchema(Schema):
    items: list[InvoiceItemUpdateSchema] = Field(min_length=1)


class InvoiceConfirmSchema(Schema):
    # null = today
    taxable_supply_date: date | None = None


class InvoiceMarkPaidSchema(Schema):
    paid_date: date | None = None


class InvoicePaidState(StrEnum):
    UNPAID = "unpaid"
    PAID = "paid"
    OVERDUE = "overdue"


class InvoiceFiltersSchema(Schema):
    """List filters shared by the invoice lists and the bulk export."""

    paid_from: date | None = None
    paid_to: date | None = None
    paid_state: InvoicePaidState | None = None
    paid_month: str | None = Field(
        default=None, description="Accounting period (month paid), YYYY-MM"
    )
    paid_year: int | None = Field(default=None, ge=1900, le=2999)


class InvoiceBulkExportFiltersSchema(InvoiceFiltersSchema):
    direction: Literal["inbound", "outbound"]


class InvoiceBulkExportSchema(Schema):
    """Either explicit invoice codes or a filtered selection (not both)."""

    codes: list[str] | None = None
    filters: InvoiceBulkExportFiltersSchema | None = None


class InvoiceOrderProductSchema(Schema):
    code: str
    name: str
    unit: str | None = None


class InvoiceOutboundOrderItemSchema(BaseSchema):
    product: InvoiceOrderProductSchema
    amount: float
    unit_price: float
    total_price: float
    index: int
    # goods taken back from the customer: subtracted from the totals
    is_returned: bool = False


class InvoiceOutboundOrderSchema(BaseSchema):
    code: str
    external_code: str | None = None
    state: str
    currency: str
    items: list[InvoiceOutboundOrderItemSchema] = Field(default_factory=list)


class InvoiceInboundOrderItemSchema(BaseSchema):
    product: InvoiceOrderProductSchema
    amount: float
    unit_price: float
    total_price: float
    index: int


class InvoiceInboundOrderSchema(BaseSchema):
    code: str
    external_code: str | None = None
    state: str
    currency: str
    items: list[InvoiceInboundOrderItemSchema] = Field(default_factory=list)


class InvoiceDetailSchema(InvoiceSchema):
    # outbound invoices: own copy of the rows, detached from the orders
    items: list[InvoiceItemSchema] = Field(default_factory=list)
    # sum of the (rounded) rows, returned rows subtracted - always equals the rows to the cent
    total_price: float = 0
    outbound_orders: list[InvoiceOutboundOrderSchema] = Field(default_factory=list)
    inbound_orders: list[InvoiceInboundOrderSchema] = Field(default_factory=list)


class GetInvoicesResponse(PaginatedResponse[InvoiceSchema]): ...


class GetInvoiceResponse(Response[InvoiceDetailSchema]): ...


class PaymentQrIssueSchema(Schema):
    code: str
    severity: str
    message: str


class InvoicePreviewSchema(Schema):
    qr_ok: bool
    warnings: list[PaymentQrIssueSchema]
    errors: list[PaymentQrIssueSchema]


class GetInvoicePreviewResponse(Response[InvoicePreviewSchema]): ...
