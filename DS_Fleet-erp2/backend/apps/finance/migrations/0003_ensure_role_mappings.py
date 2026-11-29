from django.db import migrations


def ensure_role_mappings(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    permissions_data = [
        ("finance:read", "finance", "read"),
        ("finance:configure", "finance", "configure"),
        ("finance:post", "finance", "post"),
    ]

    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    role_perms_map = {
        "super_admin": ["finance:read", "finance:configure", "finance:post"],
        "finance_manager": ["finance:read", "finance:configure", "finance:post"],
        "finance_officer": ["finance:read", "finance:post"],
        "management": ["finance:read"],
        "auditor": ["finance:read"],
    }

    for role_code, codes in role_perms_map.items():
        role, _ = Role.objects.get_or_create(
            code=role_code,
            defaults={
                "name": role_code.replace("_", " ").title(),
                "status": "active",
            },
        )
        for c in codes:
            RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0002_triggers_and_permissions"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(ensure_role_mappings, reverse_code=migrations.RunPython.noop),
    ]
