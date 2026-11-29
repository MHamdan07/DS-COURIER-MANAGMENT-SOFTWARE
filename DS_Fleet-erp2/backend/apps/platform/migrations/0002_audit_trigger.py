from django.db import migrations

AUDIT_SQL = """
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS btree_gist;
EXCEPTION
    WHEN insufficient_privilege THEN
        NULL;
END $$;

-- Update permissions table check constraint for action = split_part(code, ':', 2) AND action ~ '^[a-z_]+$'
ALTER TABLE permissions DROP CONSTRAINT IF EXISTS chk_permissions_action_format;
ALTER TABLE permissions DROP CONSTRAINT IF EXISTS chk_permissions_action;
ALTER TABLE permissions ADD CONSTRAINT chk_permissions_action
    CHECK (action = split_part(code, ':', 2) AND action ~ '^[a-z_]+$');

-- Trigger function writing audit_logs from session setting app.user_id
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

-- Attach audit trigger to all Module 1 tables except audit_logs, login_history, notifications, integration_events
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'currencies', 'companies', 'business_units', 'branches', 'departments',
        'cost_centres', 'financial_periods', 'tax_codes', 'users', 'roles',
        'permissions', 'role_permissions', 'user_role_assignments', 'record_permissions',
        'approval_rules', 'approval_requests', 'approval_steps', 'number_sequences',
        'settings', 'alert_types'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_row_change ON %I;', tbl);
        EXECUTE format('
            CREATE TRIGGER trg_audit_row_change
            AFTER INSERT OR UPDATE OR DELETE ON %I
            FOR EACH ROW
            EXECUTE FUNCTION audit_row_change();', tbl);
    END LOOP;
END $$;
"""

REVERSE_AUDIT_SQL = """
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'currencies', 'companies', 'business_units', 'branches', 'departments',
        'cost_centres', 'financial_periods', 'tax_codes', 'users', 'roles',
        'permissions', 'role_permissions', 'user_role_assignments', 'record_permissions',
        'approval_rules', 'approval_requests', 'approval_steps', 'number_sequences',
        'settings', 'alert_types'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_row_change ON %I;', tbl);
    END LOOP;
END $$;

DROP FUNCTION IF EXISTS audit_row_change();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=AUDIT_SQL,
            reverse_sql=REVERSE_AUDIT_SQL,
        ),
    ]
