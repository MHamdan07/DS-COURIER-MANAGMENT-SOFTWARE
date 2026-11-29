from django.db import migrations

ATTACH_AUDIT_TRIGGERS_SQL = """
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY['gl_accounts', 'posting_rules'];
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
    tables text[] := ARRAY['gl_accounts', 'posting_rules'];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_row_change ON %I;', tbl);
    END LOOP;
END;
$$;
"""


def seed_finance_permissions(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    permissions_data = [
        ("finance:read", "finance", "read"),
        ("finance:configure", "finance", "configure"),
        ("finance:post", "finance", "post"),
    ]

    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    role_perms_map = {
        "super_admin": ["finance:read", "finance:configure", "finance:post"],
        "finance_manager": ["finance:read", "finance:configure", "finance:post"],
        "finance_officer": ["finance:read", "finance:post"],
        "management": ["finance:read"],
        "auditor": ["finance:read"],
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0001_initial"),
        ("platform", "0003_seed_data"),
    ]

    operations = [
        migrations.RunSQL(
            sql=ATTACH_AUDIT_TRIGGERS_SQL,
            reverse_sql=REVERSE_AUDIT_TRIGGERS_SQL,
        ),
        migrations.RunPython(seed_finance_permissions, reverse_code=migrations.RunPython.noop),
    ]
