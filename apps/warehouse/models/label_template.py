from django.db import models

from .base import BaseModel


class LabelTarget(models.TextChoices):
    """Documents a label is printed for - their items feed the label (attributes)"""

    GOODS_RECEIPT = "goods_receipt", "Příjemka"
    ISSUE_NOTE = "issue_note", "Výdejka"


class LabelGate(models.TextChoices):
    """Steps of the order flow where a label is printed (see `LabelTemplateService`)"""

    GOODS_RECEIPT = "goods_receipt", "Příjemka - interní štítek"
    PRODUCTION_RECEIPT = (
        "production_receipt",
        "Příjemka z výrobního požadavku - interní štítek",
    )
    ISSUE_NOTE = "issue_note", "Výdejka - expediční štítek"

    @property
    def target(self) -> LabelTarget:
        """The document printed at the gate - a label of the gate must be of this kind"""
        if self is LabelGate.ISSUE_NOTE:
            return LabelTarget.ISSUE_NOTE
        return LabelTarget.GOODS_RECEIPT


class LabelTemplate(BaseModel):
    """A named, customised label. Any number of them; each may be used at one gate."""

    name = models.CharField(max_length=100, unique=True)
    target = models.CharField(max_length=32, choices=LabelTarget.choices)
    # the step of the flow printing this label (null = not used), one label per gate;
    # no label at a gate => the built-in default layout
    gate = models.CharField(
        max_length=32, choices=LabelGate.choices, unique=True, null=True, blank=True
    )
    # printer of the gate (null = the printing user's default label printer)
    printer = models.ForeignKey(
        "warehouse.Printer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="labels",
    )
    # label size and the three sections (see LabelLayoutSchema)
    layout = models.JSONField()

    def __str__(self) -> str:
        return f"Label: {self.name}"
