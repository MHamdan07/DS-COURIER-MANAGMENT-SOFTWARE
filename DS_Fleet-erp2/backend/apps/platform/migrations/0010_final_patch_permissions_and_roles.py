"""
Migration 0010: Final Patch - Permission codes P2, role matrix P8,
self-approval flag P6, Dynamic Approval Rule fields P5,
and RolePermissionChangeLog for P1 audit trail.
"""

from django.db import migrations, models
import django.db.models.deletion
import uuid


# ---------------------------------------------------------------------------
# New permissions added in this patch (P2)
# ---------------------------------------------------------------------------
NEW_PERMISSIONS = [
    ("approvals:self_override", "approvals", "self_override"),
    ("customers:create", "customers", "create"),
    ("customers:finance_fields", "customers", "finance_fields"),
    ("vehicles:update_odometer", "vehicles", "update_odometer"),
    ("parts:issue", "parts", "issue"),
    ("tyres:manage", "tyres", "manage"),
    ("fuel:create", "fuel", "create"),
    ("trip_expenses:create", "trip_expenses", "create"),
    ("advances:issue", "advances", "issue"),
    ("contracts:create", "contracts", "create"),
    ("ratecards:create", "ratecards", "create"),
    ("ratecards:activate", "ratecards", "activate"),
]

# ---------------------------------------------------------------------------
# Full role-to-permissions matrix per P8 specification
# ---------------------------------------------------------------------------
ROLE_PERMISSIONS_MATRIX = {
    # super_admin: ALL (handled separately – gets every permission)
    "management": [
        # Read everything; Approvals read-only; NO Users & Roles write, NO Settings write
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
        # Read everything incl. Users & Roles, Settings, Audit Trail; NO Approvals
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
        "customers:read", "customers:create",  # NOT finance_fields, NOT activate
        "contracts:read", "contracts:create",
        "ratecards:create",  # NOT activate
        "locations:read", "fleet:read", "vendors:read",
        "rrr:read", "rrr:write",
        "jobs:read", "jobs:write",
        "dispatch:write",
        "trips:read", "trips:write", "trips:verify", "trips:override",
        "exceptions:read", "exceptions:write",
        "tracking:read",
        "expenses:read", "fuel:read",
        "rates:read",
        "analytics:read", "reports:read", "reports:export", "dashboards:read",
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
        "expenses:read", "trip_expenses:create",
        "trips:read",
        "dispatch:write",
        "maintenance:read",
        "analytics:read", "reports:read", "dashboards:read",
    ],
    "workshop_manager": [
        "approvals:read", "approvals:write",
        "maintenance:read", "maintenance:write",
        "tyres:read", "tyres:write", "tyres:manage",
        "inventory:read", "parts:issue",
        "fleet:read",
        "vendors:read",
        "analytics:read", "reports:read", "dashboards:read",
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
        "finance:read", "finance:write", "finance:post",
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


def seed_new_permissions_and_role_matrix(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    # 1. Create all new permission objects
    perm_map = {}
    for p in Permission.objects.all():
        perm_map[p.code] = p

    for code, module, action in NEW_PERMISSIONS:
        p, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_map[code] = p

    # Reload all perms after insertion
    for p in Permission.objects.all():
        perm_map[p.code] = p

    # 2. Super_admin gets ALL permissions (existing + new)
    super_admin = Role.objects.filter(code="super_admin").first()
    if super_admin:
        for p in Permission.objects.all():
            RolePermission.objects.get_or_create(role=super_admin, permission=p)

    # 3. Seed role matrix for all specified roles (full reset per role)
    for role_code, perm_codes in ROLE_PERMISSIONS_MATRIX.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        # Full reset: remove all existing permissions for this role, then re-grant
        RolePermission.objects.filter(role=role).delete()
        for code in perm_codes:
            perm = perm_map.get(code)
            if perm:
                RolePermission.objects.get_or_create(role=role, permission=perm)


def reverse_seed(apps, schema_editor):
    pass  # No-op: data migrations are not reversed


class Migration(migrations.Migration):

    dependencies = [
        ('platform', '0009_alter_userroleassignment_valid_from'),
    ]

    operations = [
        # P6: Add self_approved fields to ApprovalRequest
        migrations.AddField(
            model_name='approvalrequest',
            name='self_approved',
            field=models.BooleanField(
                default=False,
                help_text='True when super_admin self-approves via approvals:self_override.',
            ),
        ),
        migrations.AddField(
            model_name='approvalrequest',
            name='self_override_reason',
            field=models.TextField(
                blank=True,
                help_text='Mandatory reason when super_admin self-approves.',
                null=True,
            ),
        ),

        # P5: Add dynamic approver fields to ApprovalRule and ApprovalStep
        migrations.AddField(
            model_name='approvalrule',
            name='approver_type',
            field=models.CharField(
                choices=[('role', 'Role'), ('department', 'Department'), ('user', 'Specific User')],
                default='role',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='approvalrule',
            name='approver_role',
            field=models.ForeignKey(
                blank=True,
                db_column='approver_role_id',
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name='approval_rules',
                to='platform.role',
            ),
        ),
        migrations.AddField(
            model_name='approvalrule',
            name='approver_department',
            field=models.ForeignKey(
                blank=True,
                db_column='approver_department_id',
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name='approval_rules',
                to='platform.department',
            ),
        ),
        migrations.AddField(
            model_name='approvalrule',
            name='approver_user',
            field=models.ForeignKey(
                blank=True,
                db_column='approver_user_id',
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name='approval_rules',
                to='platform.user',
            ),
        ),
        migrations.AlterField(
            model_name='approvalstep',
            name='approver_role',
            field=models.ForeignKey(
                blank=True,
                db_column='approver_role_id',
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name='+',
                to='platform.role',
            ),
        ),

        # P1: RolePermissionChangeLog table for permission editor audit trail
        migrations.CreateModel(
            name='RolePermissionChangeLog',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.UUIDField(blank=True, null=True)),
                ('updated_by', models.UUIDField(blank=True, null=True)),
                ('role', models.ForeignKey(
                    'platform.Role',
                    on_delete=django.db.models.deletion.CASCADE,
                    db_column='role_id',
                    related_name='permission_change_logs',
                )),
                ('permission', models.ForeignKey(
                    'platform.Permission',
                    on_delete=django.db.models.deletion.CASCADE,
                    db_column='permission_id',
                    related_name='change_logs',
                )),
                ('changed_by', models.ForeignKey(
                    'platform.User',
                    null=True,
                    blank=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    db_column='changed_by',
                    related_name='+',
                )),
                ('action', models.CharField(
                    max_length=10,
                    choices=[('grant', 'Grant'), ('revoke', 'Revoke')],
                )),
                ('note', models.TextField(null=True, blank=True)),
            ],
            options={
                'db_table': 'role_permission_change_logs',
                'ordering': ['-created_at'],
            },
        ),

        # Seed new permissions (P2) and full role matrix (P8)
        migrations.RunPython(seed_new_permissions_and_role_matrix, reverse_code=reverse_seed),
    ]
