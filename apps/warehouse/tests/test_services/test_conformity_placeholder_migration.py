import importlib

import pytest
from django.apps import apps as django_apps

from apps.warehouse.models.document_template import DocumentTarget, DocumentTemplate

migration = importlib.import_module(
    "apps.warehouse.migrations.0152_conformity_declaration_issue_notes_placeholder"
)


@pytest.mark.parametrize(
    "old, new",
    [
        (
            "Výrobky byly vydány výdejkou č. {{issue_note_code}} dne {{issued_date}}.",
            "Výrobky byly vydány {{issue_notes}}.",
        ),
        (
            "issued by issue note no. {{ issue_note_code }} on {{ issued_date }}.",
            "issued by {{issue_notes}}.",
        ),
        ("Custom {{issue_note_code}} / {{issued_date}}", "Custom {{issue_notes}}"),
        ("only {{issue_note_code}}", "only {{issue_notes}}"),
        ("only [{{issued_date}}]", "only []"),
        ("nothing {{unknown}} here", "nothing {{unknown}} here"),
        ("", ""),
    ],
)
def test_rewrite(old, new) -> None:
    assert migration.rewrite(old) == new


@pytest.mark.django_db
def test_saved_conformity_layouts_are_migrated() -> None:
    old = "Issued {{issue_note_code}} on {{issued_date}}"
    for target in (
        DocumentTarget.CONFORMITY_DECLARATION_CS,
        DocumentTarget.CONFORMITY_DECLARATION_EN,
    ):
        DocumentTemplate.objects.create(
            target=target,
            layout={
                "text_top": {"enabled": True, "text": old},
                "text_bottom": {"enabled": True, "text": "{{issued_date}}"},
            },
        )
    other = DocumentTemplate.objects.create(
        target=DocumentTarget.OUTBOUND_INVOICE, layout={"text_top": {"text": old}}
    )

    migration.migrate_layouts(django_apps, None)
    migration.migrate_layouts(django_apps, None)  # idempotent

    for template in DocumentTemplate.objects.exclude(pk=other.pk):
        assert template.layout["text_top"]["text"] == "Issued {{issue_notes}}"
        assert template.layout["text_bottom"]["text"] == ""
    other.refresh_from_db()
    assert other.layout["text_top"]["text"] == old


@pytest.mark.django_db
def test_layout_without_text_blocks_is_left_alone() -> None:
    DocumentTemplate.objects.create(
        target=DocumentTarget.CONFORMITY_DECLARATION_CS, layout={}
    )

    migration.migrate_layouts(django_apps, None)

    assert DocumentTemplate.objects.get().layout == {}
