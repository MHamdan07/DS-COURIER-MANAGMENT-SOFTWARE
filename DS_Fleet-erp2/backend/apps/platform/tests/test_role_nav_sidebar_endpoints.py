import datetime
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from apps.platform.models import Role, Permission, RolePermission, UserRoleAssignment, FinancialPeriod
from apps.platform.tests.factories import UserFactory, CompanyFactory, BranchFactory
from apps.platform.permissions_registry import ALL_PERMISSIONS


# Sidebar items and their corresponding primary list API endpoint + required query params
SIDEBAR_ITEM_ENDPOINTS = [
    # Overview
    {"label": "Dashboard", "permission": None, "endpoint": "/api/v1/platform/financial-periods/"},
    {"label": "Approvals", "permission": "approvals:read", "endpoint": "/api/v1/platform/approval-requests/"},
    # CRM
    {"label": "CRM Overview", "permission": "crm:read", "endpoint": "/api/v1/crm/overview/"},
    {"label": "Leads", "permission": "crm:read", "endpoint": "/api/v1/crm/leads/"},
    {"label": "Pipeline", "permission": "crm:read", "endpoint": "/api/v1/crm/leads/pipeline/"},
    {"label": "Follow-ups", "permission": "crm:read", "endpoint": "/api/v1/crm/activities/"},
    # Operations
    {"label": "Customers", "permission": "customers:read", "endpoint": "/api/v1/masterdata/customers/"},
    {"label": "RRR", "permission": "rrr:read", "endpoint": "/api/v1/operations/rrrs/"},
    {"label": "Jobs", "permission": "jobs:read", "endpoint": "/api/v1/operations/jobs/"},
    {"label": "Dispatch", "permission": "dispatch:write", "endpoint": "/api/v1/operations/dispatches/"},
    {"label": "Trips", "permission": "trips:read", "endpoint": "/api/v1/operations/trips/"},
    {"label": "Exceptions", "permission": "exceptions:read", "endpoint": "/api/v1/operations/exceptions/"},
    {"label": "Locations & Routes", "permission": "locations:read", "endpoint": "/api/v1/masterdata/locations/"},
    # Fleet
    {"label": "Vehicles", "permission": "fleet:read", "endpoint": "/api/v1/masterdata/vehicles/"},
    {"label": "Drivers", "permission": "drivers:read", "endpoint": "/api/v1/masterdata/drivers/"},
    {"label": "Live Tracking", "permission": "tracking:read", "endpoint": "/api/v1/masterdata/vehicles/"},
    # Maintenance
    {"label": "Workshops", "permission": "maintenance:read", "endpoint": "/api/v1/maintenance/workshops/"},
    {"label": "Maintenance", "permission": "maintenance:read", "endpoint": "/api/v1/maintenance/jobs/"},
    {"label": "Parts", "permission": "inventory:read", "endpoint": "/api/v1/maintenance/parts/"},
    {"label": "Tyres", "permission": "tyres:read", "endpoint": "/api/v1/maintenance/tyres/"},
    # Finance
    {"label": "Expenses", "permission": "expenses:read", "endpoint": "/api/v1/costs/expenses/"},
    {"label": "Fuel", "permission": "fuel:read", "endpoint": "/api/v1/costs/fuel/"},
    {"label": "Cost Allocation", "permission": "costs:allocate", "endpoint": "/api/v1/costs/allocations/"},
    {"label": "Billing", "permission": "billing:read", "endpoint": "/api/v1/billing/invoices/"},
    {"label": "Invoices", "permission": "billing:read", "endpoint": "/api/v1/billing/invoices/"},
    {"label": "General Ledger", "permission": "finance:read", "endpoint": "/api/v1/finance/gl-accounts/"},
    {"label": "Journal Postings", "permission": "finance:read", "endpoint": "/api/v1/finance/postings/"},
    {"label": "AR & AP Balances", "permission": "finance:read", "endpoint": "/api/v1/finance/ar-balances/"},
    {"label": "Vendors", "permission": "vendors:read", "endpoint": "/api/v1/masterdata/vendors/"},
    {"label": "Vehicle P&L", "permission": "finance:read", "endpoint": "/api/v1/analytics/vehicle-pnl/", "needs_period": True},
    # Analytics
    {"label": "Reports", "permission": "analytics:read", "endpoint": "/api/v1/analytics/trip-metrics/"},
    {"label": "Analytics", "permission": "analytics:read", "endpoint": "/api/v1/analytics/kpi-definitions/"},
    {"label": "Alerts", "permission": None, "endpoint": "/api/v1/platform/notifications/"},
    # Administration
    {"label": "Users & Roles", "permission": "users:read", "endpoint": "/api/v1/platform/users/"},
    {"label": "Settings", "permission": "platform:read", "endpoint": "/api/v1/platform/settings/"},
    {"label": "Audit Trail", "permission": "audit:read", "endpoint": "/api/v1/platform/audit-logs/"},
]


@pytest.fixture
def role_matrix_setup(db):
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    # Ensure permissions exist
    perm_map = {}
    for code, module, action in ALL_PERMISSIONS:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": module, "action": action})
        perm_map[code] = p

    import importlib
    mig = importlib.import_module("apps.platform.migrations.0011_regression_patch_role_matrix")
    ROLE_MATRIX = mig.CORRECTED_ROLE_PERMISSIONS_MATRIX

    roles = {}
    # Create super_admin with all permissions
    super_admin_role, _ = Role.objects.get_or_create(
        code="super_admin", defaults={"name": "Super Admin", "is_system": True}
    )
    RolePermission.objects.filter(role=super_admin_role).delete()
    for p in perm_map.values():
        RolePermission.objects.create(role=super_admin_role, permission=p)
    roles["super_admin"] = super_admin_role

    for role_code, perm_codes in ROLE_MATRIX.items():
        role, _ = Role.objects.get_or_create(
            code=role_code, defaults={"name": role_code.replace("_", " ").title(), "is_system": True}
        )
        RolePermission.objects.filter(role=role).delete()
        for pcode in perm_codes:
            if pcode in perm_map:
                RolePermission.objects.create(role=role, permission=perm_map[pcode])
        roles[role_code] = role

    # Add CRM roles from migration 0015
    sales_exec, _ = Role.objects.get_or_create(
        code="sales_executive", defaults={"name": "Sales Executive", "is_system": True}
    )
    RolePermission.objects.filter(role=sales_exec).delete()
    for pcode in ["crm:read", "crm:write"]:
        if pcode in perm_map:
            RolePermission.objects.create(role=sales_exec, permission=perm_map[pcode])
    roles["sales_executive"] = sales_exec

    sales_mgr, _ = Role.objects.get_or_create(
        code="sales_manager", defaults={"name": "Sales Manager", "is_system": True}
    )
    RolePermission.objects.filter(role=sales_mgr).delete()
    for pcode in ["crm:read", "crm:write", "crm:convert", "crm:manage_all"]:
        if pcode in perm_map:
            RolePermission.objects.create(role=sales_mgr, permission=perm_map[pcode])
    roles["sales_manager"] = sales_mgr

    period = FinancialPeriod.objects.create(
        company=company,
        fiscal_year=2026,
        period_no=1,
        start_date=datetime.date(2026, 1, 1),
        end_date=datetime.date(2026, 3, 31),
        status="open",
    )

    return company, branch, roles, period


@pytest.mark.django_db
class TestSidebarItemEndpointsPerRole:
    """
    Smoke test: For EVERY role, verify that every visible sidebar item's primary
    list API returns HTTP 200.
    """

    def test_every_role_visible_sidebar_items_return_200(self, role_matrix_setup):
        company, branch, roles, period = role_matrix_setup

        per_role_results = {}

        for role_code, role in roles.items():
            user = UserFactory()
            UserRoleAssignment.objects.create(
                user=user, role=role, company=company, branch=branch, valid_from=datetime.date(2026, 1, 1)
            )

            client = APIClient()
            client.force_authenticate(user=user)

            # Get active permissions for this user
            user_perms = set(
                RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
            )
            if role_code == "super_admin":
                user_perms = {code for code, _, _ in ALL_PERMISSIONS}

            results_for_role = []

            for item in SIDEBAR_ITEM_ENDPOINTS:
                perm_required = item["permission"]
                is_visible = (perm_required is None) or (perm_required in user_perms)
                if not is_visible:
                    continue

                endpoint = item["endpoint"]
                if item.get("needs_period"):
                    endpoint = f"{endpoint}?financial_period_id={period.id}"

                res = client.get(endpoint)
                assert res.status_code == status.HTTP_200_OK, (
                    f"Role '{role_code}' cannot access visible sidebar item '{item['label']}' "
                    f"at {endpoint} (HTTP {res.status_code}): {getattr(res, 'data', res.content)}"
                )
                results_for_role.append((item["label"], res.status_code))

            per_role_results[role_code] = results_for_role

        # Verify all roles were checked
        assert len(per_role_results) >= 11
        for role_code, checks in sorted(per_role_results.items()):
            assert len(checks) > 0, f"Role {role_code} had no visible sidebar items checked!"
            labels = [c[0] for c in checks]
            print(f"\n[ROLE: {role_code.upper()}] ({len(checks)} visible sidebar items - all 200 OK):")
            for label, code in checks:
                print(f"  - {label}: HTTP {code}")
