from typing import Any, cast

import factory
from factory.django import DjangoModelFactory

from apps.warehouse.core.services.label_templates import default_layout
from apps.warehouse.models.label_template import LabelTarget, LabelTemplate
from apps.warehouse.models.printer import Printer
from apps.warehouse.tests.factories.printer import PrinterFactory


class LabelTemplateFactory(DjangoModelFactory):
    class Meta:
        model = LabelTemplate

    name = factory.Sequence(lambda n: f"Label {n}")
    target = LabelTarget.GOODS_RECEIPT
    # used at the gate of its own document unless told otherwise (`gate=None`)
    gate = factory.LazyAttribute(lambda o: o.target)
    layout = factory.LazyAttribute(
        lambda o: default_layout(o.target).model_dump(mode="json")
    )


def create_label(**kwargs: Any) -> LabelTemplate:
    """A saved label (typed shortcut of the factory)"""
    return cast(LabelTemplate, LabelTemplateFactory(**kwargs))


def create_printer(**kwargs: Any) -> Printer:
    """A saved label printer (typed shortcut of the factory)"""
    return cast(Printer, PrinterFactory(**kwargs))
