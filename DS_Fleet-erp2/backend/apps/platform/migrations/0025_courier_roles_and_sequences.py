from django.db import migrations
from django.utils import timezone


def seed_courier_identity_and_sequences(apps, schema_editor):
    Role = apps.get_model("platform", "Role")
    Permission = apps.get_model("platform", "Permission")
    RolePermission = apps.get_model("platform", "RolePermission")
    NumberSequence = apps.get_model("platform", "NumberSequence")
    Company = apps.get_model("platform", "Company")

    # 1. Courier Roles
    courier_roles = [
        ("merchant", "E-Commerce Merchant / Seller"),
        ("hub_supervisor", "Hub & Sorting Supervisor"),
        ("branch_cashier", "Branch Cashier & COD Officer"),
        ("rider", "Delivery Rider / Courier Agent"),
        ("customer_service", "Customer Service & NDR Agent"),
    ]
    roles_map = {}
    for code, name in courier_roles:
        role, _ = Role.objects.get_or_create(
            code=code,
            defaults={"name": name, "is_system": True, "status": "active"},
        )
        roles_map[code] = role

    # Also load existing system roles if present
    super_admin_role = Role.objects.filter(code="super_admin").first()

    # 2. Courier Permissions
    courier_permissions = [
        ("courier:read", "courier", "read"),
        ("courier:book", "courier", "book"),
        ("courier:scan", "courier", "scan"),
        ("courier:dispatch", "courier", "dispatch"),
        ("courier:deliver", "courier", "deliver"),
        ("cod:read", "cod", "read"),
        ("cod:collect", "cod", "collect"),
        ("cod:remit", "cod", "remit"),
        ("merchant:portal", "merchant", "portal"),
    ]
    perms_map = {}
    for code, module, action in courier_permissions:
        perm, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perms_map[code] = perm

    # 3. Role-Permission Assignments
    role_assignments = {
        "merchant": ["courier:read", "courier:book", "merchant:portal", "cod:read"],
        "rider": ["courier:read", "courier:deliver", "cod:collect"],
        "branch_cashier": ["courier:read", "cod:read", "cod:collect", "cod:remit"],
        "hub_supervisor": ["courier:read", "courier:scan", "courier:dispatch"],
        "customer_service": ["courier:read", "courier:book", "cod:read"],
    }

    for role_code, perm_codes in role_assignments.items():
        role = roles_map.get(role_code)
        if role:
            for p_code in perm_codes:
                perm = perms_map.get(p_code)
                if perm:
                    RolePermission.objects.get_or_create(role=role, permission=perm)

    # Super admin gets all courier permissions
    if super_admin_role:
        for perm in perms_map.values():
            RolePermission.objects.get_or_create(role=super_admin_role, permission=perm)

    # 4. Initialize Courier Number Sequences
    now = timezone.now().date()
    seq_configs = [
        ("parcel", "CN", 1, 7, "yearly"),
        ("bag", "BAG", 1, 6, "yearly"),
        ("manifest", "MNF", 1, 6, "yearly"),
        ("runsheet", "DRS", 1, 6, "yearly"),
        ("cod_payout", "CPAY", 1, 6, "yearly"),
    ]

    for comp in Company.objects.filter(status="active"):
        fy_start = comp.fiscal_year_start_month
        fiscal_year = now.year if now.month >= fy_start else now.year - 1

        for doc_type, prefix, next_num, padding, reset_policy in seq_configs:
            NumberSequence.objects.get_or_create(
                company=comp,
                branch=None,
                document_type=doc_type,
                fiscal_year=fiscal_year if reset_policy == "yearly" else None,
                defaults={
                    "prefix": prefix,
                    "next_number": next_num,
                    "padding": padding,
                    "reset_policy": reset_policy,
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0024_register_tax_manage_permission"),
    ]

    operations = [
        migrations.RunPython(seed_courier_identity_and_sequences, reverse_code=migrations.RunPython.noop),
    ]
