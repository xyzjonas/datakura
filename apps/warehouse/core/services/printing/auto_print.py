from django.contrib.auth.models import User
from django.db import transaction
from loguru import logger

from apps.warehouse.core.audit_messages import AuditMessages
from apps.warehouse.core.exceptions import ApiBaseException
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.audit import audit_service
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.models.audit import AuditAction
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.printer import PrinterType
from apps.warehouse.models.settings import GlobalSettings

ISSUE_NOTE_NAME = "Výdejka"
GOODS_RECEIPT_NAME = "Příjemka"


class AutoPrintService:
    """
    Prints a freshly created warehouse document (výdejka / příjemka) on the acting
    user's default document printer.
    Never blocks the caller: problems are reported as a warning text (and logged).
    """

    def print_issue_note_on_commit(
        self, warehouse_order_code: str, context: RequestContext
    ) -> str | None:
        """
        Resolves the printer right away (-> warning for the response) and queues the print
        for after the surrounding transaction commits (the výdejka must be complete then).
        """
        return self._print_on_commit(
            DocumentTarget.ISSUE_NOTE,
            ISSUE_NOTE_NAME,
            warehouse_order_code,
            context,
        )

    def print_goods_receipt_on_commit(
        self,
        warehouse_order_code: str,
        context: RequestContext,
        override: bool | None = None,
    ) -> str | None:
        """
        Same for a příjemka, but only when asked for: `override` (explicit choice of the
        user) wins, None falls back to the global `auto_print_goods_receipt` setting.
        """
        enabled = (
            GlobalSettings.load().auto_print_goods_receipt
            if override is None
            else override
        )
        if not enabled:
            return None
        return self._print_on_commit(
            DocumentTarget.GOODS_RECEIPT,
            GOODS_RECEIPT_NAME,
            warehouse_order_code,
            context,
        )

    def _print_on_commit(
        self,
        target: DocumentTarget,
        name: str,
        warehouse_order_code: str,
        context: RequestContext,
    ) -> str | None:
        user = (
            User.objects.filter(pk=context.user_id).first()
            if context.user_id is not None
            else None
        )
        if user is None:
            logger.warning("{} '{}' not printed: no user", name, warehouse_order_code)
            self._audit_failure(target, warehouse_order_code, None, "neznámý uživatel")
            return f"{name} nebyla vytištěna: neznámý uživatel (tiskárna)."
        try:
            printer = printing_service.resolve_printer(user, PrinterType.DOCUMENT, None)
        except ApiBaseException as exc:
            logger.warning(
                "{} '{}' not printed: {}", name, warehouse_order_code, str(exc)
            )
            self._audit_failure(target, warehouse_order_code, user, str(exc))
            return f"{name} {warehouse_order_code} nebyla vytištěna: {str(exc)}"

        transaction.on_commit(
            lambda: self._print(user, target, name, warehouse_order_code, printer.code)
        )
        return None

    @staticmethod
    def _print(
        user: User,
        target: DocumentTarget,
        name: str,
        warehouse_order_code: str,
        printer_code: str,
    ) -> None:
        try:
            printing_service.print_record(
                user,
                target,
                warehouse_order_code,
                printer_code=printer_code,
                run_async=True,
            )
        except Exception as exc:
            logger.exception(
                "Auto-print of {} '{}' failed", name.lower(), warehouse_order_code
            )
            AutoPrintService._audit_failure(
                target, warehouse_order_code, user, f"{type(exc).__name__}: {exc}"
            )

    @staticmethod
    def _audit_failure(
        target: DocumentTarget, warehouse_order_code: str, user: User | None, error: str
    ) -> None:
        """Best effort: a print that could not start still leaves a trail on the order"""
        from apps.warehouse.core.services.document_templates import (
            document_template_service,
        )

        try:
            order = document_template_service.get_record(target, warehouse_order_code)
            params = {"document": warehouse_order_code, "error": error}
            audit_service.add_entry_for_ref(
                audit_service.encode_ref(order, user),
                AuditAction.ERROR,
                changes=params,
                reason=AuditMessages.AUTO_PRINT_FAILED.CS.format(**params),
            )
        except Exception:
            logger.exception(
                "Audit of failed auto-print '{}' failed", warehouse_order_code
            )


auto_print_service = AutoPrintService()
