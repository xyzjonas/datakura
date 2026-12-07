from __future__ import annotations

from django.db.models import QuerySet

from apps.warehouse.core.exceptions import WarehouseItemBadRequestError
from apps.warehouse.core.services import payment_qr
from apps.warehouse.core.schemas.invoice import BankAccountCreateOrUpdateSchema
from apps.warehouse.core.schemas.invoice import (
    InvoicePaymentMethodCreateOrUpdateSchema,
)
from apps.warehouse.models.orders import BankAccount, Invoice, InvoicePaymentMethod


class BankAccountService:
    @staticmethod
    def list(search_term: str | None = None) -> QuerySet[BankAccount]:
        qs = BankAccount.objects.all()
        if search_term:
            qs = qs.filter(name__icontains=search_term.strip())
        return qs

    @staticmethod
    def _apply(account: BankAccount, body: BankAccountCreateOrUpdateSchema) -> None:
        name = body.name.strip()
        if not name:
            raise WarehouseItemBadRequestError("Bank account name is required.")
        iban = payment_qr.normalize_iban(body.iban)
        if iban and not payment_qr.is_valid_iban(iban):
            raise WarehouseItemBadRequestError(f"Invalid IBAN: {body.iban}")
        duplicate = BankAccount.objects.filter(name=name).exclude(pk=account.pk)
        if duplicate.exists():
            raise WarehouseItemBadRequestError(f"Bank account '{name}' already exists.")
        account.name = name
        account.account_number = body.account_number.strip()
        account.iban = iban
        account.bank_code = body.bank_code.strip()
        account.bank_name = body.bank_name.strip()
        account.swift = body.swift.strip().upper()
        account.currency = body.currency
        account.note = body.note.strip()
        account.save()

    @classmethod
    def create(cls, body: BankAccountCreateOrUpdateSchema) -> BankAccount:
        account = BankAccount()
        cls._apply(account, body)
        return account

    @classmethod
    def update(
        cls, account_id: int, body: BankAccountCreateOrUpdateSchema
    ) -> BankAccount:
        account = BankAccount.objects.get(pk=account_id)
        cls._apply(account, body)
        return account

    @staticmethod
    def delete(account_id: int) -> None:
        # payment methods / invoices referencing it are set to null
        BankAccount.objects.get(pk=account_id).delete()

    @staticmethod
    def get_or_none(account_id: int | None) -> BankAccount | None:
        if account_id is None:
            return None
        try:
            return BankAccount.objects.get(pk=account_id)
        except BankAccount.DoesNotExist:
            raise WarehouseItemBadRequestError(
                f"Bank account {account_id} does not exist."
            ) from None

    @staticmethod
    def effective_for_invoice(invoice: Invoice) -> BankAccount | None:
        return invoice.effective_bank_account

    @classmethod
    def save_payment_method(
        cls,
        body: InvoicePaymentMethodCreateOrUpdateSchema,
        method_id: int | None = None,
    ) -> InvoicePaymentMethod:
        """Create (get-or-create by name) or update a payment method + its account."""
        bank_account = cls.get_or_none(body.bank_account_id)
        if method_id is None:
            method, _ = InvoicePaymentMethod.objects.get_or_create(name=body.name)
        else:
            method = InvoicePaymentMethod.objects.get(pk=method_id)
            method.name = body.name
        method.bank_account = bank_account
        method.save()
        return method


bank_account_service = BankAccountService()
