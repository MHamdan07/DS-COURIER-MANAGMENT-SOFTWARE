from django.db import migrations


def seed_operations_data(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    Setting = apps.get_model("platform", "Setting")

    # 1. Operations Permissions
    permissions_data = [
        ("rrr:read", "rrr", "read"),
        ("rrr:write", "rrr", "write"),
        ("jobs:read", "jobs", "read"),
        ("jobs:write", "jobs", "write"),
        ("dispatch:write", "dispatch", "write"),
        ("trips:read", "trips", "read"),
        ("trips:write", "trips", "write"),
        ("trips:verify", "trips", "verify"),
        ("trips:override", "trips", "override"),
        ("exceptions:read", "exceptions", "read"),
        ("exceptions:write", "exceptions", "write"),
    ]
    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    all_ops_perms = list(perm_objs.keys())
    read_perms = ["rrr:read", "jobs:read", "trips:read", "exceptions:read"]

    role_perms_map = {
        "super_admin": all_ops_perms,
        "ops_manager": all_ops_perms,
        "dispatcher": [
            "rrr:read",
            "rrr:write",
            "jobs:read",
            "jobs:write",
            "dispatch:write",
            "trips:read",
            "trips:write",
            "exceptions:read",
            "exceptions:write",
        ],
        "fleet_manager": [
            "rrr:read",
            "jobs:read",
            "trips:read",
            "exceptions:read",
            "exceptions:write",
        ],
        "finance_officer": read_perms,
        "finance_manager": read_perms,
        "workshop_manager": ["trips:read"],
        "management": read_perms,
        "auditor": read_perms,
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 2. Seed global setting delay_grace_minutes = 30
    Setting.objects.update_or_create(
        company=None,
        setting_key="delay_grace_minutes",
        defaults={"setting_value": 30},
    )


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0002_triggers_and_constraints'),
        ('platform', '0003_seed_data'),
    ]

    operations = [
        migrations.RunPython(seed_operations_data, reverse_code=migrations.RunPython.noop),
    ]
