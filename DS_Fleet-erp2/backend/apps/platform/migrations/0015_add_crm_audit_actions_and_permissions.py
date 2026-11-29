# Generated for CRM Phase 1: additive CRM audit actions and roles/permissions

from django.db import migrations, models


def sync_crm_roles_and_permissions(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    crm_perms = [
        ("crm:read", "crm", "read"),
        ("crm:write", "crm", "write"),
        ("crm:convert", "crm", "convert"),
        ("crm:manage_all", "crm", "manage_all"),
        ("crm:reports", "crm", "reports"),
    ]

    created_perms = {}
    for code, module, action in crm_perms:
        perm, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        created_perms[code] = perm

    # 1. sales_executive: crm:read, crm:write (own leads only)
    sales_exec, _ = Role.objects.get_or_create(
        code="sales_executive",
        defaults={
            "name": "Sales Executive",
            "is_system": True,
            "status": "active",
        },
    )
    for pcode in ["crm:read", "crm:write"]:
        p = created_perms.get(pcode) or Permission.objects.filter(code=pcode).first()
        if p:
            RolePermission.objects.get_or_create(role=sales_exec, permission=p)

    # 2. sales_manager: crm:read, crm:write, crm:convert, crm:manage_all
    sales_mgr, _ = Role.objects.get_or_create(
        code="sales_manager",
        defaults={
            "name": "Sales Manager",
            "is_system": True,
            "status": "active",
        },
    )
    for pcode in ["crm:read", "crm:write", "crm:convert", "crm:manage_all"]:
        p = created_perms.get(pcode) or Permission.objects.filter(code=pcode).first()
        if p:
            RolePermission.objects.get_or_create(role=sales_mgr, permission=p)

    # 3. super_admin: all crm:*
    super_admin = Role.objects.filter(code="super_admin").first()
    if super_admin:
        for p in created_perms.values():
            RolePermission.objects.get_or_create(role=super_admin, permission=p)


def reverse_crm_roles_and_permissions(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0014_resolve_exception_auditlog_and_dispatcher_expenses"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="auditlog",
            name="chk_audit_logs_action",
        ),
        migrations.AlterField(
            model_name="auditlog",
            name="action",
            field=models.CharField(
                choices=[
                    ("create", "Create"),
                    ("update", "Update"),
                    ("delete", "Delete"),
                    ("approve", "Approve"),
                    ("reject", "Reject"),
                    ("login", "Login"),
                    ("self_override", "Self Override"),
                    ("resolve_exception", "Resolve Exception"),
                    ("stage_change", "Stage Change"),
                    ("convert", "Convert"),
                    ("link", "Link"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="auditlog",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "action__in",
                        [
                            "create",
                            "update",
                            "delete",
                            "approve",
                            "reject",
                            "login",
                            "self_override",
                            "resolve_exception",
                            "stage_change",
                            "convert",
                            "link",
                        ],
                    )
                ),
                name="chk_audit_logs_action",
            ),
        ),
        migrations.RunPython(
            sync_crm_roles_and_permissions,
            reverse_crm_roles_and_permissions,
        ),
    ]
