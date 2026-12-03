from django.contrib.auth.models import User
from django.db import transaction
from loguru import logger

from apps.warehouse.core.exceptions import ApiBaseException
from apps.warehouse.core.schemas.context import RequestContext
from apps.warehouse.core.services.printing.service import printing_service
from apps.warehouse.models.document_template import DocumentTarget
from apps.warehouse.models.printer import PrinterType

NO_USER_WARNING = "Výdejka nebyla vytištěna: neznámý uživatel (tiskárna)."


class AutoPrintService:
    """
    Prints a freshly released výdejka on the acting user's default document printer.
    Never blocks the caller: problems are reported as a warning text (and logged).
    """

    def print_issue_note_on_commit(
        self, warehouse_order_code: str, context: RequestContext
    ) -> str | None:
        """
        Resolves the printer right away (-> warning for the response) and queues the print
        for after the surrounding transaction commits (the výdejka must be complete then).
        """
        user = (
            User.objects.filter(pk=context.user_id).first()
            if context.user_id is not None
            else None
        )
        if user is None:
            logger.warning("Výdejka '{}' not printed: no user", warehouse_order_code)
            return NO_USER_WARNING
        try:
            printer = printing_service.resolve_printer(user, PrinterType.DOCUMENT, None)
        except ApiBaseException as exc:
            logger.warning(
                "Výdejka '{}' not printed: {}", warehouse_order_code, str(exc)
            )
            return f"Výdejka {warehouse_order_code} nebyla vytištěna: {str(exc)}"

        transaction.on_commit(
            lambda: self._print(user, warehouse_order_code, printer.code)
        )
        return None

    @staticmethod
    def _print(user: User, warehouse_order_code: str, printer_code: str) -> None:
        try:
            printing_service.print_record(
                user,
                DocumentTarget.ISSUE_NOTE,
                warehouse_order_code,
                printer_code=printer_code,
                run_async=True,
            )
        except Exception:
            logger.exception("Auto-print of výdejka '{}' failed", warehouse_order_code)


auto_print_service = AutoPrintService()
