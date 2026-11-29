import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.platform.models import (
    Company,
    Branch,
    Permission,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
    AuditLog,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.crm.models import Lead, LeadStage, LeadTemperature, LeadSource


def setup_user(role_code: str, company: Company, branch: Branch = None, perms=None, status="active"):
    user = UserFactory(status=status)
    role, _ = Role.objects.get_or_create(code=role_code, defaults={"name": role_code.replace("_", " ").title()})
    if perms:
        for p_code in perms:
            module, action = p_code.split(":") if ":" in p_code else ("crm", p_code)
            perm, _ = Permission.objects.get_or_create(code=p_code, defaults={"module": module, "action": action})
            RolePermission.objects.get_or_create(role=role, permission=perm)

    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        branch=branch,
    )
    return user


@pytest.fixture
def crm_fix4_setup(db):
    company = CompanyFactory(name="HQ Logistics LLC", code="HQ")
    branch = BranchFactory(company=company, code="HQ", name="Head Office Dubai")

    admin = setup_user("super_admin", company, branch, perms=[
        "crm:read", "crm:write", "crm:manage_all", "crm:convert"
    ])
    sales_exec = setup_user("sales_executive", company, branch, perms=[
        "crm:read", "crm:write"
    ])
    workshop_user = setup_user("mechanic", company, branch, perms=[
        "maintenance:read", "maintenance:write"
    ])
    finance_user = setup_user("accountant", company, branch, perms=[
        "finance:read", "finance:write"
    ])

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-0005",
        company=company,
        branch=branch,
        company_name="Baraka Logistics LLC",
        contact_person="Ahmed Saeed",
        email="ahmed@baraka.ae",
        phone="+971501234567",
        source=LeadSource.REFERRAL,
        temperature=LeadTemperature.WARM,
        stage=LeadStage.QUOTATION_SENT,
        est_monthly_trips=8,
        est_monthly_value=9000.00,
        expected_lanes="Jebel Ali Port → Dubai Industrial City",
        vehicle_type=None,
        owner=sales_exec,
        notes="Important prospect",
    )

    return {
        "company": company,
        "branch": branch,
        "admin": admin,
        "sales_exec": sales_exec,
        "workshop_user": workshop_user,
        "finance_user": finance_user,
        "lead": lead,
    }


@pytest.mark.django_db
class TestCRMFix4LeadEditAndAudit:
    """CRM-22: Edit one field and assert all other fields are unchanged."""

    def test_edit_one_field_preserves_all_other_fields(self, crm_fix4_setup):
        lead = crm_fix4_setup["lead"]
        admin = crm_fix4_setup["admin"]

        client = APIClient()
        client.force_authenticate(user=admin)

        # Record baseline snapshot before edit
        baseline = {
            "lead_no": lead.lead_no,
            "company_name": lead.company_name,
            "contact_person": lead.contact_person,
            "email": lead.email,
            "phone": lead.phone,
            "source": lead.source,
            "temperature": lead.temperature,
            "stage": lead.stage,
            "est_monthly_value": float(lead.est_monthly_value),
            "expected_lanes": lead.expected_lanes,
            "vehicle_type": lead.vehicle_type,
            "owner_id": str(lead.owner.id) if lead.owner else None,
            "notes": lead.notes,
        }

        # Edit ONLY est_monthly_trips (8 -> 10) using alias estimated_monthly_trips
        response = client.patch(
            f"/api/v1/crm/leads/{lead.id}/",
            {"estimated_monthly_trips": 10},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["est_monthly_trips"] == 10
        assert response.data["estimated_monthly_trips"] == 10

        # Refresh lead from DB and assert only trips changed
        lead.refresh_from_db()
        assert lead.est_monthly_trips == 10

        # Assert ALL other fields are strictly unchanged
        assert lead.lead_no == baseline["lead_no"]
        assert lead.company_name == baseline["company_name"]
        assert lead.contact_person == baseline["contact_person"]
        assert lead.email == baseline["email"]
        assert lead.phone == baseline["phone"]
        assert lead.source == baseline["source"]
        assert lead.temperature == baseline["temperature"]
        assert lead.stage == baseline["stage"]
        assert float(lead.est_monthly_value) == baseline["est_monthly_value"]
        assert lead.expected_lanes == baseline["expected_lanes"]
        assert lead.vehicle_type == baseline["vehicle_type"]
        assert str(lead.owner.id) == baseline["owner_id"]
        assert lead.notes == baseline["notes"]

    def test_crm23_users_endpoint_filters_non_crm_roles_and_supports_include(self, crm_fix4_setup):
        admin = crm_fix4_setup["admin"]
        sales_exec = crm_fix4_setup["sales_exec"]
        workshop_user = crm_fix4_setup["workshop_user"]
        finance_user = crm_fix4_setup["finance_user"]

        client = APIClient()
        client.force_authenticate(user=admin)

        resp = client.get("/api/v1/crm/users/")
        assert resp.status_code == status.HTTP_200_OK
        user_ids = [str(u["id"]) for u in resp.data]

        # Admin and Sales Exec should be present
        assert str(admin.id) in user_ids
        assert str(sales_exec.id) in user_ids

        # Workshop and Finance users without crm perms should NOT be present
        assert str(workshop_user.id) not in user_ids
        assert str(finance_user.id) not in user_ids

        # Test include_user_id preserves an otherwise excluded or inactive user
        resp_included = client.get(f"/api/v1/crm/users/?include_user_id={workshop_user.id}")
        assert resp_included.status_code == status.HTTP_200_OK
        inc_ids = [str(u["id"]) for u in resp_included.data]
        assert str(workshop_user.id) in inc_ids
