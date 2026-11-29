from django.db import migrations


def seed_service_categories(apps, schema_editor):
    """Seed the 7 standard SOW service categories."""
    ServiceCategory = apps.get_model("maintenance", "ServiceCategory")

    categories = [
        ("SC-PREV", "Preventive"),
        ("SC-CORR", "Corrective"),
        ("SC-ACCR", "Accident Repair"),
        ("SC-BRKD", "Breakdown"),
        ("SC-TYRE", "Tyres"),
        ("SC-ELEC", "Electrical"),
        ("SC-BODY", "Body Work"),
    ]

    for code, name in categories:
        ServiceCategory.objects.update_or_create(
            code=code,
            defaults={"name": name},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("maintenance", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(seed_service_categories, reverse_code=migrations.RunPython.noop),
    ]
