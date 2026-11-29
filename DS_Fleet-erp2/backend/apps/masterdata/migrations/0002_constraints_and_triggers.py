from django.db import migrations


ADD_CONSTRAINTS_AND_TRIGGERS_SQL = """
-- 1. Vehicle attachments exclusion constraints (no temporal overlap for same trailer or prime mover)
ALTER TABLE vehicle_attachments
    DROP CONSTRAINT IF EXISTS uq_vehicle_attachments_trailer_period;
ALTER TABLE vehicle_attachments
    ADD CONSTRAINT uq_vehicle_attachments_trailer_period EXCLUDE USING gist (
        trailer_id WITH =,
        tstzrange(attached_at, coalesce(detached_at, 'infinity'::timestamptz), '[)') WITH &&
    );

ALTER TABLE vehicle_attachments
    DROP CONSTRAINT IF EXISTS uq_vehicle_attachments_pm_period;
ALTER TABLE vehicle_attachments
    ADD CONSTRAINT uq_vehicle_attachments_pm_period EXCLUDE USING gist (
        prime_mover_id WITH =,
        tstzrange(attached_at, coalesce(detached_at, 'infinity'::timestamptz), '[)') WITH &&
    );

-- 2. Driver assignments exclusion constraint (no overlapping assignment period for same driver)
ALTER TABLE driver_assignments
    DROP CONSTRAINT IF EXISTS uq_driver_assignments_period;
ALTER TABLE driver_assignments
    ADD CONSTRAINT uq_driver_assignments_period EXCLUDE USING gist (
        driver_id WITH =,
        tstzrange(assigned_from, coalesce(assigned_to, 'infinity'::timestamptz), '[)') WITH &&
    );

-- 3. Rate cards exclusion constraint (no overlapping active date range for same contract)
ALTER TABLE rate_cards
    DROP CONSTRAINT IF EXISTS uq_rate_cards_active_period;
ALTER TABLE rate_cards
    ADD CONSTRAINT uq_rate_cards_active_period EXCLUDE USING gist (
        contract_id WITH =,
        daterange(valid_from, coalesce(valid_to, 'infinity'::date), '[]') WITH &&
    ) WHERE (status = 'active');

-- 4. Attach audit_row_change() trigger to all 19 master data tables
DO $$
DECLARE
    tbl text;
    master_tables text[] := ARRAY[
        'vehicle_types', 'cities', 'vendors', 'document_types', 'documents',
        'tracker_devices', 'vehicles', 'vehicle_attachments', 'drivers',
        'driver_licenses', 'driver_assignments', 'customers', 'customer_contacts',
        'locations', 'routes', 'contracts', 'rate_cards', 'rate_card_lines', 'incidents'
    ];
BEGIN
    FOREACH tbl IN ARRAY master_tables LOOP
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

REVERT_CONSTRAINTS_AND_TRIGGERS_SQL = """
ALTER TABLE vehicle_attachments DROP CONSTRAINT IF EXISTS uq_vehicle_attachments_trailer_period;
ALTER TABLE vehicle_attachments DROP CONSTRAINT IF EXISTS uq_vehicle_attachments_pm_period;
ALTER TABLE driver_assignments DROP CONSTRAINT IF EXISTS uq_driver_assignments_period;
ALTER TABLE rate_cards DROP CONSTRAINT IF EXISTS uq_rate_cards_active_period;

DO $$
DECLARE
    tbl text;
    master_tables text[] := ARRAY[
        'vehicle_types', 'cities', 'vendors', 'document_types', 'documents',
        'tracker_devices', 'vehicles', 'vehicle_attachments', 'drivers',
        'driver_licenses', 'driver_assignments', 'customers', 'customer_contacts',
        'locations', 'routes', 'contracts', 'rate_cards', 'rate_card_lines', 'incidents'
    ];
BEGIN
    FOREACH tbl IN ARRAY master_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_%I ON %I;', tbl, tbl);
    END LOOP;
END;
$$;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0002_audit_trigger"),
        ("masterdata", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=ADD_CONSTRAINTS_AND_TRIGGERS_SQL,
            reverse_sql=REVERT_CONSTRAINTS_AND_TRIGGERS_SQL,
        ),
    ]
