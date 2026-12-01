import factory
from factory.django import DjangoModelFactory

from apps.warehouse.core.services.label_templates import default_layout
from apps.warehouse.models.label_template import LabelTarget, LabelTemplate


class LabelTemplateFactory(DjangoModelFactory):
    class Meta:
        model = LabelTemplate

    target = LabelTarget.GOODS_RECEIPT
    layout = factory.LazyAttribute(
        lambda o: default_layout(o.target).model_dump(mode="json")
    )
