from django.db import migrations


def seed_billing_data(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    AlertType = apps.get_model("platform", "AlertType")

    # 1. Seed Permissions
    permissions_data = [
        ("billing:read", "billing", "read"),
        ("billing:write", "billing", "write"),
        ("notes:write", "billing", "write"),
    ]
    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    # 2. Map Permissions to Roles
    all_billing_perms = ["billing:read", "billing:write", "notes:write"]
    role_perms_map = {
        "super_admin": all_billing_perms,
        "finance_manager": all_billing_perms,
        "finance_officer": all_billing_perms,
        "ops_manager": ["billing:read"],
        "management": ["billing:read"],
        "auditor": ["billing:read"],
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 3. Ensure AlertType 'invoice_pending_approval' exists (get_or_create only if missing, no field updates)
    AlertType.objects.get_or_create(
        code="invoice_pending_approval",
        defaults={
            "name": "Invoice Pending Approval",
            "module": "billing",
            "channels": ["web"],
            "is_enabled": True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0002_triggers_and_constraints"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunPython(seed_billing_data, reverse_code=migrations.RunPython.noop),
    ]
