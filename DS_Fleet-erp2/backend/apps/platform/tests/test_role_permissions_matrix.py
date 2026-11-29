import datetime
from decimal import Decimal
import uuid
import pytest
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from core.exceptions import PermissionDeniedError
from core.permissions import can, is_user_signatory_for_document
from apps.operations.permissions import RRRPermission
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
)
from apps.platform.services.approval_service import (
    act_on_approval,
    submit_for_approval,
)
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    RoleFactory,
    UserFactory,
)


from apps.platform.permissions_registry import ALL_PERMISSIONS

ALL_PERMISSION_CODES = [code for code, _, _ in ALL_PERMISSIONS]



@pytest.mark.django_db
def test_all_permission_codes_exist_and_assigned_to_super_admin():
    """
    Test 1: Every permission code used in code exists in the registry
    and is assigned to super_admin.
    """
    company = CompanyFactory()
    super_admin_role, _ = Role.objects.get_or_create(
        code="super_admin",
        defaults={"name": "Super Administrator", "description": "Full access to all system features", "is_system": True},
    )

    # Ensure all permission objects exist
    for code, module, action in ALL_PERMISSIONS:
        perm, _ = Permission.objects.get_or_create(
            code=code,
            defaults={"module": module, "action": action},
        )
        RolePermission.objects.get_or_create(role=super_admin_role, permission=perm)

    # Verify all permissions are present in the registry
    registry_codes = set(Permission.objects.values_list("code", flat=True))
    for code in ALL_PERMISSION_CODES:
        assert code in registry_codes, f"Permission code {code} missing from registry"

    # Verify super_admin has all assigned
    super_admin_perms = set(
        RolePermission.objects.filter(role=super_admin_role).values_list("permission__code", flat=True)
    )
    for code in ALL_PERMISSION_CODES:
        assert code in super_admin_perms, f"Permission code {code} not assigned to super_admin"

    # Verify a user holding super_admin evaluates can(user, code) == True for every code
    super_user = UserFactory()
    UserRoleAssignment.objects.create(
        user=super_user,
        role=super_admin_role,
        company=company,
        valid_from=timezone.now().date() - datetime.timedelta(days=1),
    )
    for code in ALL_PERMISSION_CODES:
        assert can(super_user, code) is True, f"can(super_admin, '{code}') should be True"


@pytest.mark.django_db
def test_ops_manager_can_view_and_approve_rrr_routed_to_it():
    """
    Test 2: ops_manager can view and approve an RRR routed to it.
    """
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    ops_role, _ = Role.objects.get_or_create(
        code="ops_manager",
        defaults={"name": "Operations Manager", "description": "Operations management", "is_system": True},
    )
    super_role, _ = Role.objects.get_or_create(
        code="super_admin",
        defaults={"name": "Super Administrator", "description": "Full access", "is_system": True},
    )

    # Seed permissions for ops_manager
    for code in ["rrr:read", "rrr:write", "approvals:read", "approvals:write", "jobs:read"]:
        module, action = code.split(":", 1)
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": module, "action": action})
        RolePermission.objects.get_or_create(role=ops_role, permission=p)

    creator_super_admin = UserFactory()
    UserRoleAssignment.objects.create(
        user=creator_super_admin,
        role=super_role,
        company=company,
        valid_from=timezone.now().date() - datetime.timedelta(days=1),
    )

    approver_ops_manager = UserFactory()
    UserRoleAssignment.objects.create(
        user=approver_ops_manager,
        role=ops_role,
        company=company,
        branch=branch,
        valid_from=timezone.now().date() - datetime.timedelta(days=1),
    )

    # Configure Approval Rule for RRR level 1 -> ops_manager
    ApprovalRule.objects.create(
        company=company,
        document_type="rrr",
        level=1,
        approver_role=ops_role,
        approver_scope="company",
        min_amount=Decimal("0.00"),
        status="active",
    )

    rrr_id = uuid.uuid4()
    req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="rrr",
        document_id=rrr_id,
        amount=Decimal("15000.00"),
        requested_by=creator_super_admin,
    )
    assert req.status == "pending"
    assert req.current_level == 1

    # Verify ops_manager can view the RRR:
    assert can(approver_ops_manager, "rrr:read") is True
    assert can(approver_ops_manager, "approvals:read") is True
    assert can(approver_ops_manager, "approvals:write") is True

    # Verify DRF RRRPermission check for GET
    factory = APIRequestFactory()
    get_request = factory.get(f"/api/v1/operations/rrr/{rrr_id}/")
    get_request.user = approver_ops_manager
    perm_checker = RRRPermission()

    class FakeView:
        kwargs = {"pk": str(rrr_id)}

    assert perm_checker.has_permission(get_request, FakeView()) is True
    assert is_user_signatory_for_document(approver_ops_manager, "rrr", rrr_id) is True

    # Approve the RRR by ops_manager
    approved_req = act_on_approval(
        request_id=req.id,
        action="approved",
        comment="Approved by Ops Manager",
        actor=approver_ops_manager,
    )
    assert approved_req.status == "approved"
    assert approved_req.steps.filter(action="approved", acted_by_id=approver_ops_manager.id).exists()


@pytest.mark.django_db
def test_maker_cannot_approve_their_own_request():
    """
    Test 3: The maker cannot approve their own request (Maker-Checker violation).
    """
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    ops_role, _ = Role.objects.get_or_create(
        code="ops_manager",
        defaults={"name": "Operations Manager", "description": "Operations management", "is_system": True},
    )

    # User who creates the RRR
    maker_user = UserFactory()
    UserRoleAssignment.objects.create(
        user=maker_user,
        role=ops_role,
        company=company,
        branch=branch,
        valid_from=timezone.now().date() - datetime.timedelta(days=1),
    )

    ApprovalRule.objects.create(
        company=company,
        document_type="rrr",
        level=1,
        approver_role=ops_role,
        approver_scope="company",
        min_amount=Decimal("0.00"),
        status="active",
    )

    rrr_id = uuid.uuid4()
    req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="rrr",
        document_id=rrr_id,
        amount=Decimal("25000.00"),
        requested_by=maker_user,
    )
    assert req.status == "pending"

    # Maker tries to approve their own request
    with pytest.raises(PermissionDeniedError, match="Maker-checker violation"):
        act_on_approval(
            request_id=req.id,
            action="approved",
            comment="Self-approving my own RRR",
            actor=maker_user,
        )

    # Verify is_user_signatory_for_document returns False for the maker
    assert is_user_signatory_for_document(maker_user, "rrr", rrr_id) is False


@pytest.mark.django_db
def test_cost_allocation_alias_resolution():
    """
    Test 4: cost_allocation:execute and costs:allocate act as interoperable aliases in can().
    """
    company = CompanyFactory()
    user1 = UserFactory()
    user2 = UserFactory()

    role1 = RoleFactory(code="role_execute", is_system=False)
    role2 = RoleFactory(code="role_allocate", is_system=False)

    perm_execute, _ = Permission.objects.get_or_create(code="cost_allocation:execute", defaults={"module": "costs", "action": "execute"})
    perm_allocate, _ = Permission.objects.get_or_create(code="costs:allocate", defaults={"module": "costs", "action": "allocate"})

    RolePermission.objects.create(role=role1, permission=perm_execute)
    RolePermission.objects.create(role=role2, permission=perm_allocate)

    UserRoleAssignment.objects.create(
        user=user1,
        role=role1,
        company=company,
        valid_from=timezone.now().date() - datetime.timedelta(days=1),
    )
    UserRoleAssignment.objects.create(
        user=user2,
        role=role2,
        company=company,
        valid_from=timezone.now().date() - datetime.timedelta(days=1),
    )

    # user1 has cost_allocation:execute -> should satisfy both
    assert can(user1, "cost_allocation:execute") is True
    assert can(user1, "costs:allocate") is True

    # user2 has costs:allocate -> should satisfy both
    assert can(user2, "costs:allocate") is True
    assert can(user2, "cost_allocation:execute") is True

