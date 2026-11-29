import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.platform.models import (
    AuditLog,
    Company,
    Branch,
    Permission,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.crm.models import Lead, LeadStage, LeadStageHistory, LeadTemperature, LeadSource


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
def crm21_setup(db):
    company = CompanyFactory(name="HQ Logistics LLC", code="HQ")
    branch = BranchFactory(company=company, code="HQ", name="Head Office Dubai")

    admin = setup_user("super_admin", company, branch, perms=[
        "crm:read", "crm:write", "crm:manage_all", "crm:convert"
    ])
    sales_mgr = setup_user("sales_manager", company, branch, perms=[
        "crm:read", "crm:write", "crm:manage_all", "crm:convert"
    ])
    exec_owner = setup_user("sales_executive", company, branch, perms=[
        "crm:read", "crm:write"
    ])
    other_exec = setup_user("sales_executive_2", company, branch, perms=[
        "crm:read", "crm:write"
    ])

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-0005",
        company=company,
        branch=branch,
        company_name="Al Baraka Trading LLC",
        contact_person="Ahmed Saeed",
        phone="+971509998877",
        email="ahmed@albaraka.ae",
        stage=LeadStage.NEW,
        temperature=LeadTemperature.WARM,
        source=LeadSource.REFERRAL,
        owner=exec_owner,
        created_by=exec_owner.id,
    )

    return {
        "company": company,
        "branch": branch,
        "admin": admin,
        "sales_mgr": sales_mgr,
        "exec_owner": exec_owner,
        "other_exec": other_exec,
        "lead": lead,
    }


@pytest.mark.django_db
class TestCRM21LeadOwnerReassignment:
    """CRM-21: Assigned Account Owner editing and preservation rules."""

    def test_crm_users_dropdown_list_and_inactive_owner(self, crm21_setup):
        """Active company users are returned, and inactive user can be included via include_user_id."""
        client = APIClient()
        client.force_authenticate(user=crm21_setup["admin"])

        inactive_user = setup_user("inactive_exec", crm21_setup["company"], crm21_setup["branch"], status="suspended")

        # Standard list returns active users
        res = client.get("/api/v1/crm/users/")
        assert res.status_code == status.HTTP_200_OK
        user_ids = [u["id"] for u in res.data]
        assert crm21_setup["admin"].id in user_ids
        assert crm21_setup["exec_owner"].id in user_ids
        assert inactive_user.id not in user_ids

        # Query with include_user_id includes the specified user even if inactive
        res_inc = client.get(f"/api/v1/crm/users/?include_user_id={inactive_user.id}")
        assert res_inc.status_code == status.HTTP_200_OK
        inc_ids = [u["id"] for u in res_inc.data]
        assert inactive_user.id in inc_ids

    def test_edit_other_fields_keeps_owner_unchanged(self, crm21_setup):
        """(a) Saving lead without owner_id in payload keeps existing owner intact."""
        client = APIClient()
        client.force_authenticate(user=crm21_setup["admin"])
        lead = crm21_setup["lead"]
        original_owner_id = lead.owner_id

        payload = {
            "contact_person": "Ahmed Saeed Updated",
            "notes": "Updated commercial notes without touching owner",
        }
        res = client.patch(f"/api/v1/crm/leads/{lead.id}/", payload, format="json")
        assert res.status_code == status.HTTP_200_OK

        lead.refresh_from_db()
        assert lead.contact_person == "Ahmed Saeed Updated"
        assert lead.owner_id == original_owner_id
        assert lead.owner == crm21_setup["exec_owner"]

    def test_reassign_works_and_is_logged(self, crm21_setup):
        """(b) Reassigning owner by user with crm:manage_all updates owner and logs 'Owner changed from X to Y'."""
        client = APIClient()
        client.force_authenticate(user=crm21_setup["admin"])
        lead = crm21_setup["lead"]
        old_owner = crm21_setup["exec_owner"]
        new_owner = crm21_setup["other_exec"]

        payload = {
            "owner_id": str(new_owner.id),
        }
        res = client.patch(f"/api/v1/crm/leads/{lead.id}/", payload, format="json")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["owner"] == new_owner.id

        lead.refresh_from_db()
        assert lead.owner_id == new_owner.id

        # Verify LeadStageHistory log entry
        history_entry = LeadStageHistory.objects.filter(
            lead=lead, notes__startswith="Owner changed from"
        ).first()
        assert history_entry is not None
        expected_old_name = old_owner.full_name or old_owner.email
        expected_new_name = new_owner.full_name or new_owner.email
        assert history_entry.notes == f"Owner changed from {expected_old_name} to {expected_new_name}"

        # Verify AuditLog entry
        audit_log = AuditLog.objects.filter(
            entity_type=f"Lead – {lead.lead_no}", action="update"
        ).first()
        assert audit_log is not None
        assert audit_log.old_values.get("owner_id") == str(old_owner.id)
        assert audit_log.new_values.get("owner_id") == str(new_owner.id)

    def test_sales_executive_cannot_reassign(self, crm21_setup):
        """(c) Sales executive lacking crm:manage_all cannot reassign lead owner (returns 403)."""
        client = APIClient()
        client.force_authenticate(user=crm21_setup["exec_owner"])
        lead = crm21_setup["lead"]
        new_owner = crm21_setup["other_exec"]

        payload = {
            "owner_id": str(new_owner.id),
        }
        res = client.patch(f"/api/v1/crm/leads/{lead.id}/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN
        assert "Only users with crm:manage_all can reassign lead owner" in str(res.data)

        lead.refresh_from_db()
        assert lead.owner_id == crm21_setup["exec_owner"].id
