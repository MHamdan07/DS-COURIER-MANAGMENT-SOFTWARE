from django.db import migrations


ATTACH_AUDIT_SQL = """
-- Attach audit_row_change trigger to geofences and route_corridor_points only
DO $$
DECLARE
    tbl text;
    tracking_audit_tables text[] := ARRAY['geofences', 'route_corridor_points'];
BEGIN
    FOREACH tbl IN ARRAY tracking_audit_tables LOOP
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

DETACH_AUDIT_SQL = """
DO $$
DECLARE
    tbl text;
    tracking_audit_tables text[] := ARRAY['geofences', 'route_corridor_points'];
BEGIN
    FOREACH tbl IN ARRAY tracking_audit_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_row_change ON %I;', tbl);
    END LOOP;
END;
$$;
"""

# Patch audit_row_change() to skip noisy tracker-only updates on vehicles and trips.
# The guard is inserted just after TG_OP = 'UPDATE' is identified, before the main logic.
PATCH_AUDIT_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION audit_row_change()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    row_json jsonb;
    v_entity_id uuid := NULL;
    v_company_id uuid := NULL;
    v_branch_id uuid := NULL;
    v_action text;
    v_user_id uuid := NULL;
    v_raw_user text;
    v_ip text := NULL;
    raw_ip text;
    v_changed_keys text[];
    v_noisy_keys text[];
BEGIN
    IF TG_OP = 'DELETE' THEN
        row_json := to_jsonb(OLD);
        v_action := 'delete';
    ELSIF TG_OP = 'UPDATE' THEN
        row_json := to_jsonb(NEW);
        v_action := 'update';

        -- ── Tracker noise suppression ─────────────────────────────────────
        -- Skip audit rows when only tracking-internal columns changed on
        -- vehicles (last_latitude, last_longitude, last_location_at) or on
        -- trips (tracker_distance_km). updated_at / updated_by are always
        -- excluded from the "meaningful change" check.
        SELECT array_agg(key) INTO v_changed_keys
        FROM (
            SELECT key
            FROM jsonb_each(to_jsonb(NEW))
            WHERE to_jsonb(NEW)->>key IS DISTINCT FROM to_jsonb(OLD)->>key
        ) changed;

        IF TG_TABLE_NAME = 'vehicles' THEN
            v_noisy_keys := ARRAY[
                'last_latitude', 'last_longitude', 'last_location_at',
                'updated_at', 'updated_by'
            ];
            IF v_changed_keys <@ v_noisy_keys OR v_changed_keys IS NULL THEN
                RETURN NULL;
            END IF;
        END IF;

        IF TG_TABLE_NAME = 'trips' THEN
            v_noisy_keys := ARRAY['tracker_distance_km', 'updated_at', 'updated_by'];
            IF v_changed_keys <@ v_noisy_keys OR v_changed_keys IS NULL THEN
                RETURN NULL;
            END IF;
        END IF;
        -- ─────────────────────────────────────────────────────────────────

    ELSE
        row_json := to_jsonb(NEW);
        v_action := 'create';
    END IF;

    -- Extract entity_id
    IF row_json ? 'id' AND row_json->>'id' IS NOT NULL THEN
        BEGIN
            v_entity_id := (row_json->>'id')::uuid;
        EXCEPTION WHEN OTHERS THEN
            v_entity_id := NULL;
        END;
    END IF;

    -- Extract company_id (for companies table, row itself is the company)
    IF TG_TABLE_NAME = 'companies' THEN
        v_company_id := v_entity_id;
    ELSIF row_json ? 'company_id' AND row_json->>'company_id' IS NOT NULL THEN
        BEGIN
            v_company_id := (row_json->>'company_id')::uuid;
        EXCEPTION WHEN OTHERS THEN
            v_company_id := NULL;
        END;
    END IF;

    -- Extract branch_id
    IF row_json ? 'branch_id' AND row_json->>'branch_id' IS NOT NULL THEN
        BEGIN
            v_branch_id := (row_json->>'branch_id')::uuid;
        EXCEPTION WHEN OTHERS THEN
            v_branch_id := NULL;
        END;
    END IF;

    -- Read acting user from current_setting('app.user_id', true)
    BEGIN
        v_raw_user := current_setting('app.user_id', true);
        IF v_raw_user IS NOT NULL AND trim(v_raw_user) <> '' THEN
            v_user_id := v_raw_user::uuid;
        END IF;
    EXCEPTION WHEN OTHERS THEN
        v_user_id := NULL;
    END;

    -- Resolve IP safely
    BEGIN
        raw_ip := current_setting('request.headers', true)::json->>'x-forwarded-for';
        IF raw_ip IS NOT NULL AND trim(raw_ip) <> '' THEN
            v_ip := trim(split_part(raw_ip, ',', 1));
        END IF;
    EXCEPTION WHEN OTHERS THEN
        v_ip := NULL;
    END;

    IF v_ip IS NULL THEN
        BEGIN
            v_ip := inet_client_addr()::text;
        EXCEPTION WHEN OTHERS THEN
            v_ip := NULL;
        END;
    END IF;

    INSERT INTO audit_logs (
        id,
        company_id,
        branch_id,
        user_id,
        action,
        entity_type,
        entity_id,
        old_values,
        new_values,
        ip_address,
        created_at,
        updated_at
    ) VALUES (
        gen_random_uuid(),
        v_company_id,
        v_branch_id,
        v_user_id,
        v_action,
        TG_TABLE_NAME,
        v_entity_id,
        CASE WHEN TG_OP IN ('UPDATE', 'DELETE') THEN to_jsonb(OLD) ELSE NULL END,
        CASE WHEN TG_OP IN ('INSERT', 'UPDATE') THEN to_jsonb(NEW) ELSE NULL END,
        v_ip,
        now(),
        now()
    );

    RETURN NULL;
END;
$$;
"""

REVERSE_PATCH_SQL = """
-- Revert to original audit_row_change() without noise suppression.
CREATE OR REPLACE FUNCTION audit_row_change()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    row_json jsonb;
    v_entity_id uuid := NULL;
    v_company_id uuid := NULL;
    v_branch_id uuid := NULL;
    v_action text;
    v_user_id uuid := NULL;
    v_raw_user text;
    v_ip text := NULL;
    raw_ip text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        row_json := to_jsonb(OLD);
        v_action := 'delete';
    ELSIF TG_OP = 'UPDATE' THEN
        row_json := to_jsonb(NEW);
        v_action := 'update';
    ELSE
        row_json := to_jsonb(NEW);
        v_action := 'create';
    END IF;

    IF row_json ? 'id' AND row_json->>'id' IS NOT NULL THEN
        BEGIN
            v_entity_id := (row_json->>'id')::uuid;
        EXCEPTION WHEN OTHERS THEN
            v_entity_id := NULL;
        END;
    END IF;

    IF TG_TABLE_NAME = 'companies' THEN
        v_company_id := v_entity_id;
    ELSIF row_json ? 'company_id' AND row_json->>'company_id' IS NOT NULL THEN
        BEGIN
            v_company_id := (row_json->>'company_id')::uuid;
        EXCEPTION WHEN OTHERS THEN
            v_company_id := NULL;
        END;
    END IF;

    IF row_json ? 'branch_id' AND row_json->>'branch_id' IS NOT NULL THEN
        BEGIN
            v_branch_id := (row_json->>'branch_id')::uuid;
        EXCEPTION WHEN OTHERS THEN
            v_branch_id := NULL;
        END;
    END IF;

    BEGIN
        v_raw_user := current_setting('app.user_id', true);
        IF v_raw_user IS NOT NULL AND trim(v_raw_user) <> '' THEN
            v_user_id := v_raw_user::uuid;
        END IF;
    EXCEPTION WHEN OTHERS THEN
        v_user_id := NULL;
    END;

    BEGIN
        raw_ip := current_setting('request.headers', true)::json->>'x-forwarded-for';
        IF raw_ip IS NOT NULL AND trim(raw_ip) <> '' THEN
            v_ip := trim(split_part(raw_ip, ',', 1));
        END IF;
    EXCEPTION WHEN OTHERS THEN
        v_ip := NULL;
    END;

    IF v_ip IS NULL THEN
        BEGIN
            v_ip := inet_client_addr()::text;
        EXCEPTION WHEN OTHERS THEN
            v_ip := NULL;
        END;
    END IF;

    INSERT INTO audit_logs (
        id, company_id, branch_id, user_id, action, entity_type, entity_id,
        old_values, new_values, ip_address, created_at, updated_at
    ) VALUES (
        gen_random_uuid(), v_company_id, v_branch_id, v_user_id, v_action,
        TG_TABLE_NAME, v_entity_id,
        CASE WHEN TG_OP IN ('UPDATE', 'DELETE') THEN to_jsonb(OLD) ELSE NULL END,
        CASE WHEN TG_OP IN ('INSERT', 'UPDATE') THEN to_jsonb(NEW) ELSE NULL END,
        v_ip, now(), now()
    );

    RETURN NULL;
END;
$$;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("tracking", "0001_initial"),
        ("platform", "0002_audit_trigger"),
    ]

    operations = [
        # 1. Replace audit_row_change() with noise-suppressed version
        migrations.RunSQL(
            sql=PATCH_AUDIT_FUNCTION_SQL,
            reverse_sql=REVERSE_PATCH_SQL,
        ),
        # 2. Attach audit triggers to geofences and route_corridor_points only
        migrations.RunSQL(
            sql=ATTACH_AUDIT_SQL,
            reverse_sql=DETACH_AUDIT_SQL,
        ),
    ]
