from django.db import migrations


def seed_masterdata(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    DocumentType = apps.get_model("masterdata", "DocumentType")

    # 1. Master Data Permissions
    permissions_data = [
        ("fleet:read", "fleet", "read"),
        ("fleet:write", "fleet", "write"),
        ("customers:read", "customers", "read"),
        ("customers:write", "customers", "write"),
        ("locations:read", "locations", "read"),
        ("locations:write", "locations", "write"),
        ("vendors:read", "vendors", "read"),
        ("vendors:write", "vendors", "write"),
        ("documents:read", "documents", "read"),
        ("documents:write", "documents", "write"),
    ]
    perm_objs = {}
    for code, module, action in permissions_data:
        p, _ = Permission.objects.update_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        perm_objs[code] = p

    # 2. Role-Permission mappings
    read_perms = [
        "fleet:read",
        "customers:read",
        "locations:read",
        "vendors:read",
        "documents:read",
    ]
    all_perms = list(perm_objs.keys())

    role_perms_map = {
        "super_admin": all_perms,
        "dispatcher": [
            "fleet:read",
            "customers:read",
            "locations:read",
            "documents:read",
        ],
        "ops_manager": [
            "fleet:read",
            "customers:read",
            "locations:read",
            "locations:write",
            "documents:read",
        ],
        "fleet_manager": [
            "fleet:read",
            "fleet:write",
            "documents:read",
            "documents:write",
            "locations:read",
            "vendors:read",
        ],
        "workshop_manager": [
            "fleet:read",
            "vendors:read",
            "documents:read",
        ],
        "store_keeper": [
            "vendors:read",
        ],
        "finance_officer": [
            "fleet:read",
            "customers:read",
            "vendors:read",
            "documents:read",
        ],
        "finance_manager": [
            "fleet:read",
            "customers:read",
            "customers:write",
            "vendors:read",
            "vendors:write",
            "documents:read",
        ],
        "management": read_perms,
        "auditor": read_perms,
    }

    for role_code, codes in role_perms_map.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for c in codes:
            if c in perm_objs:
                RolePermission.objects.get_or_create(role=role, permission=perm_objs[c])

    # 3. Document Types (Pakistan localization, alert_days_before = 30)
    doc_types_data = [
        ("registration", "Vehicle registration (Excise & Taxation)", "vehicle", True, 30),
        ("route_permit", "Route permit", "vehicle", True, 30),
        ("fitness_certificate", "Fitness certificate", "vehicle", True, 30),
        ("token_tax", "Token tax", "vehicle", True, 30),
        ("insurance", "Insurance", "vehicle", True, 30),
        ("warranty", "Warranty", "vehicle", True, 30),
        ("certificate", "Certificate", "vehicle", True, 30),
        ("cnic", "CNIC", "driver", True, 30),
        ("driving_license", "Driving licence (LTV/HTV)", "driver", True, 30),
        ("medical_fitness", "Medical fitness", "driver", True, 30),
        ("driver_photo", "Driver photo", "driver", False, 30),
        ("vehicle_photo", "Vehicle photo", "vehicle", False, 30),
        ("workshop_document", "Workshop document", "vendor", False, 30),
        ("incident_evidence", "Incident evidence / police report", "incident", False, 30),
        ("contract_copy", "Contract copy", "contract", False, 30),
    ]

    for code, name, applies_to, req_expiry, alert_days in doc_types_data:
        DocumentType.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "applies_to": applies_to,
                "requires_expiry": req_expiry,
                "alert_days_before": alert_days,
            },
        )


def revert_seed(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    DocumentType = apps.get_model("masterdata", "DocumentType")

    codes = [
        "fleet:read", "fleet:write", "customers:read", "customers:write",
        "locations:read", "locations:write", "vendors:read", "vendors:write",
        "documents:read", "documents:write",
    ]
    Permission.objects.filter(code__in=codes).delete()

    doc_codes = [
        "registration", "route_permit", "fitness_certificate", "token_tax", "insurance",
        "warranty", "certificate", "cnic", "driving_license", "medical_fitness",
        "driver_photo", "vehicle_photo", "workshop_document", "incident_evidence",
        "contract_copy",
    ]
    DocumentType.objects.filter(code__in=doc_codes).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0003_seed_data"),
        ("masterdata", "0002_constraints_and_triggers"),
    ]

    operations = [
        migrations.RunPython(seed_masterdata, reverse_code=revert_seed),
    ]
