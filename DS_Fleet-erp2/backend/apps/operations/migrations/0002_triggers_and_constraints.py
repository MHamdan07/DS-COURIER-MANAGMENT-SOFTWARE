from django.db import migrations


ATTACH_AUDIT_TRIGGERS_SQL = """
-- Attach audit_row_change() trigger to all 10 operations tables
DO $$
DECLARE
    tbl text;
    ops_tables text[] := ARRAY[
        'rrrs', 'rrr_lines', 'jobs', 'job_charges', 'job_communications',
        'dispatches', 'trips', 'trip_readings', 'trip_events', 'exceptions'
    ];
BEGIN
    FOREACH tbl IN ARRAY ops_tables LOOP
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
    ops_tables text[] := ARRAY[
        'rrrs', 'rrr_lines', 'jobs', 'job_charges', 'job_communications',
        'dispatches', 'trips', 'trip_readings', 'trip_events', 'exceptions'
    ];
BEGIN
    FOREACH tbl IN ARRAY ops_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_%I ON %I;', tbl, tbl);
    END LOOP;
END;
$$;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('operations', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=ATTACH_AUDIT_TRIGGERS_SQL,
            reverse_sql=REVERSE_AUDIT_TRIGGERS_SQL,
        ),
    ]
