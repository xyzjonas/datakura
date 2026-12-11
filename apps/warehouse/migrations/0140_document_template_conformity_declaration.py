from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("warehouse", "0139_document_template_dimensional_report"),
    ]

    operations = [
        migrations.AlterField(
            model_name="documenttemplate",
            name="target",
            field=models.CharField(
                choices=[
                    ("goods_receipt", "Příjemka"),
                    ("issue_note", "Výdejka"),
                    ("outbound_order", "Objednávka (OP)"),
                    ("delivery_note", "Dodací list"),
                    ("outbound_invoice", "Faktura vydaná"),
                    ("offer", "Nabídka"),
                    ("credit_note_issued", "Dobropis vydaný"),
                    ("credit_note_received", "Dobropis přijatý"),
                    ("dimensional_report_cs", "Rozměrový protokol (CS)"),
                    ("dimensional_report_en", "Dimensional report (EN)"),
                    ("conformity_declaration_cs", "Prohlášení o shodě (CS)"),
                    ("conformity_declaration_en", "Declaration of conformity (EN)"),
                ],
                max_length=32,
                unique=True,
            ),
        ),
    ]
