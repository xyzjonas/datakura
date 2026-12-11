from django.db import models

from .base import BaseModel


class DocumentTarget(models.TextChoices):
    """Printable document kinds - each has (at most) one customised layout"""

    GOODS_RECEIPT = "goods_receipt", "Příjemka"
    ISSUE_NOTE = "issue_note", "Výdejka"
    OUTBOUND_ORDER = "outbound_order", "Objednávka (OP)"
    DELIVERY_NOTE = "delivery_note", "Dodací list"
    OUTBOUND_INVOICE = "outbound_invoice", "Faktura vydaná"
    OFFER = "offer", "Nabídka"
    CREDIT_NOTE_ISSUED = "credit_note_issued", "Dobropis vydaný"
    CREDIT_NOTE_RECEIVED = "credit_note_received", "Dobropis přijatý"
    DIMENSIONAL_REPORT_CS = "dimensional_report_cs", "Rozměrový protokol (CS)"
    DIMENSIONAL_REPORT_EN = "dimensional_report_en", "Dimensional report (EN)"
    CONFORMITY_DECLARATION_CS = "conformity_declaration_cs", "Prohlášení o shodě (CS)"
    CONFORMITY_DECLARATION_EN = (
        "conformity_declaration_en",
        "Declaration of conformity (EN)",
    )


class DocumentTemplate(BaseModel):
    """Customised layout of a document. No row => the built-in default layout."""

    target = models.CharField(
        max_length=32, choices=DocumentTarget.choices, unique=True
    )
    # which blocks / attributes the base template prints (see DocumentLayoutSchema)
    layout = models.JSONField()

    def __str__(self) -> str:
        return f"Document layout: {self.target}"
