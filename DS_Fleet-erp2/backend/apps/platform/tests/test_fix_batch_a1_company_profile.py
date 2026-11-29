import pytest
from rest_framework import status
from apps.platform.models import Company, Permission, Role, RolePermission, User, UserRoleAssignment
from apps.platform.tests.factories import CompanyFactory, UserFactory, RoleFactory, DepartmentFactory
from apps.platform.selectors import get_user_companies
from core.scoping import get_user_scoped_companies, scope_queryset
from apps.operations.models import Job


@pytest.mark.django_db
def test_company_profile_update_and_refetch_persists(api_client):
    company = Company.objects.filter(code="ML").first()
    if not company:
        company = CompanyFactory(code="ML", name="Momentum Logistics")

    user = UserFactory()
    super_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    perm, _ = Permission.objects.get_or_create(code="platform:write", defaults={"module": "platform", "action": "write"})
    read_perm, _ = Permission.objects.get_or_create(code="platform:read", defaults={"module": "platform", "action": "read"})
    RolePermission.objects.get_or_create(role=super_role, permission=perm)
    RolePermission.objects.get_or_create(role=super_role, permission=read_perm)
    UserRoleAssignment.objects.create(user=user, role=super_role, company=company)

    api_client.force_authenticate(user=user)

    # 1. Update company profile fields
    payload = {
        "name": "Momentum Logistics Pvt Ltd",
        "ntn": "1234567-8",
        "strn": "1234567890123",
        "bank_name": "Habib Bank Limited",
        "bank_account_title": "Momentum Logistics (Pvt) Ltd",
        "bank_account_no": "00427901234567",
        "bank_iban": "PK36HABB0000427901234567",
        "fiscal_year_start_month": 7,
    }

    patch_res = api_client.patch(f"/api/v1/platform/companies/{company.id}/", payload, format="json", HTTP_HOST="localhost")
    assert patch_res.status_code == status.HTTP_200_OK, patch_res.data
    data = patch_res.json()
    assert data["name"] == "Momentum Logistics Pvt Ltd"
    assert data["ntn"] == "1234567-8"
    assert data["strn"] == "1234567890123"
    assert data["bank_name"] == "Habib Bank Limited"
    assert data["bank_account_title"] == "Momentum Logistics (Pvt) Ltd"
    assert data["bank_account_no"] == "00427901234567"
    assert data["bank_iban"] == "PK36HABB0000427901234567"
    assert data["fiscal_year_start_month"] == 7

    # 2. Re-fetch directly via GET /companies/{id}/
    get_res = api_client.get(f"/api/v1/platform/companies/{company.id}/", HTTP_HOST="localhost")
    assert get_res.status_code == status.HTTP_200_OK
    fetched = get_res.json()
    assert fetched["name"] == "Momentum Logistics Pvt Ltd"
    assert fetched["ntn"] == "1234567-8"
    assert fetched["strn"] == "1234567890123"
    assert fetched["bank_name"] == "Habib Bank Limited"
    assert fetched["bank_account_title"] == "Momentum Logistics (Pvt) Ltd"
    assert fetched["bank_account_no"] == "00427901234567"
    assert fetched["bank_iban"] == "PK36HABB0000427901234567"

    # 3. Check /api/v1/platform/me/ also reflects the persisted values
    me_res = api_client.get("/api/v1/platform/me/", HTTP_HOST="localhost")
    assert me_res.status_code == status.HTTP_200_OK
    me_data = me_res.json()
    me_comp = next((c for c in me_data["companies"] if c["id"] == str(company.id)), None)
    assert me_comp is not None
    assert me_comp["ntn"] == "1234567-8"
    assert me_comp["strn"] == "1234567890123"
    assert me_comp["bank_name"] == "Habib Bank Limited"
    assert me_comp["bank_account_title"] == "Momentum Logistics (Pvt) Ltd"
    assert me_comp["bank_account_no"] == "00427901234567"
    assert me_comp["bank_iban"] == "PK36HABB0000427901234567"


@pytest.mark.django_db
def test_user_with_no_role_assignment_gets_no_data():
    orphan_user = UserFactory()

    scoped_comps = get_user_scoped_companies(orphan_user)
    assert scoped_comps == [], f"Expected empty list, got {scoped_comps}"

    user_comps = get_user_companies(orphan_user.id)
    assert user_comps.count() == 0

    scoped_jobs = scope_queryset(Job.objects.all(), orphan_user)
    assert scoped_jobs.count() == 0


@pytest.mark.django_db
def test_user_with_department_but_no_role_assignment_gets_no_data():
    company = CompanyFactory()
    dept = DepartmentFactory(company=company)
    dept_user = UserFactory(department=dept)

    scoped_comps = get_user_scoped_companies(dept_user)
    assert scoped_comps == [], f"Expected empty list, got {scoped_comps}"

    user_comps = get_user_companies(dept_user.id)
    assert user_comps.count() == 0

    scoped_jobs = scope_queryset(Job.objects.all(), dept_user)
    assert scoped_jobs.count() == 0
