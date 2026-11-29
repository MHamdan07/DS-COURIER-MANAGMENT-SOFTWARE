from django.db import migrations


def seed_tracking_data(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    Setting = apps.get_model("platform", "Setting")

    # 1. Tracking permissions
    permissions_data = [
        ("tracking:read", "tracking", "read"),
        ("tracking:write", "tracking", "write"),
    ]
    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    # 2. Role → permission mapping
    role_perms_map = {
        "super_admin": ["tracking:read", "tracking:write"],
        "fleet_manager": ["tracking:read", "tracking:write"],
        "ops_manager": ["tracking:read", "tracking:write"],
        "dispatcher": ["tracking:read"],
        "management": ["tracking:read"],
        "auditor": ["tracking:read"],
    }
    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 3. Global tracking settings
    tracking_settings = [
        ("offline_minutes", 30),
        ("idle_minutes", 30),
        ("stationary_minutes", 30),
        ("km_mismatch_pct", 5),
        ("pickup_grace_minutes", 60),
        ("pickup_radius_m", 500),
        ("min_trip_movement_km", 1),
    ]
    for key, value in tracking_settings:
        Setting.objects.update_or_create(
            company=None,
            setting_key=key,
            defaults={"setting_value": value},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("tracking", "0002_audit_trigger_patch"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(seed_tracking_data, reverse_code=migrations.RunPython.noop),
    ]
