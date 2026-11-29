from django.db import migrations


ATTACH_AUDIT_TRIGGERS_SQL = """
-- Attach audit_row_change() trigger to 21 maintenance tables (all except stock_balances)
DO $$
DECLARE
    tbl text;
    maint_tables text[] := ARRAY[
        'service_categories', 'workshops', 'workshop_capabilities', 'maintenance_plans',
        'maintenance_schedules', 'maintenance_jobs', 'maintenance_labour',
        'maintenance_external_services', 'part_categories', 'parts', 'stock_locations',
        'requisitions', 'requisition_lines', 'purchase_requests',
        'purchase_request_lines', 'stock_movements', 'tyres', 'tyre_fitments',
        'tyre_retreads', 'vehicle_asset_book', 'depreciation_entries'
    ];
BEGIN
    FOREACH tbl IN ARRAY maint_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_%I ON %I;', tbl, tbl);
        EXECUTE format('
            CREATE TRIGGER trg_audit_%I
            AFTER INSERT OR UPDATE OR DELETE ON %I
            FOR EACH ROW EXECUTE FUNCTION audit_row_change();
        ', tbl, tbl);
    END LOOP;
END;
$$;
"""

REVERSE_AUDIT_TRIGGERS_SQL = """
DO $$
DECLARE
    tbl text;
    maint_tables text[] := ARRAY[
        'service_categories', 'workshops', 'workshop_capabilities', 'maintenance_plans',
        'maintenance_schedules', 'maintenance_jobs', 'maintenance_labour',
        'maintenance_external_services', 'part_categories', 'parts', 'stock_locations',
        'requisitions', 'requisition_lines', 'purchase_requests',
        'purchase_request_lines', 'stock_movements', 'tyres', 'tyre_fitments',
        'tyre_retreads', 'vehicle_asset_book', 'depreciation_entries'
    ];
BEGIN
    FOREACH tbl IN ARRAY maint_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_%I ON %I;', tbl, tbl);
    END LOOP;
END;
$$;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("maintenance", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=ATTACH_AUDIT_TRIGGERS_SQL,
            reverse_sql=REVERSE_AUDIT_TRIGGERS_SQL,
        ),
    ]
