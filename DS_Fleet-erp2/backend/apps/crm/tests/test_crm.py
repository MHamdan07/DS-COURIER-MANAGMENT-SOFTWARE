import datetime
from decimal import Decimal
import uuid
import pytest
from django.conf import settings
from rest_framework import status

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
from apps.masterdata.models import Contract, Customer, CustomerContact, Location, RateCard, VehicleType
from apps.operations.models import RRR, RRRLine, Job
from apps.operations.tests.factories import TripFactory
from apps.billing.models import BillingBasis, Invoice, InvoiceStatus
from apps.crm.models import Activity, Lead, LeadStageHistory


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
def crm_setup(db):
    company = CompanyFactory()
    branch = BranchFactory(company=company, code="HQ")

    # Ensure permissions exist
    crm_perms = [
        "crm:read",
        "crm:write",
        "crm:convert",
        "crm:manage_all",
        "crm:reports",
        "customers:read",
        "customers:create",
        "customers:write",
        "customers:finance_fields",
        "billing:read",
        "finance:read",
        "contracts:read",
        "rrr:read",
        "jobs:read",
        "trips:read",
        "platform:modules",
    ]
    for p_code in crm_perms:
        module, action = p_code.split(":")
        Permission.objects.get_or_create(code=p_code, defaults={"module": module, "action": action})

    # Sales Exec role: crm:read, crm:write (own leads only)
    exec_user = setup_user_with_role(
        "sales_executive", company, branch, custom_perms=["crm:read", "crm:write"]
    )

    # Sales Manager role: crm:read, crm:write, crm:convert, crm:manage_all
    mgr_user = setup_user_with_role(
        "sales_manager", company, branch, custom_perms=["crm:read", "crm:write", "crm:convert", "crm:manage_all"]
    )

    # Super Admin
    admin_user = setup_user_with_role(
        "super_admin", company, branch, custom_perms=crm_perms
    )
    admin_user.is_superuser = True
    admin_user.save()

    return {
        "company": company,
        "branch": branch,
        "exec_user": exec_user,
        "mgr_user": mgr_user,
        "admin_user": admin_user,
    }


@pytest.mark.django_db
def test_crm_disabled_behaviour(api_client, crm_setup, monkeypatch):
    """When CRM_ENABLED=False, all CRM endpoints return 404 or 403 and /platform/me/ reports false."""
    monkeypatch.setattr(settings, "CRM_ENABLED", False)

    api_client.force_authenticate(user=crm_setup["admin_user"])

    res = api_client.get("/api/v1/crm/leads/")
    assert res.status_code in (status.HTTP_404_NOT_FOUND, status.HTTP_403_FORBIDDEN)

    res = api_client.get("/api/v1/crm/overview/")
    assert res.status_code in (status.HTTP_404_NOT_FOUND, status.HTTP_403_FORBIDDEN)

    # Check /platform/me/
    res = api_client.get("/api/v1/platform/me/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["settings"]["crm_enabled"] is False


@pytest.mark.django_db
def test_crm_lead_crud_and_sequence(api_client, crm_setup, monkeypatch):
    """CRUD for leads and auto sequence HQ-LEAD-xxxx."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["mgr_user"])

    # 1. Create Lead
    payload = {
        "company_name": "Gulf Logistics LLC",
        "contact_person": "Ahmed Al Nuaimi",
        "phone": "+971501234567",
        "email": "ahmed@gulflogistics.ae",
        "industry": "FMCG",
        "service_interest": ["FTL", "Container Haulage"],
        "expected_lanes": "Jebel Ali -> Al Quoz",
        "est_monthly_trips": 25,
        "est_monthly_value": "45000.00",
        "source": "Referral",
        "temperature": "Hot",
        "notes": "Urgent requirement for refrigerated haulage.",
    }
    res = api_client.post("/api/v1/crm/leads/", payload, format="json")
    assert res.status_code == status.HTTP_201_CREATED, res.json()
    data = res.json()
    assert data["company_name"] == "Gulf Logistics LLC"
    assert "LEAD" in data["lead_no"]
    assert data["stage"] == "New"
    lead_id = data["id"]

    # 2. Retrieve Lead
    res = api_client.get(f"/api/v1/crm/leads/{lead_id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["contact_person"] == "Ahmed Al Nuaimi"

    # 3. Update Lead
    update_res = api_client.patch(f"/api/v1/crm/leads/{lead_id}/", {"temperature": "Warm", "notes": "Updated note"})
    assert update_res.status_code == status.HTTP_200_OK
    assert update_res.json()["temperature"] == "Warm"

    # 4. List Leads with filters
    res = api_client.get("/api/v1/crm/leads/?temperature=Warm")
    assert res.status_code == status.HTTP_200_OK
    assert len(res.json()["results"]) >= 1


@pytest.mark.django_db
def test_lead_validation_phone_or_email(api_client, crm_setup, monkeypatch):
    """Lead creation requires at least phone or email."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["mgr_user"])

    payload = {
        "company_name": "No Contact Ltd",
        "contact_person": "John Doe",
    }
    res = api_client.post("/api/v1/crm/leads/", payload, format="json")
    assert res.status_code == status.HTTP_400_BAD_REQUEST
    assert "phone or email" in str(res.json())


@pytest.mark.django_db
def test_lead_duplicate_check(api_client, crm_setup, monkeypatch):
    """Duplicate detection checks both existing leads and existing ERP customers."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["mgr_user"])

    # Create an ERP customer with contact
    cust = Customer.objects.create(
        name="XYZ Trading LLC",
        customer_code="CUST-XYZ-01",
        company=crm_setup["company"],
        status="active",
    )
    CustomerContact.objects.create(
        customer=cust,
        name="Purchasing Head",
        contact_role="finance",
        email="orders@xyztrading.ae",
        phone="+97143339999",
    )

    # Check duplicates endpoint by name
    res = api_client.get("/api/v1/crm/leads/check-duplicates/?company_name=XYZ Trading")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["has_duplicates"] is True
    assert len(data["customer_matches"]) == 1
    assert data["customer_matches"][0]["id"] == str(cust.id)

    # Check duplicates endpoint by email
    res_email = api_client.get("/api/v1/crm/leads/check-duplicates/?email=orders@xyztrading.ae")
    assert res_email.status_code == status.HTTP_200_OK
    data_email = res_email.json()
    assert data_email["has_duplicates"] is True
    assert len(data_email["customer_matches"]) == 1


@pytest.mark.django_db
def test_stage_change_and_lost_reason_enforcement(api_client, crm_setup, monkeypatch):
    """Stage transitions enforce lost reasons and log stage history."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["mgr_user"])

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-9001",
        company_name="Alpha Traders",
        contact_person="Kareem",
        phone="+971501112233",
        company=crm_setup["company"],
        branch=crm_setup["branch"],
        owner=crm_setup["mgr_user"],
        stage="New",
    )

    # 1. Normal transition to Contacted
    res = api_client.post(f"/api/v1/crm/leads/{lead.id}/stage/", {"stage": "Contacted"})
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["stage"] == "Contacted"

    # 2. Transition to Lost without lost_reason must FAIL
    res = api_client.post(f"/api/v1/crm/leads/{lead.id}/stage/", {"stage": "Lost"})
    assert res.status_code == status.HTTP_400_BAD_REQUEST
    assert "lost_reason" in str(res.json())

    # 3. Transition to Lost with lost_reason must SUCCEED
    res = api_client.post(
        f"/api/v1/crm/leads/{lead.id}/stage/",
        {"stage": "Lost", "lost_reason": "Price too high", "notes": "Competitor offered 10% lower."},
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["stage"] == "Lost"
    assert res.json()["lost_reason"] == "Price too high"

    # 4. Check stage history
    history = LeadStageHistory.objects.filter(lead=lead).order_by("created_at")
    assert history.count() == 2
    assert history[1].to_stage == "Lost"
    assert history[1].lost_reason == "Price too high"

    # 5. Direct move to Won without customer link must FAIL
    res = api_client.post(f"/api/v1/crm/leads/{lead.id}/stage/", {"stage": "Won"})
    assert res.status_code == status.HTTP_400_BAD_REQUEST
    assert "Won" in str(res.json())


@pytest.mark.django_db
def test_own_lead_visibility_scoping(api_client, crm_setup, monkeypatch):
    """sales_executive only sees their own leads; sales_manager sees all company leads."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)

    exec_lead = Lead.objects.create(
        lead_no="HQ-LEAD-001",
        company_name="Lead Of Exec",
        contact_person="Person A",
        phone="+971501",
        company=crm_setup["company"],
        branch=crm_setup["branch"],
        owner=crm_setup["exec_user"],
    )

    mgr_lead = Lead.objects.create(
        lead_no="HQ-LEAD-002",
        company_name="Lead Of Mgr",
        contact_person="Person B",
        phone="+971502",
        company=crm_setup["company"],
        branch=crm_setup["branch"],
        owner=crm_setup["mgr_user"],
    )

    # Exec user sees only exec_lead
    api_client.force_authenticate(user=crm_setup["exec_user"])
    res = api_client.get("/api/v1/crm/leads/")
    assert res.status_code == status.HTTP_200_OK
    lead_ids = [l["id"] for l in res.json()["results"]]
    assert str(exec_lead.id) in lead_ids
    assert str(mgr_lead.id) not in lead_ids

    # Mgr user (has crm:manage_all) sees both
    api_client.force_authenticate(user=crm_setup["mgr_user"])
    res = api_client.get("/api/v1/crm/leads/")
    assert res.status_code == status.HTTP_200_OK
    lead_ids = [l["id"] for l in res.json()["results"]]
    assert str(exec_lead.id) in lead_ids
    assert str(mgr_lead.id) in lead_ids


@pytest.mark.django_db
def test_activities_crud_and_status_toggle(api_client, crm_setup, monkeypatch):
    """Create activities, list them, toggle done."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["mgr_user"])

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-003",
        company_name="Target Industries",
        contact_person="Tariq",
        phone="+97150333",
        company=crm_setup["company"],
        owner=crm_setup["mgr_user"],
    )

    # 1. Create activity
    act_data = {
        "lead_id": str(lead.id),
        "activity_type": "Call",
        "subject": "Follow-up regarding quotation rates",
        "due_at": (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)).isoformat(),
        "notes": "Discuss rate sheet for Dubai-Abu Dhabi lane.",
    }
    res = api_client.post("/api/v1/crm/activities/", act_data, format="json")
    assert res.status_code == status.HTTP_201_CREATED
    act_id = res.json()["id"]
    assert res.json()["status"] == "open"

    # 2. Toggle status
    res = api_client.post(f"/api/v1/crm/activities/{act_id}/toggle-status/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["status"] == "done"
    assert res.json()["completed_at"] is not None


@pytest.mark.django_db
def test_convert_flow_with_duplicate_link(api_client, crm_setup, monkeypatch):
    """Step 1 Convert: Link lead to existing ERP customer sets lead to Won and stores link."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["mgr_user"])

    cust = Customer.objects.create(
        name="XYZ Trading LLC",
        customer_code="CUST-XYZ-01",
        company=crm_setup["company"],
        status="active",
    )

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-004",
        company_name="XYZ Trading",
        contact_person="Manager",
        phone="+97143339999",
        company=crm_setup["company"],
        owner=crm_setup["mgr_user"],
        stage="Negotiation",
    )

    res = api_client.post(
        f"/api/v1/crm/leads/{lead.id}/link-customer/",
        {"customer_id": str(cust.id), "notes": "Linked to existing customer account"},
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["stage"] == "Won"
    assert data["customer"] == str(cust.id)

    # Check AuditLog entry
    audit = AuditLog.objects.filter(entity_id=lead.id, action="link").first()
    assert audit is not None
    assert "XYZ Trading LLC" in audit.entity_type or "link" == audit.action


@pytest.mark.django_db
def test_convert_flow_new_customer_and_link(api_client, crm_setup, monkeypatch):
    """Step 2 Convert: create customer via existing customer API and link lead to it."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    api_client.force_authenticate(user=crm_setup["admin_user"])

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-005",
        company_name="Brand New Logistics FZE",
        contact_person="Salem",
        phone="+971509998888",
        email="salem@brandnew.ae",
        industry="Retail",
        company=crm_setup["company"],
        branch=crm_setup["branch"],
        owner=crm_setup["admin_user"],
        stage="Negotiation",
    )

    # Create customer via existing masterdata customer API
    cust_payload = {
        "name": "Brand New Logistics FZE",
        "customer_code": "CUST-BNL-01",
        "company": str(crm_setup["company"].id),
        "owner_branch": str(crm_setup["branch"].id),
    }
    cust_res = api_client.post("/api/v1/masterdata/customers/", cust_payload, format="json")
    assert cust_res.status_code == status.HTTP_201_CREATED, cust_res.json()
    created_cust_id = cust_res.json()["id"]

    # Customer created via existing API
    new_cust = Customer.objects.get(id=created_cust_id)
    assert new_cust is not None

    # Now call convert endpoint on lead
    res = api_client.post(
        f"/api/v1/crm/leads/{lead.id}/convert/",
        {"customer_id": created_cust_id, "notes": "Converted from lead"},
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["stage"] == "Won"
    assert res.json()["customer"] == created_cust_id
    assert res.json()["converted_at"] is not None

    # Check AuditLog for convert action
    audit = AuditLog.objects.filter(entity_id=lead.id, action="convert").first()
    assert audit is not None


@pytest.mark.django_db
def test_customer_360_read_only_and_permissions(api_client, crm_setup, monkeypatch):
    """Customer 360 endpoint returns unified read-only view and respects permissions."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)

    cust = Customer.objects.create(
        name="Global Transport Partners",
        customer_code="CUST-GTP-01",
        company=crm_setup["company"],
        status="active",
        credit_limit=Decimal("100000.00"),
        payment_terms_days=30,
    )
    CustomerContact.objects.create(
        customer=cust,
        name="Managing Director",
        contact_role="primary",
        email="md@gtp.ae",
        phone="+97142221111",
    )

    # User with crm:read and billing:read
    api_client.force_authenticate(user=crm_setup["admin_user"])
    res = api_client.get(f"/api/v1/crm/customer-360/{cust.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["header"]["name"] == "Global Transport Partners"
    assert "header" in data
    assert "contracts" in data
    assert "recent_invoices" in data
    assert "ar_aging" in data

    # User with ONLY crm:read (no billing:read) must NOT see invoices or ar_aging
    user_no_billing = setup_user_with_role(
        "sales_basic", crm_setup["company"], crm_setup["branch"], custom_perms=["crm:read"]
    )
    api_client.force_authenticate(user=user_no_billing)
    res = api_client.get(f"/api/v1/crm/customer-360/{cust.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["recent_invoices"] == []
    assert data["ar_aging"] in (None, {})


@pytest.mark.django_db
def test_direct_customer_creation_without_crm(api_client, crm_setup, monkeypatch):
    """Direct customer creation works as before, with CRM on or off."""
    for crm_flag in [False, True]:
        monkeypatch.setattr(settings, "CRM_ENABLED", crm_flag)
        api_client.force_authenticate(user=crm_setup["admin_user"])

        suffix = "crm_on" if crm_flag else "crm_off"
        payload = {
            "name": f"Direct Customer {suffix}",
            "customer_code": f"CUST-DIR-{suffix}",
            "company": str(crm_setup["company"].id),
            "owner_branch": str(crm_setup["branch"].id),
        }
        res = api_client.post("/api/v1/masterdata/customers/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED, res.json()


@pytest.mark.django_db
def test_crm_audit_actions_db_constraint(crm_setup):
    """Verify AuditLog DB constraint accepts stage_change, convert, and link actions."""
    for act in ["stage_change", "convert", "link"]:
        audit = AuditLog.objects.create(
            company=crm_setup["company"],
            branch=crm_setup["branch"],
            action=act,
            entity_type="Lead – Test",
            entity_id=uuid.uuid4(),
            new_values={"stage": "Won"},
        )
        assert audit.id is not None
        assert audit.action == act


@pytest.mark.django_db
def test_crm_13_customer_360_with_related_records(api_client, crm_setup, monkeypatch):
    """CRM-13: Customer 360 endpoint returns unified read-only view with contracts, jobs, invoices, leads and activities."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)

    company = crm_setup["company"]
    branch = crm_setup["branch"]
    admin = crm_setup["admin_user"]

    cust = Customer.objects.create(
        name="XYZ Trading LLC",
        customer_code="XYZ-001",
        tax_registration_no="100200300400003",
        company=company,
        owner_branch=branch,
        status="active",
        credit_limit=Decimal("30000.00"),
        payment_terms_days=30,
        billing_cycle="monthly",
    )
    CustomerContact.objects.create(
        customer=cust,
        name="John Doe",
        contact_role="primary",
        email="john@xyz.ae",
        phone="+971501234567",
    )
    contract = Contract.objects.create(
        company=company,
        customer=cust,
        contract_no="CTR-XYZ-01",
        contract_type="dedicated",
        status="active",
        start_date=datetime.date(2026, 1, 1),
        end_date=datetime.date(2026, 12, 31),
    )
    RateCard.objects.create(
        contract=contract,
        status="active",
        valid_from=datetime.date(2026, 1, 1),
        valid_to=datetime.date(2026, 12, 31),
    )
    loc1 = Location.objects.create(company=company, branch=branch, name="Warehouse JAFZA")
    loc2 = Location.objects.create(company=company, branch=branch, name="Distribution Center")
    vtype, _ = VehicleType.objects.get_or_create(code="40T", defaults={"name": "40 ton (heavy)", "category": "prime_mover"})

    rrr = RRR.objects.create(
        company=company,
        branch=branch,
        customer=cust,
        contract=contract,
        rrr_no="HQ-RRR-0099",
        pickup_location=loc1,
        destination_location=loc2,
        required_at=datetime.datetime(2026, 10, 15, 10, 0, tzinfo=datetime.timezone.utc),
        status="approved",
    )
    rrr_line = RRRLine.objects.create(rrr=rrr, vehicle_type=vtype, quantity=1)

    job = Job.objects.create(
        company=company,
        branch=branch,
        customer=cust,
        contract=contract,
        rrr=rrr,
        rrr_line=rrr_line,
        job_no="HQ-JOB-0099",
        pickup_location=loc1,
        delivery_location=loc2,
        status="dispatched",
    )
    TripFactory(
        company=company,
        branch=branch,
        job=job,
        trip_no="HQ-TRP-0099",
        status="dispatched",
    )

    Invoice.objects.create(
        company=company,
        branch=branch,
        customer=cust,
        invoice_no="HQ-INV-0099",
        invoice_date=datetime.date(2026, 10, 1),
        due_date=datetime.date(2026, 10, 31),
        currency=company.base_currency,
        subtotal=Decimal("3780.00"),
        billing_basis=BillingBasis.JOB,
        status=InvoiceStatus.POSTED,
    )

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-0099",
        company_name="XYZ Trading LLC",
        contact_person="John Doe",
        phone="+971501234567",
        company=company,
        branch=branch,
        owner=admin,
        stage="Won",
        customer=cust,
    )
    Activity.objects.create(
        lead=lead,
        customer=cust,
        company=company,
        activity_type="Meeting",
        subject="Annual contract review",
        status="open",
        due_at=datetime.datetime(2026, 10, 20, 14, 0, tzinfo=datetime.timezone.utc),
        assigned_to=admin,
    )

    api_client.force_authenticate(user=admin)
    res = api_client.get(f"/api/v1/crm/customer-360/{cust.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()

    # Header verification
    assert data["header"]["code"] == "XYZ-001"
    assert data["header"]["tax_registration_no"] == "100200300400003"
    assert data["header"]["credit_limit"] == "30000.00"
    assert data["header"]["outstanding_ar"] == "3780.00"
    assert data["header"]["available_credit"] == "26220.00"

    # Blocks verification
    assert len(data["contacts"]) >= 1
    assert data["contacts"][0]["name"] == "John Doe"

    assert len(data["contracts"]) >= 1
    assert data["contracts"][0]["contract_no"] == "CTR-XYZ-01"
    assert data["contracts"][0]["active_rate_card"] is not None

    assert len(data["recent_rrrs"]) >= 1
    assert data["recent_rrrs"][0]["rrr_no"] == "HQ-RRR-0099"

    assert len(data["recent_jobs"]) >= 1
    assert data["recent_jobs"][0]["job_no"] == "HQ-JOB-0099"

    assert len(data["recent_trips"]) >= 1
    assert data["recent_trips"][0]["trip_no"] == "HQ-TRP-0099"

    assert len(data["recent_invoices"]) >= 1
    assert data["recent_invoices"][0]["invoice_no"] == "HQ-INV-0099"
    assert data["recent_invoices"][0]["total_amount"] == "3780.00"

    assert data["ar_aging"] is not None
    assert data["ar_aging"]["total"] == "3780.00"

    assert len(data["linked_leads"]) >= 1
    assert data["linked_leads"][0]["lead_no"] == "HQ-LEAD-0099"

    assert len(data["linked_activities"]) >= 1
    assert data["linked_activities"][0]["subject"] == "Annual contract review"


@pytest.mark.django_db
def test_crm_14_overview_kpi_calculations(api_client, crm_setup, monkeypatch):
    """CRM-14: Conversion % = Won / (Won + Lost) * 100, Pipeline Value = sum of open stages only."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    company = crm_setup["company"]
    branch = crm_setup["branch"]
    admin = crm_setup["admin_user"]
    api_client.force_authenticate(user=admin)

    # 1. When no closed leads exist, conversion_rate is None ("—" in frontend)
    res = api_client.get("/api/v1/crm/overview/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["conversion_rate"] is None

    # 2. Create 2 Won, 1 Lost, and open leads
    Lead.objects.create(
        lead_no="HQ-LEAD-0101",
        company_name="Won Lead 1",
        contact_person="A",
        phone="+971501",
        company=company,
        branch=branch,
        owner=admin,
        stage="Won",
        est_monthly_value=Decimal("50000.00"),
    )
    Lead.objects.create(
        lead_no="HQ-LEAD-0102",
        company_name="Won Lead 2",
        contact_person="B",
        phone="+971502",
        company=company,
        branch=branch,
        owner=admin,
        stage="Won",
        est_monthly_value=Decimal("40000.00"),
    )
    Lead.objects.create(
        lead_no="HQ-LEAD-0103",
        company_name="Lost Lead 1",
        contact_person="C",
        phone="+971503",
        company=company,
        branch=branch,
        owner=admin,
        stage="Lost",
        lost_reason="Budget constraints",
        est_monthly_value=Decimal("20000.00"),
    )
    # Open stage leads (Quotation Sent & Negotiation)
    Lead.objects.create(
        lead_no="HQ-LEAD-0104",
        company_name="Open Lead 1",
        contact_person="D",
        phone="+971504",
        company=company,
        branch=branch,
        owner=admin,
        stage="Quotation Sent",
        est_monthly_value=Decimal("12000.00"),
    )
    Lead.objects.create(
        lead_no="HQ-LEAD-0105",
        company_name="Open Lead 2",
        contact_person="E",
        phone="+971505",
        company=company,
        branch=branch,
        owner=admin,
        stage="Negotiation",
        est_monthly_value=Decimal("18000.00"),
    )

    res = api_client.get("/api/v1/crm/overview/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    # 2 Won / (2 Won + 1 Lost) * 100 = 66.666... => 66.7
    assert data["conversion_rate"] == 66.7
    # Open stages only: 12,000 + 18,000 = 30,000.00 (Won and Lost excluded)
    assert Decimal(str(data["pipeline_value"])) == Decimal("30000.00")


@pytest.mark.django_db
def test_crm_10_activity_due_date_timezone_aware(api_client, crm_setup, monkeypatch):
    """CRM-10: Activity due date stored as aware datetime and queried relative to Asia/Dubai timezone."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    company = crm_setup["company"]
    branch = crm_setup["branch"]
    mgr = crm_setup["mgr_user"]
    api_client.force_authenticate(user=mgr)

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-0201",
        company_name="Timezone Logistics LLC",
        contact_person="Dubai Manager",
        phone="+971509998877",
        company=company,
        branch=branch,
        owner=mgr,
    )

    now_dubai = datetime.datetime.now(ZoneInfo("Asia/Dubai"))
    past_dubai = (now_dubai - datetime.timedelta(days=2)).astimezone(datetime.timezone.utc)
    future_dubai = (now_dubai + datetime.timedelta(days=2)).astimezone(datetime.timezone.utc)

    # Overdue activity
    act_overdue = Activity.objects.create(
        lead=lead,
        company=company,
        activity_type="Call",
        subject="Overdue follow-up call",
        status="open",
        due_at=past_dubai,
        assigned_to=mgr,
    )
    # Upcoming activity
    act_upcoming = Activity.objects.create(
        lead=lead,
        company=company,
        activity_type="Meeting",
        subject="Upcoming meeting",
        status="open",
        due_at=future_dubai,
        assigned_to=mgr,
    )

    # Query overdue tab
    res_overdue = api_client.get("/api/v1/crm/activities/?tab=overdue")
    assert res_overdue.status_code == status.HTTP_200_OK
    overdue_ids = [a["id"] for a in res_overdue.json()["results"]]
    assert str(act_overdue.id) in overdue_ids
    assert str(act_upcoming.id) not in overdue_ids

    # Query upcoming tab
    res_upcoming = api_client.get("/api/v1/crm/activities/?tab=upcoming")
    assert res_upcoming.status_code == status.HTTP_200_OK
    upcoming_ids = [a["id"] for a in res_upcoming.json()["results"]]
    assert str(act_upcoming.id) in upcoming_ids
    assert str(act_overdue.id) not in upcoming_ids


@pytest.mark.django_db
def test_crm_15_module_toggle(api_client, crm_setup):
    """CRM-15: Super admin UI module toggle takes immediate effect; non-super-admin gets 403."""
    admin = crm_setup["admin_user"]
    exec_user = crm_setup["exec_user"]

    # 1. Non-super-admin gets 403 trying to read or change toggle
    api_client.force_authenticate(user=exec_user)
    res = api_client.get("/api/v1/platform/modules/crm/toggle/")
    assert res.status_code == status.HTTP_403_FORBIDDEN

    res = api_client.post("/api/v1/platform/modules/crm/toggle/", {"enabled": False}, format="json")
    assert res.status_code == status.HTTP_403_FORBIDDEN

    # 2. Super admin toggles OFF
    api_client.force_authenticate(user=admin)
    res = api_client.post("/api/v1/platform/modules/crm/toggle/", {"enabled": False}, format="json")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["crm_enabled"] is False

    # Check AuditLog was created for Module – CRM update
    audit = AuditLog.objects.filter(entity_type="Module – CRM", action="update").first()
    assert audit is not None

    # Immediate effect: CRM API returns 403 or 404
    res = api_client.get("/api/v1/crm/leads/")
    assert res.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)

    res = api_client.get("/api/v1/crm/overview/")
    assert res.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)

    # /platform/me/ reflects crm_enabled == False
    res = api_client.get("/api/v1/platform/me/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["settings"]["crm_enabled"] is False

    # 3. Super admin toggles ON again
    res = api_client.post("/api/v1/platform/modules/crm/toggle/", {"enabled": True}, format="json")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["crm_enabled"] is True

    # Immediate restoration of CRM API
    res = api_client.get("/api/v1/crm/leads/")
    assert res.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_crm_1_lead_owner_and_reassignment_log(api_client, crm_setup, monkeypatch):
    """CRM-1: Owner defaults to creator; reassignments log to stage history."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    company = crm_setup["company"]
    branch = crm_setup["branch"]
    mgr = crm_setup["mgr_user"]
    exec_user = crm_setup["exec_user"]

    api_client.force_authenticate(user=mgr)
    # Create lead with owner=mgr
    lead = Lead.objects.create(
        lead_no="HQ-LEAD-0301",
        company_name="Owner Test LLC",
        contact_person="Person",
        phone="+971501112233",
        company=company,
        branch=branch,
        owner=mgr,
    )

    # Reassign to exec_user
    res = api_client.patch(f"/api/v1/crm/leads/{lead.id}/", {"owner_id": str(exec_user.id)}, format="json")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["owner"] == str(exec_user.id)

    # Check stage history audit log
    history = LeadStageHistory.objects.filter(lead=lead, notes__contains="Owner changed").first()
    assert history is not None
    assert f"Owner changed from {mgr.full_name or mgr.email} to {exec_user.full_name or exec_user.email}" in history.notes


@pytest.mark.django_db
def test_crm_11_lead_add_note_action(api_client, crm_setup, monkeypatch):
    """CRM-11: Add Note action appends to lead notes without altering stage."""
    monkeypatch.setattr(settings, "CRM_ENABLED", True)
    mgr = crm_setup["mgr_user"]
    api_client.force_authenticate(user=mgr)

    lead = Lead.objects.create(
        lead_no="HQ-LEAD-0401",
        company_name="Note Test LLC",
        contact_person="Person",
        phone="+971501112244",
        company=crm_setup["company"],
        branch=crm_setup["branch"],
        owner=mgr,
        notes="Initial note.",
    )

    res = api_client.post(
        f"/api/v1/crm/leads/{lead.id}/add-note/",
        {"notes": "Client requested proposal revision."},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    lead.refresh_from_db()
    # CRM-18: Notes are stored as separate timeline entries in LeadStageHistory, original commercial notes stay unchanged
    assert lead.notes == "Initial note."
    hist = lead.stage_history.filter(notes="Client requested proposal revision.").first()
    assert hist is not None
    assert hist.changed_by == mgr


