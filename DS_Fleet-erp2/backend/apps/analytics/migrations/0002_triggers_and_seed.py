from django.db import migrations

ATTACH_AUDIT_TRIGGERS_SQL = """
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY['kpi_definitions', 'targets'];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_row_change ON %I;', tbl);
        EXECUTE format('
            CREATE TRIGGER trg_audit_row_change
            AFTER INSERT OR UPDATE OR DELETE ON %I
            FOR EACH ROW
            EXECUTE FUNCTION audit_row_change();
        ', tbl);
    END LOOP;
END;
$$;
"""

REVERSE_AUDIT_TRIGGERS_SQL = """
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY['kpi_definitions', 'targets'];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_row_change ON %I;', tbl);
    END LOOP;
END;
$$;
"""


def seed_analytics_data(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    KPIDefinition = apps.get_model("analytics", "KPIDefinition")

    # 1. Permissions
    permissions_data = [
        ("analytics:read", "analytics", "read"),
        ("analytics:executive", "analytics", "executive"),
        ("analytics:configure", "analytics", "configure"),
    ]

    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    # 2. Role Permissions mapping
    role_perms_map = {
        "super_admin": ["analytics:read", "analytics:executive", "analytics:configure"],
        "management": ["analytics:read", "analytics:executive", "analytics:configure"],
        "finance_manager": ["analytics:read", "analytics:configure"],
        "finance_officer": ["analytics:read"],
        "ops_manager": ["analytics:read"],
        "fleet_manager": ["analytics:read"],
        "workshop_manager": ["analytics:read"],
        "auditor": ["analytics:read"],
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 3. Standard 14 KPI Definitions
    kpis = [
        (
            "revenue",
            "Revenue",
            "currency",
            "Total net billed revenue from operational trips and rental contracts",
        ),
        (
            "profit",
            "Profit",
            "currency",
            "Gross margin: total billed revenue minus direct operating costs and allocated overheads",
        ),
        (
            "revenue_per_km",
            "Revenue per Km",
            "currency_per_km",
            "Total revenue divided by total distance driven in kilometres",
        ),
        (
            "cost_per_km",
            "Cost per Km",
            "currency_per_km",
            "Total direct operating and overhead cost divided by total distance driven in kilometres",
        ),
        (
            "gross_margin_pct",
            "Gross Margin %",
            "percent",
            "Gross profit margin expressed as percentage of total revenue",
        ),
        (
            "profit_per_trip",
            "Profit per Trip",
            "currency",
            "Average gross margin realized per completed operational trip",
        ),
        (
            "fuel_cost_per_km",
            "Fuel Cost per Km",
            "currency_per_km",
            "Total fuel expense divided by total distance driven in kilometres",
        ),
        (
            "maintenance_cost_per_km",
            "Maintenance Cost per Km",
            "currency_per_km",
            "Total maintenance, repairs, parts, and tyre cost divided by total distance driven in kilometres",
        ),
        (
            "maintenance_cost",
            "Maintenance Cost",
            "currency",
            "Total direct expenditure on scheduled preventive maintenance and corrective workshop jobs",
        ),
        (
            "utilization_pct",
            "Vehicle Utilization %",
            "percent",
            "Number of active operating days divided by total calendar days in financial period",
        ),
        (
            "fuel_km_per_litre",
            "Fuel Economy (Km/L)",
            "km_per_litre",
            "Total distance driven in kilometres divided by total fuel consumed in litres",
        ),
        (
            "on_time_delivery_pct",
            "On-Time Delivery %",
            "percent",
            "Percentage of trips delivered on or before the requested customer delivery deadline",
        ),
        (
            "trips",
            "Trip Count",
            "count",
            "Total count of completed trips finalized in the financial period",
        ),
        (
            "km",
            "Total Distance (Km)",
            "count",
            "Total distance traversed across all trips in the financial period in kilometres",
        ),
    ]

    for code, name, unit, desc in kpis:
        KPIDefinition.objects.update_or_create(
            code=code,
            defaults={"name": name, "unit": unit, "description": desc},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0001_initial"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunSQL(
            sql=ATTACH_AUDIT_TRIGGERS_SQL,
            reverse_sql=REVERSE_AUDIT_TRIGGERS_SQL,
        ),
        migrations.RunPython(seed_analytics_data, reverse_code=migrations.RunPython.noop),
    ]
