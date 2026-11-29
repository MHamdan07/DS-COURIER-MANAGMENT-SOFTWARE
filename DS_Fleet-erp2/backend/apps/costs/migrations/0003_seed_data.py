from django.db import migrations


def seed_costs_data(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    AlertType = apps.get_model("platform", "AlertType")
    Setting = apps.get_model("platform", "Setting")

    # 1. Seed Permissions
    permissions_data = [
        ("fuel:read", "costs", "read"),
        ("fuel:write", "costs", "write"),
        ("expenses:read", "costs", "read"),
        ("expenses:write", "costs", "write"),
        ("expenses:reconcile", "costs", "reconcile"),
        ("advances:write", "costs", "write"),
        ("incentives:write", "costs", "write"),
        ("cost_allocation:execute", "costs", "execute"),
    ]
    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    # 2. Map Permissions to Roles
    all_perms = list(perm_objs.keys())
    role_perms_map = {
        "super_admin": all_perms,
        "finance_manager": all_perms,
        "finance_officer": [
            "fuel:read",
            "expenses:read",
            "expenses:write",
            "expenses:reconcile",
            "advances:write",
            "incentives:write",
        ],
        "fleet_manager": [
            "fuel:read",
            "fuel:write",
            "expenses:read",
            "incentives:write",
        ],
        "ops_manager": [
            "fuel:read",
            "expenses:read",
            "incentives:write",
        ],
        "dispatcher": [
            "fuel:read",
            "expenses:read",
        ],
        "workshop_manager": [
            "expenses:read",
            "expenses:write",
        ],
        "management": [
            "fuel:read",
            "expenses:read",
        ],
        "auditor": [
            "fuel:read",
            "expenses:read",
        ],
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 3. Seed Alert Types
    fleet_role = Role.objects.filter(code="fleet_manager").first()
    fleet_role_id = fleet_role.id if fleet_role else None

    finance_role = Role.objects.filter(code="finance_officer").first()
    finance_role_id = finance_role.id if finance_role else None

    AlertType.objects.update_or_create(
        code="fuel_anomaly",
        defaults={
            "name": "Fuel Anomaly Detected",
            "module": "costs",
            "recipient_role_id": fleet_role_id,
            "channels": ["web"],
            "is_enabled": True,
        },
    )

    AlertType.objects.update_or_create(
        code="expense_over_limit",
        defaults={
            "name": "Expense Over Policy Limit",
            "module": "costs",
            "recipient_role_id": finance_role_id,
            "channels": ["web"],
            "is_enabled": True,
        },
    )

    # 4. Seed Global Settings
    settings_data = [
        ("fuel_anomaly_pct", 25),
        ("fuel_trailing_fills", 5),
        ("fuel_duplicate_window_minutes", 10),
        ("fuel_sensor_window_minutes", 120),
        ("fuel_sensor_tolerance_pct", 10),
    ]
    for key, val in settings_data:
        Setting.objects.get_or_create(
            company=None,
            setting_key=key,
            defaults={"setting_value": val},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("costs", "0002_triggers_and_constraints"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(seed_costs_data, reverse_code=migrations.RunPython.noop),
    ]
