import datetime
from decimal import Decimal
import uuid
import pytest
from rest_framework import status
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
    RolePermissionChangeLog,
)
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    DepartmentFactory,
    RoleFactory,
    UserFactory,
)
from apps.platform.services.approval_service import submit_for_approval, act_on_approval
from apps.masterdata.models import Customer, Contract, RateCard, Location
from apps.billing.models import Invoice, InvoiceStatus, BillingBasis
from core.exceptions import BusinessRuleViolation, PermissionDeniedError


@pytest.mark.django_db
def test_p1_role_permission_toggle(api_client):
    company = CompanyFactory()
    role_super = Role.objects.get(code="super_admin")
    super_admin = UserFactory()
    UserRoleAssignment.objects.create(
        user=super_admin, role=role_super, company=company, valid_from=datetime.date(2026, 1, 1)
    )

    test_role, _ = Role.objects.get_or_create(code="custom_role", defaults={"name": "Custom Role"})
    api_client.force_authenticate(user=super_admin)

    # 1. Grant permission
    res = api_client.post(
        f"/api/v1/platform/roles/{test_role.id}/toggle-permission/",
        {"permission_code": "trips:read", "granted": True, "note": "Enabling trips read"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["granted"] is True
    assert RolePermission.objects.filter(role=test_role, permission__code="trips:read").exists()
    assert RolePermissionChangeLog.objects.filter(role=test_role, permission__code="trips:read", action="grant").exists()

    # 2. Grant permissions triggering maker-checker conflict warning
    api_client.post(
        f"/api/v1/platform/roles/{test_role.id}/toggle-permission/",
        {"permission_code": "ratecards:create", "granted": True},
        format="json",
    )
    res_conflict = api_client.post(
        f"/api/v1/platform/roles/{test_role.id}/toggle-permission/",
        {"permission_code": "ratecards:activate", "granted": True},
        format="json",
    )
    assert res_conflict.status_code == status.HTTP_200_OK
    assert len(res_conflict.json()["warnings"]) > 0

    # 3. Revoke permission
    res_revoke = api_client.post(
        f"/api/v1/platform/roles/{test_role.id}/toggle-permission/",
        {"permission_code": "trips:read", "granted": False},
        format="json",
    )
    assert res_revoke.status_code == status.HTTP_200_OK
    assert res_revoke.json()["granted"] is False
    assert not RolePermission.objects.filter(role=test_role, permission__code="trips:read").exists()


@pytest.mark.django_db
def test_p3_customer_finance_fields_and_invoice_blocking(api_client):
    company = CompanyFactory()
    user_ops = UserFactory()
    role_ops = Role.objects.get(code="ops_manager")
    UserRoleAssignment.objects.create(
        user=user_ops, role=role_ops, company=company, valid_from=datetime.date(2026, 1, 1)
    )

    api_client.force_authenticate(user=user_ops)

    # 1. Create customer without finance fields -> status pending_finance_review
    res_cust = api_client.post(
        "/api/v1/masterdata/customers/",
        {
            "customer_code": "CUST-P3-001",
            "name": "Pending Review Logistics",
            "company": str(company.id),
        },
        format="json",
    )
    assert res_cust.status_code == status.HTTP_201_CREATED
    assert res_cust.json()["status"] == "pending_finance_review"
    cust_id = res_cust.json()["id"]

    # 2. Attempting to set credit_limit without customers:finance_fields fails (400 validation error)
    user_writer = UserFactory()
    role_writer, _ = Role.objects.get_or_create(code="writer_role", defaults={"name": "Writer Role"})
    p_read, _ = Permission.objects.get_or_create(code="customers:read", defaults={"module": "customers", "action": "read"})
    p_write, _ = Permission.objects.get_or_create(code="customers:write", defaults={"module": "customers", "action": "write"})
    RolePermission.objects.get_or_create(role=role_writer, permission=p_read)
    RolePermission.objects.get_or_create(role=role_writer, permission=p_write)
    UserRoleAssignment.objects.create(
        user=user_writer, role=role_writer, company=company, valid_from=datetime.date(2026, 1, 1)
    )
    api_client.force_authenticate(user=user_writer)

    res_patch = api_client.patch(
        f"/api/v1/masterdata/customers/{cust_id}/",
        {"credit_limit": "50000.00"},
        format="json",
    )
    assert res_patch.status_code == status.HTTP_400_BAD_REQUEST
    assert "credit_limit" in str(res_patch.json())

    # 3. User with customers:finance_fields can update it
    user_fin = UserFactory()
    role_fin = Role.objects.get(code="finance_manager")
    UserRoleAssignment.objects.create(
        user=user_fin, role=role_fin, company=company, valid_from=datetime.date(2026, 1, 1)
    )
    api_client.force_authenticate(user=user_fin)

    res_patch_fin = api_client.patch(
        f"/api/v1/masterdata/customers/{cust_id}/",
        {"credit_limit": "50000.00", "tax_registration_no": "100123456700003", "status": "active"},
        format="json",
    )
    assert res_patch_fin.status_code == status.HTTP_200_OK
    assert res_patch_fin.json()["status"] == "active"


@pytest.mark.django_db
def test_p4_rate_cards_create_and_activate(api_client):
    company = CompanyFactory()
    user_creator = UserFactory()
    role_ops = Role.objects.get(code="ops_manager")  # has ratecards:create, but NOT ratecards:activate
    UserRoleAssignment.objects.create(
        user=user_creator, role=role_ops, company=company, valid_from=datetime.date(2026, 1, 1)
    )

    customer = Customer.objects.create(
        company=company, customer_code="CUST-P4-001", name="P4 Customer", status="active"
    )
    contract = Contract.objects.create(
        company=company, customer=customer, contract_no="CTR-P4-001", start_date=datetime.date(2026, 1, 1)
    )

    api_client.force_authenticate(user=user_creator)

    # 1. Can create draft rate card
    res_create = api_client.post(
        "/api/v1/masterdata/rate-cards/",
        {
            "contract": str(contract.id),
            "valid_from": "2026-10-01",
            "status": "draft",
        },
        format="json",
    )
    assert res_create.status_code == status.HTTP_201_CREATED
    card_id = res_create.json()["id"]

    # 2. Cannot activate rate card
    res_act = api_client.post(f"/api/v1/masterdata/rate-cards/{card_id}/activate/")
    assert res_act.status_code == status.HTTP_403_FORBIDDEN

    # 3. User with ratecards:activate can activate
    user_activator = UserFactory()
    role_fin = Role.objects.get(code="finance_manager")
    UserRoleAssignment.objects.create(
        user=user_activator, role=role_fin, company=company, valid_from=datetime.date(2026, 1, 1)
    )
    api_client.force_authenticate(user=user_activator)
    res_act_ok = api_client.post(f"/api/v1/masterdata/rate-cards/{card_id}/activate/")
    assert res_act_ok.status_code == status.HTTP_200_OK
    assert res_act_ok.json()["status"] == "active"


@pytest.mark.django_db
def test_p5_approval_rules_approver_types(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    dept_ops = DepartmentFactory(company=company, code="OPS", name="Operations")
    dept_fin = DepartmentFactory(company=company, code="FIN", name="Finance")

    user_specific = UserFactory(department=dept_ops)
    user_other = UserFactory(department=dept_fin)
    requester = UserFactory(department=dept_ops)

    # Rule 1: Approver type is 'user'
    rule_user = ApprovalRule.objects.create(
        company=company,
        document_type="expense",
        level=1,
        approver_type="user",
        approver_user=user_specific,
        min_amount=Decimal("0.00"),
    )

    req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="expense",
        document_id=uuid.uuid4(),
        amount=Decimal("300.00"),
        requested_by=requester,
    )

    # user_other cannot act on this request
    with pytest.raises(PermissionDeniedError):
        act_on_approval(req.id, action="approved", actor=user_other)

    # user_specific can act
    res = act_on_approval(req.id, action="approved", actor=user_specific)
    assert res.status == "approved"


@pytest.mark.django_db
def test_p6_super_admin_self_override():
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    role_super = Role.objects.get(code="super_admin")
    super_admin = UserFactory()
    UserRoleAssignment.objects.create(
        user=super_admin, role=role_super, company=company, valid_from=datetime.date(2026, 1, 1)
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="expense",
        level=1,
        approver_role=role_super,
        min_amount=Decimal("0.00"),
    )

    req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="expense",
        document_id=uuid.uuid4(),
        amount=Decimal("1000.00"),
        requested_by=super_admin,
    )

    # 1. Normal approval attempt blocked by Maker-Checker
    with pytest.raises(PermissionDeniedError):
        act_on_approval(req.id, action="approved", comment="Normal approval", actor=super_admin, self_override=False)

    # 2. Self-override attempt with empty reason raises error
    with pytest.raises(BusinessRuleViolation):
        act_on_approval(req.id, action="approved", comment="", actor=super_admin, self_override=True)

    # 3. Self-override attempt with reason succeeds and flags record
    acted = act_on_approval(
        req.id,
        action="approved",
        comment="Executive emergency expense approval",
        actor=super_admin,
        self_override=True,
    )
    assert acted.status == "approved"
    assert acted.self_approved is True
    assert acted.self_override_reason == "Executive emergency expense approval"
