from __future__ import annotations

from datetime import date
from typing import Optional

from ninja import Schema
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from pydantic import ConfigDict, Field, field_validator

from apps.warehouse.core.schemas.base import BaseResponse
from .base import BaseSchema, PaginatedResponse
from .product import DiscountGroupSchema
from .shipping import ShippingTypeSchema


def normalize_email_list(value: str | None) -> str:
    """'a@x.cz;  b@y.cz,, a@x.cz' -> 'a@x.cz, b@y.cz' (ValueError on a bad address)"""
    addresses: list[str] = []
    for address in (value or "").split(","):
        address = address.strip()
        if not address or address in addresses:
            continue
        try:
            validate_email(address)
        except DjangoValidationError:
            raise ValueError(f"'{address}' is not a valid e-mail address") from None
        addresses.append(address)
    return ", ".join(addresses)


class CustomerGroupSchema(BaseSchema):
    """Schema for CustomerGroup output"""

    code: str
    name: str

    model_config = ConfigDict(from_attributes=True)


class ContactPersonSchema(BaseSchema):
    """Schema for ContactPerson output"""

    id: int

    # Name components
    title_pre: Optional[str] = None
    first_name: str
    middle_name: Optional[str] = None
    last_name: str
    title_post: Optional[str] = None

    # Contact information
    email: Optional[str] = None
    phone: Optional[str] = None
    birth_date: Optional[date] = None

    # Address
    street: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    state: Optional[str] = None

    # Profile picture
    profile_picture_url: Optional[str] = None

    # Status
    is_deleted: bool

    # Additional
    note: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CustomerDefaultPaymentMethodSchema(BaseSchema):
    id: int
    name: str
    bank_account_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class CustomerBaseSchema(BaseSchema):
    name: str
    code: str
    customer_type: str
    group: CustomerGroupSchema | None = None
    discount_group: DiscountGroupSchema | None = None
    default_payment_method: CustomerDefaultPaymentMethodSchema | None = None
    default_shipping_type: ShippingTypeSchema | None = None
    invoice_due_days: int
    # country of residence, ISO 3166-1 alpha-2 (default origin country of supplied goods)
    state: str = "CZ"
    # sales orders of this customer need the origin country on every item
    requires_origin_country: bool = False
    requires_own_codes: bool = False
    requires_order_email: bool = False
    # invoicing currency override, null = the base currency of the app
    currency: str | None = None


class CustomerSchema(CustomerBaseSchema):
    """Schema for Customer output"""

    email: Optional[str] = None
    invoice_emails: str = ""
    phone: Optional[str] = None

    # Address
    street: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    state: str

    # Tax Information
    tax_identification: Optional[str] = None
    identification: Optional[str] = None

    # Business Settings
    price_type: str
    invoice_due_days: int
    block_after_due_days: int
    is_self: bool
    is_supplier: bool = False
    # off = no minimum item value for this customer, null = use the global one
    minimum_item_value_enabled: bool = True
    minimum_item_value: float | None = None
    requires_own_codes: bool = False
    requires_order_email: bool = False

    # Agreements
    data_collection_agreement: bool
    marketing_data_use_agreement: bool

    # Status Fields
    is_valid: bool
    is_deleted: bool

    # Relationships
    owner: Optional[str] = None
    responsible_user: Optional[str] = None
    contacts: list[ContactPersonSchema] = Field(default_factory=list)

    # Additional Fields
    note: Optional[str] = None
    register_information: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class GetCustomerResponse(BaseResponse):
    data: CustomerSchema


class GetCustomersResponse(PaginatedResponse[CustomerSchema]): ...


class CustomerDiscountGroupAssignSchema(Schema):
    discount_group_code: str | None = None


class CustomerFlagsPatchSchema(Schema):
    """Partial update of the boolean flags; only the sent fields are applied."""

    is_self: bool | None = None
    is_supplier: bool | None = None
    requires_origin_country: bool | None = None
    requires_own_codes: bool | None = None
    requires_order_email: bool | None = None
    minimum_item_value_enabled: bool | None = None
    data_collection_agreement: bool | None = None
    marketing_data_use_agreement: bool | None = None
    is_valid: bool | None = None
    is_deleted: bool | None = None


class CustomerGroupCreateOrUpdateSchema(Schema):
    code: str
    name: str


class GetCustomerGroupResponse(BaseResponse):
    data: CustomerGroupSchema


class GetCustomerGroupsResponse(PaginatedResponse[CustomerGroupSchema]): ...


class ContactPersonCreateOrUpdateSchema(Schema):
    """Schema for creating/updating ContactPerson"""

    # Name components
    title_pre: Optional[str] = None
    first_name: str
    middle_name: Optional[str] = None
    last_name: str
    title_post: Optional[str] = None

    # Contact information
    email: Optional[str] = None
    phone: Optional[str] = None
    birth_date: Optional[date] = None

    # Address
    street: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    state: Optional[str] = None

    # Profile picture
    profile_picture_url: Optional[str] = None

    # Status
    is_deleted: bool = False

    # Additional
    note: Optional[str] = None


class CustomerCreateOrUpdateSchema(Schema):
    """Schema for creating/updating Customer"""

    name: str
    email: Optional[str] = None
    # comma separated billing addresses, blank = invoices go to `email`
    invoice_emails: str = ""
    phone: Optional[str] = None
    code: str

    # Address
    street: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    state: str = "CZ"

    # Tax Information
    tax_identification: Optional[str] = None
    identification: Optional[str] = None

    # Business Settings
    customer_type: str
    price_type: str
    invoice_due_days: int = 30
    block_after_due_days: int = 30
    is_self: bool = False
    is_supplier: bool = False
    requires_origin_country: bool = False
    minimum_item_value_enabled: bool = True
    minimum_item_value: float | None = Field(default=None, ge=0)
    requires_own_codes: bool = False
    requires_order_email: bool = False
    # null = the base currency of the app
    currency: str | None = None
    default_payment_method_name: Optional[str] = None
    # null = no default (new orders start with the "unknown" shipping type)
    default_shipping_type_id: int | None = None

    # Agreements
    data_collection_agreement: bool = False
    marketing_data_use_agreement: bool = False

    # Status Fields
    is_valid: bool = True
    is_deleted: bool = False

    # Relationships - use group code
    customer_group_code: str | None = None

    # Optional relationships
    owner: Optional[str] = None
    responsible_user: Optional[str] = None
    discount_group_code: Optional[str] = None

    # Additional Fields
    note: Optional[str] = None
    register_information: Optional[str] = None

    @field_validator("invoice_emails")
    @classmethod
    def _normalize_invoice_emails(cls, value: str) -> str:
        normalized = normalize_email_list(value)
        if len(normalized) > 500:
            raise ValueError("Billing e-mails are too long (max 500 characters)")
        return normalized


class AresCompanySchema(Schema):
    """Company data loaded from ARES, used to prefill the customer form"""

    name: str
    identification: str
    tax_identification: Optional[str] = None
    street: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    state: str = "CZ"


class GetAresCompanyResponse(BaseResponse):
    data: AresCompanySchema
