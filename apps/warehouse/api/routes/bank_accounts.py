from __future__ import annotations

from django.http import HttpRequest
from ninja import Router
from ninja.pagination import paginate

from apps.warehouse.api.pagination import BankAccountPagination
from apps.warehouse.core.schemas.base import EmptyResponse
from apps.warehouse.core.schemas.invoice import (
    BankAccountCreateOrUpdateSchema,
    BankAccountSchema,
    GetBankAccountResponse,
)
from apps.warehouse.core.services.bank_accounts import bank_account_service
from apps.warehouse.core.transformation import bank_account_orm_to_schema

routes = Router(tags=["bank_account"])


@routes.get("", response={200: list[BankAccountSchema]})
@paginate(BankAccountPagination)
def get_bank_accounts(request: HttpRequest, search_term: str | None = None):
    return bank_account_service.list(search_term)


@routes.post("", response={200: GetBankAccountResponse})
def create_bank_account(request: HttpRequest, body: BankAccountCreateOrUpdateSchema):
    account = bank_account_service.create(body)
    return GetBankAccountResponse(data=bank_account_orm_to_schema(account))


@routes.put("/{account_id}", response={200: GetBankAccountResponse})
def update_bank_account(
    request: HttpRequest, account_id: int, body: BankAccountCreateOrUpdateSchema
):
    account = bank_account_service.update(account_id, body)
    return GetBankAccountResponse(data=bank_account_orm_to_schema(account))


@routes.delete("/{account_id}", response={200: EmptyResponse})
def delete_bank_account(request: HttpRequest, account_id: int):
    bank_account_service.delete(account_id)
    return EmptyResponse(success=True)
