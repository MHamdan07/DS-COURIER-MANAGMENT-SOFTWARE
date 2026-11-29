from django.db import migrations


ALL_PERMISSIONS = [
    # platform
    ("platform:read", "platform", "read"),
    ("platform:write", "platform", "write"),
    ("users:read", "users", "read"),
    ("users:write", "users", "write"),
    ("audit:read", "audit", "read"),
    ("approvals:read", "approvals", "read"),
    ("approvals:write", "approvals", "write"),
    ("integrations:read", "integrations", "read"),
    ("integrations:write", "integrations", "write"),
    # masterdata
    ("customers:read", "customers", "read"),
    ("customers:write", "customers", "write"),
    ("vendors:read", "vendors", "read"),
    ("vendors:write", "vendors", "write"),
    ("fleet:read", "fleet", "read"),
    ("fleet:write", "fleet", "write"),
    ("locations:read", "locations", "read"),
    ("locations:write", "locations", "write"),
    # operations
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
    # tracking
    ("tracking:read", "tracking", "read"),
    ("tracking:write", "tracking", "write"),
    # maintenance
    ("maintenance:read", "maintenance", "read"),
    ("maintenance:write", "maintenance", "write"),
    ("inventory:read", "inventory", "read"),
    ("inventory:write", "inventory", "write"),
    ("tyres:read", "tyres", "read"),
    ("tyres:write", "tyres", "write"),
    # costs
    ("fuel:read", "fuel", "read"),
    ("fuel:write", "fuel", "write"),
    ("expenses:read", "expenses", "read"),
    ("expenses:write", "expenses", "write"),
    ("cost_allocation:execute", "cost_allocation", "execute"),
    ("costs:allocate", "costs", "allocate"),
    # billing
    ("billing:read", "billing", "read"),
    ("billing:write", "billing", "write"),
    ("rates:read", "rates", "read"),
    ("rates:write", "rates", "write"),
    ("contracts:read", "contracts", "read"),
    ("contracts:write", "contracts", "write"),
    # finance
    ("finance:read", "finance", "read"),
    ("finance:write", "finance", "write"),
    ("finance:post", "finance", "post"),
    ("finance:close_period", "finance", "close_period"),
    # analytics
    ("analytics:read", "analytics", "read"),
    ("reports:read", "reports", "read"),
    ("reports:export", "reports", "export"),
    ("dashboards:read", "dashboards", "read"),
    ("dashboards:customize", "dashboards", "customize"),
]


def update_role_permissions(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    # 1. Ensure all 57 permission codes exist in the registry
    perm_objs = {}
    for code, module, action in ALL_PERMISSIONS:
        p, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    all_perm_codes = list(perm_objs.keys())

    # 2. super_admin has every permission code
    super_admin = Role.objects.filter(code="super_admin").first()
    if super_admin:
        for code in all_perm_codes:
            RolePermission.objects.get_or_create(role=super_admin, permission=perm_objs[code])

    # 3. ops_manager additions
    # Must have: rrr, jobs, dispatch, trips, exceptions, approvals read+write, vendors:read, platform:read, etc.
    ops_manager_codes = [
        "rrr:read", "rrr:write",
        "jobs:read", "jobs:write",
        "dispatch:write",
        "trips:read", "trips:write", "trips:verify", "trips:override",
        "exceptions:read", "exceptions:write",
        "approvals:read", "approvals:write",
        "customers:read", "locations:read", "fleet:read", "vendors:read",
        "tracking:read",
        "maintenance:read",
        "fuel:read", "expenses:read",
        "platform:read",
        "rates:read", "contracts:read",
        "analytics:read", "reports:read", "dashboards:read",
    ]
    ops_manager = Role.objects.filter(code="ops_manager").first()
    if ops_manager:
        for code in ops_manager_codes:
            if code in perm_objs:
                RolePermission.objects.get_or_create(role=ops_manager, permission=perm_objs[code])

    # 4. Signatory / Manager roles approval access
    manager_roles_approval = ["finance_manager", "fleet_manager", "workshop_manager", "management"]
    for r_code in manager_roles_approval:
        role = Role.objects.filter(code=r_code).first()
        if role:
            for code in ["approvals:read", "approvals:write"]:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[code])

    # 5. Finance manager cost allocation alias
    finance_mgr = Role.objects.filter(code="finance_manager").first()
    if finance_mgr:
        for code in ["costs:allocate", "cost_allocation:execute"]:
            RolePermission.objects.get_or_create(role=finance_mgr, permission=perm_objs[code])


class Migration(migrations.Migration):

    dependencies = [
        ('platform', '0003_seed_data'),
    ]

    operations = [
        migrations.RunPython(update_role_permissions, reverse_code=migrations.RunPython.noop),
    ]
