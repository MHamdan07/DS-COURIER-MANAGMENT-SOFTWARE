from django.db import migrations

STANDARD_DEPARTMENTS = [
    ("OPS", "Operations"),
    ("FLEET", "Fleet"),
    ("WRK", "Workshop"),
    ("STR", "Stores"),
    ("FIN", "Finance"),
    ("MGT", "Management"),
    ("AUD", "Audit"),
]


def seed_standard_departments(apps, schema_editor):
    Company = apps.get_model("platform", "Company")
    Department = apps.get_model("platform", "Department")

    for comp in Company.objects.all():
        for code, name in STANDARD_DEPARTMENTS:
            Department.objects.get_or_create(
                company=comp,
                code=code,
                defaults={"name": name, "status": "active"},
            )


class Migration(migrations.Migration):

    dependencies = [
        ('platform', '0005_ensure_all_permissions_registry'),
    ]

    operations = [
        migrations.RunPython(seed_standard_departments, reverse_code=migrations.RunPython.noop),
    ]
