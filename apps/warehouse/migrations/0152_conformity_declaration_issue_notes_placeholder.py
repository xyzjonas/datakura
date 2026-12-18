import re

from django.db import migrations

TARGETS = ("conformity_declaration_cs", "conformity_declaration_en")
BLOCKS = ("text_top", "text_bottom")

# "výdejkou č. {{issue_note_code}} dne {{issued_date}}" (the old default wording
# included) -> the list of all the issue notes of the customer order
_PAIR = re.compile(
    r"(?:výdejkou č\.\s*|issue note no\.\s*)?"
    r"\{\{\s*issue_note_code\s*\}\}[^{}]{0,20}?\{\{\s*issued_date\s*\}\}"
)
_CODE = re.compile(r"\{\{\s*issue_note_code\s*\}\}")
_DATE = re.compile(r"\{\{\s*issued_date\s*\}\}")


def rewrite(text: str) -> str:
    text = _PAIR.sub("{{issue_notes}}", text)
    text = _CODE.sub("{{issue_notes}}", text)
    return _DATE.sub("", text)


def migrate_layouts(apps, schema_editor):
    DocumentTemplate = apps.get_model("warehouse", "DocumentTemplate")
    for template in DocumentTemplate.objects.filter(target__in=TARGETS):
        layout = template.layout
        changed = False
        for name in BLOCKS:
            block = layout.get(name) if isinstance(layout, dict) else None
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                new = rewrite(block["text"])
                changed |= new != block["text"]
                block["text"] = new
        if changed:
            template.layout = layout
            template.save(update_fields=["layout"])


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0151_outbound_assignment_fk_live_unique"),
    ]

    operations = [
        migrations.RunPython(migrate_layouts, migrations.RunPython.noop),
    ]
