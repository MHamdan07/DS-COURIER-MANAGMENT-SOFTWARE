import datetime
from decimal import Decimal
import uuid
import pytest
from django.conf import settings
from rest_framework import status
from rest_framework.test import APIClient
from zoneinfo import ZoneInfo

from apps.platform.models import (
    AuditLog,
    Company,
    Branch,
    Permission,
    Role,
    RolePermission,
    Setting,
    User,
    UserRoleAssignment,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.models import Customer, VehicleType
from apps.crm.models import Activity, Lead, LeadStageHistory, LeadStage, LeadSource, LeadTemperature


def setup_user_with_role(role_code: str, company: Company, branch: Branch = None, custom_perms=None):
    user = UserFactory()
    role, _ = Role.objects.get_or_create(code=role_code, defaults={"name": role_code.replace("_", " ").title()})
    
    if custom_perms:
        for p_code in custom_perms:
            module, action = p_code.split(":") if ":" in p_code else ("crm", p_code)
            perm, _ = Permission.objects.get_or_create(code=p_code, defaults={"module": module, "action": action})
            RolePermission.objects.get_or_create(role=role, permission=perm)

    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )
    return user


@pytest.fixture
def crm_fix2_setup(db):
    company_a = CompanyFactory(name="HQ Logistics LLC")
    branch_a = BranchFactory(company=company_a, code="HQ", name="Head Office Dubai")

    company_b = CompanyFactory(name="Competitor Logistics LLC")
    branch_b = BranchFactory(company=company_b, code="DXB2", name="Branch B")

    crm_perms = [
        "crm:read",
        "crm:write",
        "crm:convert",
        "crm:manage_all",
        "crm:reports",
        "customers:read",
        "customers:create",
        "platform:modules",
    ]
    for p_code in crm_perms:
        module, action = p_code.split(":")
        Permission.objects.get_or_create(code=p_code, defaults={"module": module, "action": action})

    # Company A Users
    exec_a = setup_user_with_role(
        "sales_executive", company_a, branch_a, custom_perms=["crm:read", "crm:write"]
    )
    mgr_a = setup_user_with_role(
        "sales_manager", company_a, branch_a, custom_perms=["crm:read", "crm:write", "crm:convert", "crm:manage_all"]
    )
    admin_a = setup_user_with_role(
        "super_admin", company_a, branch_a, custom_perms=crm_perms
    )

    # Company B User
    mgr_b = setup_user_with_role(
        "sales_manager_b", company_b, branch_b, custom_perms=["crm:read", "crm:write", "crm:convert", "crm:manage_all"]
    )

    # Vehicle Type
    vt = VehicleType.objects.create(
        code="40T",
        name="40 ton (heavy)",
        category="prime_mover",
    )

    # Lead for Company A
    lead_a = Lead.objects.create(
        lead_no="HQ-LEAD-0099",
        company=company_a,
        branch=branch_a,
        company_name="Al Noor Foodstuff LLC",
        contact_person="Tariq Mansoor",
        phone="+971501234567",
        email="tariq@alnoor.ae",
        stage=LeadStage.NEW,
        temperature=LeadTemperature.WARM,
        source=LeadSource.REFERRAL,
        owner=exec_a,
        created_by=exec_a.id,
        vehicle_type=vt,
        notes="Original commercial note",
    )

    # Lead for Company B
    lead_b = Lead.objects.create(
        lead_no="DXB2-LEAD-0001",
        company=company_b,
        branch=branch_b,
        company_name="Company B Prospect",
        contact_person="B Contact",
        stage=LeadStage.NEW,
        temperature=LeadTemperature.COLD,
        source=LeadSource.COLD_CALL,
        owner=mgr_b,
        created_by=mgr_b.id,
    )

    return {
        "company_a": company_a,
        "branch_a": branch_a,
        "company_b": company_b,
        "branch_b": branch_b,
        "exec_a": exec_a,
        "mgr_a": mgr_a,
        "admin_a": admin_a,
        "mgr_b": mgr_b,
        "vt": vt,
        "lead_a": lead_a,
        "lead_b": lead_b,
    }


@pytest.mark.django_db
class TestCRMFix2TenancyAndDefaults:
    """CRM-16: Tenancy scoping and branch defaulting."""

    def test_cross_company_lead_isolation(self, crm_fix2_setup):
        """User from Company A cannot see or access Lead from Company B."""
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["mgr_a"])

        # List leads: should only see Company A's lead
        res = client.get("/api/v1/crm/leads/")
        assert res.status_code == status.HTTP_200_OK
        lead_ids = [l["id"] for l in res.data["results"]]
        assert str(crm_fix2_setup["lead_a"].id) in lead_ids
        assert str(crm_fix2_setup["lead_b"].id) not in lead_ids

        # Retrieve Company B lead: 404
        res_b = client.get(f"/api/v1/crm/leads/{crm_fix2_setup['lead_b'].id}/")
        assert res_b.status_code == status.HTTP_404_NOT_FOUND

        # Update Company B lead: 404
        res_update = client.patch(f"/api/v1/crm/leads/{crm_fix2_setup['lead_b'].id}/", {"company_name": "Hacked"})
        assert res_update.status_code == status.HTTP_404_NOT_FOUND

    def test_lead_creation_defaults_to_user_company_and_hq_branch(self, crm_fix2_setup):
        """Lead creation uses user's company and branch, formatting {branch.code}-LEAD-{seq}."""
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["exec_a"])

        payload = {
            "company_name": "Gulf Trading Corp",
            "contact_name": "Salem Al Dhaheri",
            "phone": "+971501234567",
            "email": "salem@gulftrading.ae",
        }
        res = client.post("/api/v1/crm/leads/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED
        created_lead = Lead.objects.get(id=res.data["id"])

        assert created_lead.company == crm_fix2_setup["company_a"]
        assert created_lead.branch == crm_fix2_setup["branch_a"]
        assert created_lead.lead_no.startswith("HQ-LEAD-")
        assert created_lead.owner == crm_fix2_setup["exec_a"]

    def test_cannot_assign_branch_from_another_company(self, crm_fix2_setup):
        """Attempting to select a branch from another company fails validation."""
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["mgr_a"])

        payload = {
            "company_name": "Cross Branch Test",
            "contact_name": "Test Contact",
            "phone": "+971501111111",
            "branch": str(crm_fix2_setup["branch_b"].id),
        }
        res = client.post("/api/v1/crm/leads/", payload, format="json")
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "branch" in str(res.data).lower()


@pytest.mark.django_db
class TestCRMFix2LeadEditing:
    """CRM-17 & CRM-2: Lead editing, vehicle type, and ownership permissions."""

    def test_sales_manager_can_edit_lead_and_reassign_owner(self, crm_fix2_setup):
        """Manager can edit all fields including owner reassignment, vehicle type, branch."""
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["mgr_a"])

        lead = crm_fix2_setup["lead_a"]
        payload = {
            "company_name": "Al Noor Foodstuff LLC - Updated",
            "contact_name": "Tariq Mansoor Al Hashmi",
            "phone": "+971509999999",
            "email": "tariq.updated@alnoor.ae",
            "industry": "food_beverage",
            "service_interest": ["refrigerated_transport"],
            "lanes": [{"origin": "Dubai", "destination": "Abu Dhabi"}],
            "vehicle_type": str(crm_fix2_setup["vt"].id),
            "estimated_monthly_trips": 25,
            "estimated_deal_value": "50000.00",
            "source": "referral",
            "temperature": "hot",
            "owner": str(crm_fix2_setup["mgr_a"].id),  # Reassigned to manager
            "notes": "Updated commercial notes",
        }

        res = client.patch(f"/api/v1/crm/leads/{lead.id}/", payload, format="json")
        assert res.status_code == status.HTTP_200_OK
        lead.refresh_from_db()

        assert lead.company_name == "Al Noor Foodstuff LLC - Updated"
        assert lead.vehicle_type == crm_fix2_setup["vt"]
        assert lead.owner == crm_fix2_setup["mgr_a"]
        assert lead.temperature == "hot"
        assert res.data["vehicle_type_name"] == "40 ton (heavy)"

        # Check stage history logs owner change
        history_owner = LeadStageHistory.objects.filter(lead=lead, notes__icontains="Owner changed from").first()
        assert history_owner is not None

        # Check AuditLog
        audit = AuditLog.objects.filter(entity_id=lead.id, action="update").first()
        assert audit is not None

    def test_sales_executive_cannot_change_owner(self, crm_fix2_setup):
        """Sales executive cannot reassign lead ownership to another user."""
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["exec_a"])

        lead = crm_fix2_setup["lead_a"]
        orig_owner = lead.owner

        payload = {
            "company_name": "Al Noor Minor Change",
            "owner": str(crm_fix2_setup["mgr_a"].id),
        }
        res = client.patch(f"/api/v1/crm/leads/{lead.id}/", payload, format="json")
        # Forbidden from changing owner
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # Normal edit without changing owner succeeds
        res_ok = client.patch(f"/api/v1/crm/leads/{lead.id}/", {"company_name": "Al Noor Minor Change"}, format="json")
        assert res_ok.status_code == status.HTTP_200_OK
        lead.refresh_from_db()
        assert lead.company_name == "Al Noor Minor Change"
        assert lead.owner == orig_owner

    def test_vehicle_type_save_and_display(self, crm_fix2_setup):
        """CRM-2: Vehicle type is properly saved and returned in detail response."""
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["exec_a"])

        lead = crm_fix2_setup["lead_a"]
        res = client.get(f"/api/v1/crm/leads/{lead.id}/")
        assert res.status_code == status.HTTP_200_OK
        assert str(res.data["vehicle_type"]) == str(crm_fix2_setup["vt"].id)
        assert res.data["vehicle_type_name"] == "40 ton (heavy)"


@pytest.mark.django_db
class TestCRMFix2NotesAndTimeline:
    """CRM-18: Notes are stored as separate timeline entries without mutating commercial notes."""

    def test_add_note_does_not_mutate_commercial_notes(self, crm_fix2_setup):
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["exec_a"])

        lead = crm_fix2_setup["lead_a"]
        initial_notes = lead.notes  # "Original commercial note"

        note_text = "Customer requested temperature logging report."
        res = client.post(f"/api/v1/crm/leads/{lead.id}/add-note/", {"note": note_text}, format="json")
        assert res.status_code == status.HTTP_200_OK

        lead.refresh_from_db()
        # Commercial notes field must be unchanged!
        assert lead.notes == initial_notes

        # Verify timeline entry in LeadStageHistory
        history = LeadStageHistory.objects.filter(lead=lead, notes=note_text).first()
        assert history is not None
        assert history.changed_by == crm_fix2_setup["exec_a"]


@pytest.mark.django_db
class TestCRMFix2KarachiTimezoneRoundTrip:
    """CRM-10: Activity datetime interpreted and stored in Asia/Karachi (PKT) without minute drift."""

    def test_activity_karachi_datetime_interpretation(self, crm_fix2_setup):
        client = APIClient()
        client.force_authenticate(user=crm_fix2_setup["exec_a"])

        lead = crm_fix2_setup["lead_a"]
        # User in Pakistan enters 10:00 AM on 14 Oct 2026
        input_time_str = "2026-10-14T10:00:00"

        payload = {
            "lead": str(lead.id),
            "activity_type": "call",
            "subject": "Follow up call on reefer trucks",
            "due_at": input_time_str,
            "assigned_to": str(crm_fix2_setup["exec_a"].id),
        }
        res = client.post("/api/v1/crm/activities/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

        activity = Activity.objects.get(id=res.data["id"])
        # In Asia/Karachi, UTC+5, 10:00 AM PKT is 05:00:00 UTC
        expected_utc = datetime.datetime(2026, 10, 14, 5, 0, 0, tzinfo=ZoneInfo("UTC"))
        assert activity.due_at == expected_utc

        # Round trip check: converted to Asia/Karachi timezone, hour is 10 and minute is 00!
        pkt_dt = activity.due_at.astimezone(ZoneInfo("Asia/Karachi"))
        assert pkt_dt.hour == 10
        assert pkt_dt.minute == 0
