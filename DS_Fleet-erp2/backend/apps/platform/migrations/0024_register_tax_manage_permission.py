from django.db import migrations


def register_tax_manage_permission(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    p, _ = Permission.objects.get_or_create(
        code="tax:manage",
        defaults={"module": "tax", "action": "manage"},
    )

    for role_code in ["super_admin", "finance_manager"]:
        role = Role.objects.filter(code=role_code).first()
        if role:
            RolePermission.objects.get_or_create(role=role, permission=p)


class Migration(migrations.Migration):

    dependencies = [
        ('platform', '0023_remove_taxcode_chk_tax_codes_rate_and_more'),
    ]

    operations = [
        migrations.RunPython(register_tax_manage_permission, reverse_code=migrations.RunPython.noop),
    ]
