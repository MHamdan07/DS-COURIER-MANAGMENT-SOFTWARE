from django.db import migrations


def seed_platform_data(apps, schema_editor):
    Currency = apps.get_model("platform", "Currency")
    Role = apps.get_model("platform", "Role")
    Permission = apps.get_model("platform", "Permission")
    RolePermission = apps.get_model("platform", "RolePermission")
    AlertType = apps.get_model("platform", "AlertType")
    Setting = apps.get_model("platform", "Setting")

    # 1. Currencies: Seed AED only (UAE company)
    aed, _ = Currency.objects.get_or_create(
        code="AED",
        defaults={
            "name": "UAE Dirham",
            "decimal_places": 2,
        },
    )

    # 2. System Roles
    roles_data = [
        ("super_admin", "Super Admin"),
        ("dispatcher", "Dispatcher"),
        ("ops_manager", "Operations Manager"),
        ("fleet_manager", "Fleet Manager"),
        ("workshop_manager", "Workshop Manager"),
        ("store_keeper", "Store Keeper"),
        ("finance_officer", "Finance Officer"),
        ("finance_manager", "Finance Manager"),
        ("management", "Management"),
        ("auditor", "Auditor"),
    ]
    roles_map = {}
    for code, name in roles_data:
        role, _ = Role.objects.get_or_create(
            code=code,
            defaults={"name": name, "is_system": True, "status": "active"},
        )
        roles_map[code] = role

    # 3. Permissions
    permissions_data = [
        ("platform:read", "platform", "read"),
        ("platform:write", "platform", "write"),
        ("users:read", "users", "read"),
        ("users:write", "users", "write"),
        ("audit:read", "audit", "read"),
        ("approvals:read", "approvals", "read"),
        ("approvals:write", "approvals", "write"),
        ("integrations:read", "integrations", "read"),
    ]
    perms_map = {}
    for code, module, action in permissions_data:
        perm, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perms_map[code] = perm

    # 4. Role Permissions
    # super_admin gets all permissions
    super_admin_role = roles_map["super_admin"]
    for perm in perms_map.values():
        RolePermission.objects.get_or_create(role=super_admin_role, permission=perm)

    # auditor permissions
    auditor_role = roles_map["auditor"]
    for p_code in [
        "platform:read",
        "users:read",
        "audit:read",
        "approvals:read",
        "integrations:read",
    ]:
        RolePermission.objects.get_or_create(
            role=auditor_role, permission=perms_map[p_code]
        )

    # management permissions
    management_role = roles_map["management"]
    for p_code in ["platform:read", "approvals:read"]:
        RolePermission.objects.get_or_create(
            role=management_role, permission=perms_map[p_code]
        )

    # 5. Alert Types
    alerts_data = [
        ("rrr_pending_approval", "RRR Pending Approval", "operations", "ops_manager"),
        ("job_awaiting_assignment", "Job Awaiting Assignment", "operations", "dispatcher"),
        ("delayed_dispatch", "Delayed Dispatch", "operations", "ops_manager"),
        ("vehicle_maintenance_overdue", "Vehicle Maintenance Overdue", "maintenance", "workshop_manager"),
        ("document_expiring", "Document Expiring", "fleet", "fleet_manager"),
        ("tracker_offline", "Tracker Offline", "tracking", "fleet_manager"),
        ("excessive_idling", "Excessive Idling", "tracking", "fleet_manager"),
        ("fuel_anomaly", "Fuel Anomaly", "fuel", "finance_officer"),
        ("expense_over_limit", "Expense Over Limit", "expense", "finance_officer"),
        ("trip_missing_information", "Trip Missing Information", "operations", "ops_manager"),
        ("vehicle_off_route", "Vehicle Off Route", "tracking", "fleet_manager"),
        ("invoice_pending_approval", "Invoice Pending Approval", "billing", "finance_manager"),
    ]
    for code, name, module, role_code in alerts_data:
        recipient_role = roles_map.get(role_code)
        AlertType.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "module": module,
                "recipient_role": recipient_role,
                "channels": ["web"],
                "is_enabled": True,
            },
        )

    # 6. Global Settings (UAE defaults)
    settings_data = [
        ("timezone", "Asia/Dubai"),
        ("date_format", "DD/MM/YYYY"),
        ("currency_code", "AED"),
        ("document_expiry_alert_days", 30),
    ]
    for key, val in settings_data:
        Setting.objects.get_or_create(
            company=None,
            setting_key=key,
            defaults={"setting_value": val},
        )


def rollback_platform_data(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("platform", "0002_audit_trigger"),
    ]

    operations = [
        migrations.RunPython(seed_platform_data, rollback_platform_data),
    ]
