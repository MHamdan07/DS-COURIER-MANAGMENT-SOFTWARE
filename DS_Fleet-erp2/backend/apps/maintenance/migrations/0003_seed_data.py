from django.db import migrations


def seed_maintenance_data(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    AlertType = apps.get_model("platform", "AlertType")
    PartCategory = apps.get_model("maintenance", "PartCategory")

    # 1. Seed Permissions
    permissions_data = [
        ("maintenance:read", "maintenance", "read"),
        ("maintenance:write", "maintenance", "write"),
        ("inventory:read", "inventory", "read"),
        ("inventory:write", "inventory", "write"),
        ("inventory:adjust", "inventory", "adjust"),
        ("tyres:read", "tyres", "read"),
        ("tyres:write", "tyres", "write"),
        ("assets:read", "assets", "read"),
        ("assets:write", "assets", "write"),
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
    all_read = ["maintenance:read", "inventory:read", "tyres:read", "assets:read"]

    role_perms_map = {
        "super_admin": all_perms,
        "workshop_manager": [
            "maintenance:read",
            "maintenance:write",
            "inventory:read",
            "inventory:write",
            "inventory:adjust",
            "tyres:read",
            "tyres:write",
            "assets:read",
        ],
        "store_keeper": [
            "inventory:read",
            "inventory:write",
            "maintenance:read",
            "tyres:read",
        ],
        "fleet_manager": [
            "maintenance:read",
            "maintenance:write",
            "inventory:read",
            "tyres:read",
            "assets:read",
        ],
        "finance_officer": all_read,
        "finance_manager": [
            "maintenance:read",
            "inventory:read",
            "tyres:read",
            "assets:read",
            "assets:write",
        ],
        "dispatcher": ["maintenance:read"],
        "ops_manager": ["maintenance:read"],
        "management": all_read,
        "auditor": all_read,
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 3. Seed Alert Type 'maintenance_due'
    workshop_role = Role.objects.filter(code="workshop_manager").first()
    recipient_role_id = workshop_role.id if workshop_role else None

    AlertType.objects.update_or_create(
        code="maintenance_due",
        defaults={
            "name": "Maintenance Due",
            "module": "maintenance",
            "recipient_role_id": recipient_role_id,
            "channels": ["web"],
            "is_enabled": True,
        },
    )

    # Note 2: 'vehicle_maintenance_overdue' already exists from Stage 1 — do not re-create or update
    AlertType.objects.get_or_create(
        code="vehicle_maintenance_overdue",
        defaults={
            "name": "Vehicle Maintenance Overdue",
            "module": "maintenance",
            "recipient_role_id": recipient_role_id,
            "channels": ["web"],
            "is_enabled": True,
        },
    )

    # 4. Seed Part Categories
    part_categories_data = [
        ("CAT-PM", "Prime Mover Parts", "prime_mover_parts"),
        ("CAT-TR", "Trailer Parts", "trailer_parts"),
        ("CAT-TY", "Tyres & Tubes", "tyres"),
        ("CAT-CN", "Consumables & Lubricants", "consumables"),
        ("CAT-SP", "Spare Parts & Hardware", "spare_parts"),
        ("CAT-SC", "Scrap Materials", "scrap"),
    ]

    for code, name, group in part_categories_data:
        PartCategory.objects.update_or_create(
            code=code,
            defaults={"name": name, "category_group": group},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("maintenance", "0002_triggers_and_constraints"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(seed_maintenance_data, reverse_code=migrations.RunPython.noop),
    ]
