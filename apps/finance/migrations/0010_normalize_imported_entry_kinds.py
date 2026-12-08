from django.db import migrations


def normalize_entry_kinds(apps, schema_editor):
    entry_model = apps.get_model("finance", "FinancialEntry")
    entries = entry_model.objects.using(schema_editor.connection.alias)
    # Backups captured the displayed label for some read-only admin fields.
    # Restore only exact known labels and retain the original postings and values.
    for kind, label in entry_model._meta.get_field("kind").flatchoices:
        if kind != label:
            entries.filter(kind=label).update(kind=kind)


class Migration(migrations.Migration):
    dependencies = [("finance", "0009_vendor_archived_at_vendor_revision_manualmovement_and_more")]

    operations = [migrations.RunPython(normalize_entry_kinds, migrations.RunPython.noop)]
