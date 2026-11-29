"""
Migration 0011: Regression Patch - Correct default role matrix,
clean up permission registry module grouping, and align role permissions.
"""

from django.db import migrations


CORRECTED_ROLE_PERMISSIONS_MATRIX = {
    "management": [
        "customers:read", "vendors:read", "fleet:read", "locations:read",
        "documents:read",
        "rrr:read", "jobs:read", "trips:read", "exceptions:read",
        "tracking:read",
        "maintenance:read", "inventory:read", "tyres:read", "assets:read",
        "fuel:read", "expenses:read",
        "billing:read", "rates:read", "contracts:read",
        "finance:read",
        "analytics:read", "analytics:executive", "reports:read", "reports:export",
        "dashboards:read",
        "audit:read",
        "approvals:read",
    ],
    "auditor": [
        "platform:read",
        "users:read",
        "customers:read", "vendors:read", "fleet:read", "locations:read",
        "documents:read",
        "rrr:read", "jobs:read", "trips:read", "exceptions:read",
        "tracking:read",
        "maintenance:read", "inventory:read", "tyres:read", "assets:read",
        "fuel:read", "expenses:read",
        "billing:read", "rates:read", "contracts:read",
        "finance:read",
        "analytics:read", "reports:read", "reports:export",
        "dashboards:read",
        "audit:read",
        "integrations:read",
    ],
    "ops_manager": [
        "approvals:read", "approvals:write",
        "customers:read", "customers:create",
        "contracts:read", "contracts:create",
        "ratecards:create",
        "locations:read", "fleet:read",
        "rrr:read", "rrr:write",
        "jobs:read", "jobs:write",
        "dispatch:write",
        "trips:read", "trips:write", "trips:verify", "trips:override",
        "exceptions:read", "exceptions:write",
        "tracking:read",
        "expenses:read", "fuel:read",
        "rates:read",
        "reports:read", "reports:export", "dashboards:read",
    ],
    "dispatcher": [
        "jobs:read", "jobs:write",
        "dispatch:write",
        "trips:read", "trips:write",
        "exceptions:read", "exceptions:write",
        "locations:read",
        "fleet:read",
        "tracking:read", "tracking:write",
        "trip_expenses:create",
        "fuel:create",
        "advances:issue",
    ],
    "fleet_manager": [
        "approvals:read", "approvals:write",
        "fleet:read", "fleet:write",
        "vehicles:update_odometer",
        "tracking:read", "tracking:write",
        "tyres:read",
        "fuel:read", "fuel:create",
        "expenses:read",
        "trips:read",
        "maintenance:read",
        "reports:read", "dashboards:read",
    ],
    "workshop_manager": [
        "approvals:read", "approvals:write",
        "maintenance:read", "maintenance:write",
        "tyres:read", "tyres:write", "tyres:manage",
        "inventory:read", "parts:issue",
        "fleet:read",
        "vendors:read",
        "reports:read", "dashboards:read",
    ],
    "store_keeper": [
        "inventory:read", "inventory:write", "inventory:adjust", "parts:issue",
        "vendors:read",
        "maintenance:read",
        "tyres:read",
    ],
    "finance_officer": [
        "customers:read",
        "jobs:read", "trips:read",
        "expenses:read", "expenses:write", "expenses:reconcile",
        "fuel:read", "fuel:write",
        "advances:write", "advances:issue",
        "billing:read", "billing:write",
        "rates:read",
        "contracts:read",
        "finance:read", "finance:write",
        "vendors:read",
        "analytics:read", "reports:read", "reports:export", "dashboards:read",
    ],
    "finance_manager": [
        "approvals:read", "approvals:write",
        "customers:read", "customers:create", "customers:finance_fields",
        "contracts:read", "contracts:create",
        "ratecards:create", "ratecards:activate",
        "jobs:read", "trips:read",
        "expenses:read", "expenses:write", "expenses:reconcile",
        "fuel:read", "fuel:write",
        "advances:write", "advances:issue",
        "cost_allocation:execute", "costs:allocate",
        "billing:read", "billing:write",
        "rates:read", "rates:write",
        "finance:read", "finance:write", "finance:configure",
        "finance:post", "finance:close_period",
        "vendors:read", "vendors:write",
        "analytics:read", "analytics:configure",
        "reports:read", "reports:export", "dashboards:read",
    ],
}


def sync_role_matrix_and_permission_modules(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    # 1. Clean up permission modules grouping (item #36)
    # Fuel module
    Permission.objects.filter(code__in=["fuel:read", "fuel:write", "fuel:create"]).update(module="fuel")
    # Expenses module
    Permission.objects.filter(code__in=["expenses:read", "expenses:write", "expenses:reconcile", "trip_expenses:create"]).update(module="expenses")

    perm_map = {p.code: p for p in Permission.objects.all()}

    # 2. Update each system role's permissions
    for role_code, desired_perm_codes in CORRECTED_ROLE_PERMISSIONS_MATRIX.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue

        existing_perm_codes = set(
            RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
        )
        desired_set = set(desired_perm_codes)

        # Permissions to add
        to_add = desired_set - existing_perm_codes
        for pcode in to_add:
            p_obj = perm_map.get(pcode)
            if p_obj:
                RolePermission.objects.get_or_create(role=role, permission=p_obj)

        # Permissions to remove
        to_remove = existing_perm_codes - desired_set
        if to_remove:
            RolePermission.objects.filter(role=role, permission__code__in=to_remove).delete()

    # 3. Super admin gets all permissions
    super_admin_role = Role.objects.filter(code="super_admin").first()
    if super_admin_role:
        for p_obj in Permission.objects.all():
            RolePermission.objects.get_or_create(role=super_admin_role, permission=p_obj)


def reverse_sync(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0010_final_patch_permissions_and_roles"),
    ]

    operations = [
        migrations.RunPython(
            sync_role_matrix_and_permission_modules,
            reverse_code=reverse_sync,
        ),
    ]
