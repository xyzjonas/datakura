from django.db import models

from .base import BaseModel


class LabelTarget(models.TextChoices):
    """Kinds of printed labels - each has (at most) one customised layout"""

    GOODS_RECEIPT = "goods_receipt", "Příjemka"
    ISSUE_NOTE = "issue_note", "Výdejka"


class LabelTemplate(BaseModel):
    """Customised layout of a label. No row => the built-in default layout."""

    target = models.CharField(max_length=32, choices=LabelTarget.choices, unique=True)
    # label size and the three lines (see LabelLayoutSchema)
    layout = models.JSONField()

    def __str__(self) -> str:
        return f"Label layout: {self.target}"
