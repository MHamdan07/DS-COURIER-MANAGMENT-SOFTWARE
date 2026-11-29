# Generated for Issue #66: Add canonical keys drivers:read and drivers:write to registry and roles

from django.db import migrations


def sync_drivers_roles_and_permissions(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    drivers_perms = [
        ("drivers:read", "drivers", "read"),
        ("drivers:write", "drivers", "write"),
    ]

    created_perms = {}
    for code, module, action in drivers_perms:
        perm, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        created_perms[code] = perm

    # Defaults for drivers:read:
    # super_admin, management, ops_manager, dispatcher, fleet_manager, auditor, workshop_manager
    read_roles = [
        "super_admin",
        "management",
        "ops_manager",
        "dispatcher",
        "fleet_manager",
        "auditor",
        "workshop_manager",
    ]
    read_perm = created_perms["drivers:read"]
    for role_code in read_roles:
        role = Role.objects.filter(code=role_code).first()
        if role:
            RolePermission.objects.get_or_create(role=role, permission=read_perm)

    # Defaults for drivers:write:
    # super_admin, ops_manager, fleet_manager
    write_roles = [
        "super_admin",
        "ops_manager",
        "fleet_manager",
    ]
    write_perm = created_perms["drivers:write"]
    for role_code in write_roles:
        role = Role.objects.filter(code=role_code).first()
        if role:
            RolePermission.objects.get_or_create(role=role, permission=write_perm)


def reverse_drivers_roles_and_permissions(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0018_userroleassignment_uniq_user_role_scope"),
    ]

    operations = [
        migrations.RunPython(
            sync_drivers_roles_and_permissions,
            reverse_drivers_roles_and_permissions,
        ),
    ]
