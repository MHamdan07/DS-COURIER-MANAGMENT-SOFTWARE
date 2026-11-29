from django.db import migrations

PERMISSIONS_TO_REGISTER = [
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
    ("documents:read", "documents", "read"),
    ("documents:write", "documents", "write"),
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
    ("inventory:adjust", "inventory", "adjust"),
    ("tyres:read", "tyres", "read"),
    ("tyres:write", "tyres", "write"),
    ("assets:read", "assets", "read"),
    ("assets:write", "assets", "write"),
    # costs
    ("fuel:read", "fuel", "read"),
    ("fuel:write", "fuel", "write"),
    ("expenses:read", "expenses", "read"),
    ("expenses:write", "expenses", "write"),
    ("expenses:reconcile", "expenses", "reconcile"),
    ("advances:write", "advances", "write"),
    ("incentives:write", "incentives", "write"),
    ("cost_allocation:execute", "cost_allocation", "execute"),
    ("costs:allocate", "costs", "allocate"),
    # billing
    ("billing:read", "billing", "read"),
    ("billing:write", "billing", "write"),
    ("rates:read", "rates", "read"),
    ("rates:write", "rates", "write"),
    ("contracts:read", "contracts", "read"),
    ("contracts:write", "contracts", "write"),
    ("notes:write", "notes", "write"),
    # finance
    ("finance:read", "finance", "read"),
    ("finance:write", "finance", "write"),
    ("finance:configure", "finance", "configure"),
    ("finance:post", "finance", "post"),
    ("finance:close_period", "finance", "close_period"),
    # analytics
    ("analytics:read", "analytics", "read"),
    ("analytics:executive", "analytics", "executive"),
    ("analytics:configure", "analytics", "configure"),
    ("reports:read", "reports", "read"),
    ("reports:export", "reports", "export"),
    ("dashboards:read", "dashboards", "read"),
    ("dashboards:customize", "dashboards", "customize"),
    # crm (super_admin only)
    ("crm:read", "crm", "read"),
    ("crm:write", "crm", "write"),
    ("leads:create", "leads", "create"),
    ("leads:edit", "leads", "edit"),
    ("leads:assign", "leads", "assign"),
    ("followups:manage", "followups", "manage"),
]


def register_all_permissions_and_grant_super_admin(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    # 1. Register all permissions
    perm_map = {}
    for code, module, action in PERMISSIONS_TO_REGISTER:
        p, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_map[code] = p

    # 2. Assign every permission to super_admin
    super_admin = Role.objects.filter(code="super_admin").first()
    if super_admin:
        all_perms = Permission.objects.all()
        for p in all_perms:
            RolePermission.objects.get_or_create(role=super_admin, permission=p)

    # 3. Ensure both costs:allocate and cost_allocation:execute exist for finance_manager
    finance_mgr = Role.objects.filter(code="finance_manager").first()
    if finance_mgr:
        for code in ["costs:allocate", "cost_allocation:execute"]:
            if code in perm_map:
                RolePermission.objects.get_or_create(role=finance_mgr, permission=perm_map[code])


class Migration(migrations.Migration):

    dependencies = [
        ('platform', '0004_update_role_permissions_matrix'),
    ]

    operations = [
        migrations.RunPython(register_all_permissions_and_grant_super_admin, reverse_code=migrations.RunPython.noop),
    ]
