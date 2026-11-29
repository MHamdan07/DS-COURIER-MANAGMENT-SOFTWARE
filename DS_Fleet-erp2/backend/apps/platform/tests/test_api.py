import datetime
from decimal import Decimal
import uuid
from django.utils import timezone
import pytest
from rest_framework import status
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    Currency,
    LoginHistory,
    Permission,
    Role,
    RolePermission,
    Setting,
    UserRoleAssignment,
)
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    DepartmentFactory,
    RoleFactory,
    UserFactory,
)


@pytest.mark.django_db
def test_unauthenticated_api_access(api_client):
    response = api_client.get("/api/v1/platform/currencies/")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "error" in response.json()
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


@pytest.mark.django_db
def test_user_me_endpoint(api_client):
    user = UserFactory()
    company = CompanyFactory()
    role = RoleFactory(code="ops_officer")
    perm = Permission.objects.get_or_create(code="platform:read", defaults={"module": "platform", "action": "read"})[0]
    RolePermission.objects.get_or_create(role=role, permission=perm)

    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    api_client.force_authenticate(user=user)
    response = api_client.get("/api/v1/platform/me/")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert data["id"] == str(user.id)
    assert data["email"] == user.email
    assert "ops_officer" in data["roles"]
    assert "platform:read" in data["permissions"]
    assert len(data["companies"]) >= 1
    assert "settings" in data
    assert "currency_code" in data["settings"]
    assert "timezone" in data["settings"]
    assert "date_format" in data["settings"]


@pytest.mark.django_db
def test_user_me_endpoint_company_settings_override(api_client):
    user = UserFactory()
    company = CompanyFactory()
    role = RoleFactory(code="ops_officer")

    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    # Set company-specific currency override
    Setting.objects.create(
        company=company,
        setting_key="currency_code",
        setting_value="SAR",
    )

    api_client.force_authenticate(user=user)
    response = api_client.get("/api/v1/platform/me/")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["settings"]["currency_code"] == "SAR"
    assert data["settings"]["timezone"] in ["Asia/Dubai", "UTC"] or len(data["settings"]["timezone"]) > 0
    assert "date_format" in data["settings"]


@pytest.mark.django_db
def test_users_api_patch_only_no_post_no_delete(api_client):
    user = UserFactory()
    target_user = UserFactory(full_name="Original Name")
    dept = DepartmentFactory()

    # Grant users:read and users:write
    role = RoleFactory()
    for code, act in [("users:read", "read"), ("users:write", "write")]:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": "users", "action": act})
        RolePermission.objects.get_or_create(role=role, permission=p)

    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=dept.company,
        valid_from=datetime.date(2026, 1, 1),
    )

    api_client.force_authenticate(user=user)

    # 1. GET list and retrieve
    res = api_client.get(f"/api/v1/platform/users/{target_user.id}/")
    assert res.status_code == status.HTTP_200_OK

    # 2. PATCH update allowed
    patch_res = api_client.patch(
        f"/api/v1/platform/users/{target_user.id}/",
        {"full_name": "Updated Name", "phone": "+971501234567"},
    )
    assert patch_res.status_code == status.HTTP_200_OK
    target_user.refresh_from_db()
    assert target_user.full_name == "Updated Name"

    # 3. POST create not allowed (HTTP 405 Method Not Allowed)
    post_res = api_client.post(
        "/api/v1/platform/users/",
        {"email": "newuser@example.com", "full_name": "New User"},
    )
    assert post_res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    # 4. DELETE destroy not allowed (HTTP 405 Method Not Allowed)
    del_res = api_client.delete(f"/api/v1/platform/users/{target_user.id}/")
    assert del_res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


@pytest.mark.django_db
def test_login_history_scoping(api_client):
    user1 = UserFactory()
    user2 = UserFactory()

    # User 1 has no audit:read; user 2 has audit:read
    role_audit = RoleFactory()
    perm_audit, _ = Permission.objects.get_or_create(code="audit:read", defaults={"module": "audit", "action": "read"})
    RolePermission.objects.get_or_create(role=role_audit, permission=perm_audit)
    UserRoleAssignment.objects.create(
        user=user2,
        role=role_audit,
        company=CompanyFactory(),
        valid_from=datetime.date(2026, 1, 1),
    )

    LoginHistory.objects.create(user=user1, success=True, ip_address="192.168.1.1")
    LoginHistory.objects.create(user=user2, success=True, ip_address="192.168.1.2")

    # User 1 should only see their own login history
    api_client.force_authenticate(user=user1)
    res1 = api_client.get("/api/v1/platform/login-history/")
    assert res1.status_code == status.HTTP_200_OK
    assert res1.json()["count"] == 1
    assert res1.json()["results"][0]["user"] == str(user1.id)

    # User 2 (audit:read) sees all login history
    api_client.force_authenticate(user=user2)
    res2 = api_client.get("/api/v1/platform/login-history/")
    assert res2.status_code == status.HTTP_200_OK
    assert res2.json()["count"] >= 2


@pytest.mark.django_db
def test_approval_action_endpoint(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    requester = UserFactory()
    approver = UserFactory()
    role = RoleFactory(code="billing_manager")

    # Approvals permissions
    for code, act in [("approvals:read", "read"), ("approvals:write", "write")]:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": "approvals", "action": act})
        RolePermission.objects.get_or_create(role=role, permission=p)

    UserRoleAssignment.objects.create(
        user=approver,
        role=role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="invoice",
        min_amount=Decimal("0.00"),
        level=1,
        approver_role=role,
        approver_scope="same_branch",
    )

    appr_req = ApprovalRequest.objects.create(
        company=company,
        branch=branch,
        document_type="invoice",
        document_id=uuid.uuid4(),
        amount=Decimal("1500.00"),
        requested_by=requester,
        current_level=1,
        required_levels=1,
        status="pending",
    )

    api_client.force_authenticate(user=approver)
    res = api_client.post(
        f"/api/v1/platform/approval-requests/{appr_req.id}/act/",
        {"action": "approved", "comment": "Verified and signed."},
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["status"] == "approved"
    assert res.json()["closed_at"] is not None


@pytest.mark.django_db
def test_company_scoping(api_client):
    user = UserFactory()
    co_a = CompanyFactory(code="CO_A")
    co_b = CompanyFactory(code="CO_B")
    br_a = BranchFactory(company=co_a, code="BR_A")
    br_b = BranchFactory(company=co_b, code="BR_B")

    role = RoleFactory()
    p, _ = Permission.objects.get_or_create(code="platform:read", defaults={"module": "platform", "action": "read"})
    RolePermission.objects.get_or_create(role=role, permission=p)

    # Assign user to Company A only
    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=co_a,
        branch=br_a,
        valid_from=datetime.date(2026, 1, 1),
    )

    api_client.force_authenticate(user=user)

    # Branch list should only return br_a
    res = api_client.get("/api/v1/platform/branches/")
    assert res.status_code == status.HTTP_200_OK
    branch_codes = [b["code"] for b in res.json()["results"]]
    assert "BR_A" in branch_codes
    assert "BR_B" not in branch_codes


@pytest.mark.django_db
def test_approval_request_can_act(api_client):
    company = CompanyFactory()
    branch_a = BranchFactory(company=company, code="BR_A")
    branch_b = BranchFactory(company=company, code="BR_B")

    role = RoleFactory(code="manager")
    for code, act in [("approvals:read", "read"), ("approvals:write", "write")]:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": "approvals", "action": act})
        RolePermission.objects.get_or_create(role=role, permission=p)

    requester = UserFactory()
    approver_a = UserFactory()
    approver_b = UserFactory()
    random_user = UserFactory()

    # Requester also assigned role in branch_a to verify maker-checker rule
    UserRoleAssignment.objects.create(
        user=requester,
        role=role,
        company=company,
        branch=branch_a,
        valid_from=datetime.date(2026, 1, 1),
    )
    # approver_a assigned to branch_a
    UserRoleAssignment.objects.create(
        user=approver_a,
        role=role,
        company=company,
        branch=branch_a,
        valid_from=datetime.date(2026, 1, 1),
    )
    viewer_role = RoleFactory(code="viewer")
    p_read, _ = Permission.objects.get_or_create(code="approvals:read", defaults={"module": "approvals", "action": "read"})
    RolePermission.objects.get_or_create(role=viewer_role, permission=p_read)

    # approver_b assigned manager role to branch_b, but company-wide viewer role so they can view requests
    UserRoleAssignment.objects.create(
        user=approver_b,
        role=viewer_role,
        company=company,
        branch=None,
        valid_from=datetime.date(2026, 1, 1),
    )
    UserRoleAssignment.objects.create(
        user=approver_b,
        role=role,
        company=company,
        branch=branch_b,
        valid_from=datetime.date(2026, 1, 1),
    )
    # random_user has approvals:read permission but not manager role
    UserRoleAssignment.objects.create(
        user=random_user,
        role=viewer_role,
        company=company,
        branch=branch_a,
        valid_from=datetime.date(2026, 1, 1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="invoice",
        min_amount=Decimal("0.00"),
        level=1,
        approver_role=role,
        approver_scope="same_branch",
    )

    appr_req = ApprovalRequest.objects.create(
        company=company,
        branch=branch_a,
        document_type="invoice",
        document_id=uuid.uuid4(),
        amount=Decimal("2000.00"),
        requested_by=requester,
        current_level=1,
        required_levels=1,
        status="pending",
    )

    # 1. Approver in branch A should have can_act == True
    api_client.force_authenticate(user=approver_a)
    res = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["can_act"] is True

    # 2. Requester should have can_act == False (maker != checker)
    api_client.force_authenticate(user=requester)
    res = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["can_act"] is False

    # 3. Approver in branch B should have can_act == False (same_branch scope violation)
    api_client.force_authenticate(user=approver_b)
    res = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["can_act"] is False

    # 4. Random user without approver role should have can_act == False
    api_client.force_authenticate(user=random_user)
    res = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["can_act"] is False

    # 5. Non-pending request should have can_act == False even for approver_a
    appr_req.status = "approved"
    appr_req.save()
    api_client.force_authenticate(user=approver_a)
    res = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["can_act"] is False


@pytest.mark.django_db
def test_financial_period_period_no_derivation_and_edit_rules(api_client):
    from apps.platform.models import FinancialPeriod
    from apps.finance.tests.factories import FinancialPostingFactory

    company = CompanyFactory()
    user = UserFactory()
    role = RoleFactory(code="finance_manager")
    perm = Permission.objects.get_or_create(code="finance:close_period", defaults={"module": "finance", "action": "close_period"})[0]
    RolePermission.objects.get_or_create(role=role, permission=perm)
    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    api_client.force_authenticate(user=user)

    # 1. Create a period for September 2026 - even if period_no=1 is passed, it derives to 9
    res = api_client.post(
        "/api/v1/platform/financial-periods/",
        {
            "company": str(company.id),
            "fiscal_year": 2026,
            "period_no": 1,
            "start_date": "2026-09-01",
            "end_date": "2026-09-30",
            "status": "open",
        },
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    data = res.json()
    assert data["period_no"] == 9
    assert "Sep 2026 – FY2026 P9" in data["name"]

    period_id = data["id"]
    period = FinancialPeriod.objects.get(id=period_id)
    assert period.period_no == 9

    # 2. Edit an open period with no postings -> succeeds
    res_edit = api_client.patch(
        f"/api/v1/platform/financial-periods/{period_id}/",
        {"end_date": "2026-09-29"},
        format="json",
    )
    assert res_edit.status_code == status.HTTP_200_OK
    period.refresh_from_db()
    assert str(period.end_date) == "2026-09-29"

    # 3. Add a financial posting to this period
    FinancialPostingFactory(
        company=company,
        financial_period=period,
        posting_date=datetime.date(2026, 9, 15),
    )

    # 4. Attempt to edit dates when postings exist -> fails with 400 validation error
    res_edit_fail = api_client.patch(
        f"/api/v1/platform/financial-periods/{period_id}/",
        {"end_date": "2026-09-30"},
        format="json",
    )
    assert res_edit_fail.status_code == status.HTTP_400_BAD_REQUEST
    assert "Cannot edit dates or period number of a financial period that already contains journal postings" in str(res_edit_fail.json())


@pytest.mark.django_db
def test_super_admin_can_approve_another_user_request(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    role_ops, _ = Role.objects.get_or_create(code="ops_manager", defaults={"name": "Operations Manager"})
    role_super, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})

    ali = UserFactory()
    super_admin = UserFactory()

    UserRoleAssignment.objects.create(
        user=ali,
        role=role_ops,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )
    UserRoleAssignment.objects.create(
        user=super_admin,
        role=role_super,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="rrr",
        level=1,
        approver_role=role_ops,
        approver_scope="same_branch",
        min_amount=Decimal("0.00"),
    )

    from apps.operations.tests.factories import RRRFactory
    rrr = RRRFactory(company=company, branch=branch, rrr_no="HQ-RRR-0004", status="submitted")

    from apps.platform.services.approval_service import submit_for_approval
    appr_req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="rrr",
        document_id=rrr.id,
        amount=Decimal("0.00"),
        requested_by=ali,
    )

    api_client.force_authenticate(user=super_admin)
    res = api_client.post(
        f"/api/v1/platform/approval-requests/{appr_req.id}/act/",
        {"action": "approved", "comment": "Approved by super admin fallback"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["status"] == "approved"
    appr_req.refresh_from_db()
    assert appr_req.status == "approved"


@pytest.mark.django_db
def test_super_admin_cannot_approve_own_request(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    role_super, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    super_admin = UserFactory()

    UserRoleAssignment.objects.create(
        user=super_admin,
        role=role_super,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="expense",
        level=1,
        approver_role=role_super,
        approver_scope="company",
        min_amount=Decimal("0.00"),
    )

    from apps.platform.services.approval_service import submit_for_approval
    appr_req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="expense",
        document_id=uuid.uuid4(),
        amount=Decimal("500.00"),
        requested_by=super_admin,
    )

    api_client.force_authenticate(user=super_admin)
    res = api_client.post(
        f"/api/v1/platform/approval-requests/{appr_req.id}/act/",
        {"action": "approved", "comment": "Self approval attempt"},
        format="json",
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN
    assert "Maker-checker violation" in str(res.json())


@pytest.mark.django_db
def test_ops_manager_cannot_approve_own_request(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    role_ops, _ = Role.objects.get_or_create(code="ops_manager", defaults={"name": "Operations Manager"})
    ali = UserFactory()

    UserRoleAssignment.objects.create(
        user=ali,
        role=role_ops,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="rrr",
        level=1,
        approver_role=role_ops,
        approver_scope="same_branch",
        min_amount=Decimal("0.00"),
    )

    from apps.operations.tests.factories import RRRFactory
    rrr = RRRFactory(company=company, branch=branch, rrr_no="HQ-RRR-0005", status="submitted")

    from apps.platform.services.approval_service import submit_for_approval
    appr_req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="rrr",
        document_id=rrr.id,
        amount=Decimal("0.00"),
        requested_by=ali,
    )

    api_client.force_authenticate(user=ali)
    res = api_client.post(
        f"/api/v1/platform/approval-requests/{appr_req.id}/act/",
        {"action": "approved", "comment": "Self approval attempt"},
        format="json",
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN
    assert "Maker-checker violation" in str(res.json())


@pytest.mark.django_db
def test_approvals_list_returns_document_numbers(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    role_ops, _ = Role.objects.get_or_create(code="ops_manager", defaults={"name": "Operations Manager"})
    role_super, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})

    ali = UserFactory()
    super_admin = UserFactory()

    UserRoleAssignment.objects.create(
        user=ali,
        role=role_ops,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )
    UserRoleAssignment.objects.create(
        user=super_admin,
        role=role_super,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="rrr",
        level=1,
        approver_role=role_ops,
        approver_scope="same_branch",
        min_amount=Decimal("0.00"),
    )

    from apps.operations.tests.factories import RRRFactory
    rrr = RRRFactory(company=company, branch=branch, rrr_no="HQ-RRR-0004", status="submitted")

    from apps.platform.services.approval_service import submit_for_approval
    appr_req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="rrr",
        document_id=rrr.id,
        amount=Decimal("0.00"),
        requested_by=ali,
    )

    # 1. Super admin views approval requests list
    api_client.force_authenticate(user=super_admin)
    res = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["document_number"] == "HQ-RRR-0004"
    assert data["awaiting_role_name"] == "Operations Manager"
    assert data["no_other_approver"] is True
    assert data["can_act"] is True

    # 2. Requester (Ali) views the same request: can_act is False (maker-checker)
    api_client.force_authenticate(user=ali)
    res_ali = api_client.get(f"/api/v1/platform/approval-requests/{appr_req.id}/")
    assert res_ali.status_code == status.HTTP_200_OK
    data_ali = res_ali.json()
    assert data_ali["document_number"] == "HQ-RRR-0004"
    assert data_ali["can_act"] is False
    assert data_ali["no_other_approver"] is True


@pytest.mark.django_db
def test_assign_revoke_and_reassign_role(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    admin_user = UserFactory()
    role_super = RoleFactory(code="super_admin")
    UserRoleAssignment.objects.create(
        user=admin_user,
        role=role_super,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )
    api_client.force_authenticate(user=admin_user)

    target_user = UserFactory()
    role_target = RoleFactory(code="finance_officer")

    # 1. Assign role initially
    payload = {
        "user": str(target_user.id),
        "role": str(role_target.id),
        "company": str(company.id),
        "branch": str(branch.id),
    }
    resp1 = api_client.post("/api/v1/platform/user-role-assignments/", payload)
    assert resp1.status_code == status.HTTP_201_CREATED
    data1 = resp1.json()
    assignment_id = data1["id"]
    assert data1["role"] == str(role_target.id)
    assert data1["valid_to"] is None

    # 2. Duplicate active assignment returns 400 with "User already has this role."
    resp_dup = api_client.post("/api/v1/platform/user-role-assignments/", payload)
    assert resp_dup.status_code == status.HTTP_400_BAD_REQUEST
    assert "User already has this role" in str(resp_dup.json())

    # 3. Revoke the role via DELETE
    resp_del = api_client.delete(f"/api/v1/platform/user-role-assignments/{assignment_id}/")
    assert resp_del.status_code == status.HTTP_204_NO_CONTENT

    # 4. Re-assign role succeeds
    resp_reassign = api_client.post("/api/v1/platform/user-role-assignments/", payload)
    assert resp_reassign.status_code == status.HTTP_201_CREATED
    assert resp_reassign.json()["role"] == str(role_target.id)


@pytest.mark.django_db
def test_duplicate_active_assignment_returns_400(api_client):
    company = CompanyFactory()
    admin_user = UserFactory()
    role_super = RoleFactory(code="super_admin")
    UserRoleAssignment.objects.create(
        user=admin_user,
        role=role_super,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )
    api_client.force_authenticate(user=admin_user)

    target_user = UserFactory()
    role_target = RoleFactory(code="auditor")

    payload = {
        "user": str(target_user.id),
        "role": str(role_target.id),
        "company": str(company.id),
    }
    resp1 = api_client.post("/api/v1/platform/user-role-assignments/", payload)
    assert resp1.status_code == status.HTTP_201_CREATED

    resp2 = api_client.post("/api/v1/platform/user-role-assignments/", payload)
    assert resp2.status_code == status.HTTP_400_BAD_REQUEST
    data2 = resp2.json()
    assert "error" in data2
    assert "User already has this role" in data2["error"]["message"]


@pytest.mark.django_db
def test_reassign_expired_role_reactivates_assignment(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    admin_user = UserFactory()
    role_super = RoleFactory(code="super_admin")
    UserRoleAssignment.objects.create(
        user=admin_user,
        role=role_super,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )
    api_client.force_authenticate(user=admin_user)

    target_user = UserFactory()
    role_target = RoleFactory(code="store_keeper")

    # Create an expired assignment (valid_to in the past)
    yesterday = timezone.localdate() - datetime.timedelta(days=2)
    past_start = yesterday - datetime.timedelta(days=30)
    ura = UserRoleAssignment.objects.create(
        user=target_user,
        role=role_target,
        company=company,
        branch=branch,
        valid_from=past_start,
        valid_to=yesterday,
    )

    payload = {
        "user": str(target_user.id),
        "role": str(role_target.id),
        "company": str(company.id),
        "branch": str(branch.id),
    }
    resp = api_client.post("/api/v1/platform/user-role-assignments/", payload)
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert data["id"] == str(ura.id)  # Reactivated existing assignment
    assert data["valid_to"] is None
    ura.refresh_from_db()
    assert ura.valid_to is None

