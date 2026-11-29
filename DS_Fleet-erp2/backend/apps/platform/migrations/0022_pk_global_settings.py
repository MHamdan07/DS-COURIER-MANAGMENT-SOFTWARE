from django.db import migrations


def apply_pk_global_settings(apps, schema_editor):
    Setting = apps.get_model("platform", "Setting")
    Currency = apps.get_model("platform", "Currency")

    # 1. Ensure PKR currency exists
    Currency.objects.get_or_create(
        code="PKR",
        defaults={
            "name": "Pakistani Rupee",
            "decimal_places": 2,
        },
    )

    # 2. Update global currency_code setting -> PKR
    Setting.objects.update_or_create(
        company=None,
        setting_key="currency_code",
        defaults={"setting_value": "PKR"},
    )

    # 3. Update global timezone setting -> Asia/Karachi
    Setting.objects.update_or_create(
        company=None,
        setting_key="timezone",
        defaults={"setting_value": "Asia/Karachi"},
    )


def rollback_pk_global_settings(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("platform", "0021_company_bank_fields"),
    ]

    operations = [
        migrations.RunPython(apply_pk_global_settings, rollback_pk_global_settings),
    ]
