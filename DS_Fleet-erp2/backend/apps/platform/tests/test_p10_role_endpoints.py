import pytest
from rest_framework import status
from rest_framework.test import APIClient
from apps.platform.models import Role, Permission, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import UserFactory, CompanyFactory, BranchFactory
from apps.platform.permissions_registry import ALL_PERMISSIONS


@pytest.fixture
def seeded_roles_and_permissions(db):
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
    super_admin_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin", "is_system": True})
    RolePermission.objects.filter(role=super_admin_role).delete()
    for p in perm_map.values():
        RolePermission.objects.create(role=super_admin_role, permission=p)
    roles["super_admin"] = super_admin_role

    for role_code, perm_codes in ROLE_MATRIX.items():
        role, _ = Role.objects.get_or_create(code=role_code, defaults={"name": role_code.replace("_", " ").title(), "is_system": True})
        # Clear & assign
        RolePermission.objects.filter(role=role).delete()
        for pcode in perm_codes:
            if pcode in perm_map:
                RolePermission.objects.create(role=role, permission=perm_map[pcode])
        roles[role_code] = role

    return company, branch, roles


@pytest.mark.django_db
class TestP10RoleEndpoints:
    """
    P10: One backend test per role: allowed endpoints 200, forbidden 403.
    Roles tested:
    1. super_admin
    2. management
    3. auditor
    4. ops_manager
    5. dispatcher
    6. fleet_manager
    7. workshop_manager
    8. store_keeper
    9. finance_officer
    10. finance_manager
    """

    def _setup_client_for_role(self, role_code, company, branch, roles):
        user = UserFactory()
        role = roles[role_code]
        UserRoleAssignment.objects.create(user=user, role=role, company=company, branch=branch)
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_super_admin(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("super_admin", company, branch, roles)
        # Allowed endpoints
        res1 = client.get("/api/v1/platform/users/")
        assert res1.status_code == status.HTTP_200_OK
        res2 = client.get("/api/v1/finance/postings/")
        assert res2.status_code == status.HTTP_200_OK

    def test_management(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("management", company, branch, roles)
        # Allowed (read-only dashboards/analytics/customers)
        res_allowed = client.get("/api/v1/masterdata/customers/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden: cannot manage users or settings
        res_forbidden = client.get("/api/v1/platform/users/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

    def test_auditor(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("auditor", company, branch, roles)
        # Allowed (audit logs / users read)
        res_allowed = client.get("/api/v1/platform/audit-logs/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden: cannot modify trips or approve
        res_forbidden = client.post("/api/v1/platform/users/invite/", data={"email": "t@test.com", "full_name": "Test"})
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

    def test_ops_manager(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("ops_manager", company, branch, roles)
        # Allowed
        res_allowed = client.get("/api/v1/operations/rrrs/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden: #1 ops_manager has no vendors or postings
        res_forbidden = client.get("/api/v1/finance/postings/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN
        res_vendors = client.get("/api/v1/masterdata/vendors/")
        assert res_vendors.status_code == status.HTTP_403_FORBIDDEN

    def test_dispatcher(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("dispatcher", company, branch, roles)
        # Allowed
        res_allowed = client.get("/api/v1/operations/trips/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden
        res_forbidden = client.get("/api/v1/platform/users/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

    def test_fleet_manager(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("fleet_manager", company, branch, roles)
        # Allowed
        res_allowed = client.get("/api/v1/masterdata/vehicles/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden: #60 fleet_manager has no RRR / Jobs access, and #39 no dispatch planning
        res_forbidden_rrr = client.get("/api/v1/operations/rrrs/")
        assert res_forbidden_rrr.status_code == status.HTTP_403_FORBIDDEN
        res_forbidden_jobs = client.get("/api/v1/operations/jobs/")
        assert res_forbidden_jobs.status_code == status.HTTP_403_FORBIDDEN
        res_forbidden_dispatch = client.post("/api/v1/operations/dispatches/plan/", data={})
        assert res_forbidden_dispatch.status_code == status.HTTP_403_FORBIDDEN

    def test_workshop_manager(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("workshop_manager", company, branch, roles)
        # Allowed
        res_allowed = client.get("/api/v1/masterdata/vehicles/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden
        res_forbidden = client.get("/api/v1/billing/invoices/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

    def test_store_keeper(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("store_keeper", company, branch, roles)
        # Allowed: lookup / masterdata locations
        res_allowed = client.get("/api/v1/masterdata/locations/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden
        res_forbidden = client.get("/api/v1/operations/rrrs/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

    def test_finance_officer(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("finance_officer", company, branch, roles)
        # Allowed
        res_allowed = client.get("/api/v1/billing/invoices/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden
        res_forbidden = client.get("/api/v1/platform/users/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

    def test_finance_manager(self, seeded_roles_and_permissions):
        company, branch, roles = seeded_roles_and_permissions
        client = self._setup_client_for_role("finance_manager", company, branch, roles)
        # Allowed
        res_allowed = client.get("/api/v1/finance/postings/")
        assert res_allowed.status_code == status.HTTP_200_OK
        # Forbidden
        res_forbidden = client.get("/api/v1/platform/users/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN
