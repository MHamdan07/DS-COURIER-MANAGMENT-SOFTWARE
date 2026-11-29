import datetime
from decimal import Decimal
import uuid
import pytest
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.middleware import set_db_app_user_id
from apps.platform.models import (
    AlertType,
    ApprovalRule,
    AuditLog,
    Currency,
    Notification,
    NumberSequence,
    Setting,
    UserRoleAssignment,
)
from apps.platform.services.approval_service import (
    act_on_approval,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.notification_service import notify_role
from apps.platform.services.number_sequence_service import get_next_number
from apps.platform.services.settings_service import get_setting, set_setting
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    RoleFactory,
    UserFactory,
)


@pytest.mark.django_db
def test_number_sequence_generation():
    company = CompanyFactory(fiscal_year_start_month=1)
    branch = BranchFactory(company=company)

    # Configure template
    NumberSequence.objects.create(
        company=company,
        branch=branch,
        document_type="dispatch",
        prefix="DSP",
        next_number=1,
        padding=4,
        reset_policy="yearly",
        fiscal_year=2026,
    )

    date_2026 = datetime.date(2026, 5, 10)
    n1 = get_next_number(company.id, branch.id, "dispatch", date=date_2026)
    assert n1 == "DSP-0001"

    n2 = get_next_number(company.id, branch.id, "dispatch", date=date_2026)
    assert n2 == "DSP-0002"

    # Auto-provision next fiscal year (2027)
    date_2027 = datetime.date(2027, 2, 1)
    n3 = get_next_number(company.id, branch.id, "dispatch", date=date_2027)
    assert n3 == "DSP-0001"


@pytest.mark.django_db
def test_number_sequence_unconfigured_error():
    company = CompanyFactory()
    with pytest.raises(BusinessRuleViolation, match="No number sequence configured"):
        get_next_number(company.id, None, "unconfigured_doc")


@pytest.mark.django_db
def test_approval_engine_multi_level_flow():
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    requester = UserFactory()
    manager_role = RoleFactory(code="manager")
    director_role = RoleFactory(code="director")

    approver_manager = UserFactory()
    approver_director = UserFactory()

    # Assign roles
    UserRoleAssignment.objects.create(
        user=approver_manager,
        role=manager_role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )
    UserRoleAssignment.objects.create(
        user=approver_director,
        role=director_role,
        company=company,
        branch=None,  # Company-wide
        valid_from=datetime.date(2026, 1, 1),
    )

    # Level 1 and Level 3 rules (gap: no level 2)
    ApprovalRule.objects.create(
        company=company,
        document_type="invoice",
        min_amount=Decimal("1000.00"),
        level=1,
        approver_role=manager_role,
        approver_scope="same_branch",
    )
    ApprovalRule.objects.create(
        company=company,
        document_type="invoice",
        min_amount=Decimal("1000.00"),
        level=3,
        approver_role=director_role,
        approver_scope="company",
    )

    doc_id = uuid.uuid4()
    assert has_applicable_rule(company.id, "invoice", Decimal("5000.00"))
    assert not has_applicable_rule(company.id, "invoice", Decimal("500.00"))

    # Submit
    req = submit_for_approval(
        company_id=company.id,
        branch_id=branch.id,
        document_type="invoice",
        document_id=doc_id,
        amount=Decimal("5000.00"),
        requested_by=requester,
    )
    assert req.status == "pending"
    assert req.current_level == 1
    assert req.required_levels == 3

    # Maker-Checker violation: requester cannot approve
    with pytest.raises(PermissionDeniedError, match="Maker-checker violation"):
        act_on_approval(req.id, "approved", "Self approval", actor=requester)

    # Unauthorized approver (director cannot act on Level 1)
    with pytest.raises(PermissionDeniedError, match="does not hold the required approver role"):
        act_on_approval(req.id, "approved", "Premature director approval", actor=approver_director)

    # Level 1 approval: should advance to Level 3 (gaps allowed)
    req = act_on_approval(req.id, "approved", "Manager approved", actor=approver_manager)
    assert req.status == "pending"
    assert req.current_level == 3

    # Final Level 3 approval: closes request as approved
    req = act_on_approval(req.id, "approved", "Director final approval", actor=approver_director)
    assert req.status == "approved"
    assert req.closed_at is not None
    assert req.steps.count() == 2


@pytest.mark.django_db
def test_approval_engine_rejection_and_returned():
    company = CompanyFactory()
    requester = UserFactory()
    role = RoleFactory()
    approver = UserFactory()

    UserRoleAssignment.objects.create(
        user=approver,
        role=role,
        company=company,
        branch=None,
        valid_from=datetime.date(2026, 1, 1),
    )
    ApprovalRule.objects.create(
        company=company,
        document_type="expense",
        min_amount=Decimal("0.00"),
        level=1,
        approver_role=role,
        approver_scope="company",
    )

    req = submit_for_approval(
        company_id=company.id,
        branch_id=None,
        document_type="expense",
        document_id=uuid.uuid4(),
        amount=Decimal("200.00"),
        requested_by=requester,
    )

    # Returned flow: resets level, stays pending
    req = act_on_approval(req.id, "returned", "Need receipt", actor=approver)
    assert req.status == "pending"
    assert req.current_level == 1

    # Rejected flow: closes as rejected
    req = act_on_approval(req.id, "rejected", "Disallowed expense", actor=approver)
    assert req.status == "rejected"
    assert req.closed_at is not None


@pytest.mark.django_db
def test_notification_service():
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    role = RoleFactory(code="fleet_officer")
    user1 = UserFactory()
    user2 = UserFactory()

    # User 1 has role in branch; User 2 has role in another company
    UserRoleAssignment.objects.create(
        user=user1,
        role=role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )
    other_company = CompanyFactory()
    UserRoleAssignment.objects.create(
        user=user2,
        role=role,
        company=other_company,
        branch=None,
        valid_from=datetime.date(2026, 1, 1),
    )

    alert_type = AlertType.objects.create(
        code="tracker_speeding",
        name="Speeding Alert",
        module="tracking",
        recipient_role=role,
        is_enabled=True,
    )

    notifs = notify_role(
        alert_type_code="tracker_speeding",
        company_id=company.id,
        branch_id=branch.id,
        title="Overspeed Warning",
        message="Vehicle 102 exceeded 120 km/h",
    )

    assert len(notifs) == 1
    assert notifs[0].user_id == user1.id

    # If disabled, do nothing
    alert_type.is_enabled = False
    alert_type.save()
    disabled_notifs = notify_role(
        alert_type_code="tracker_speeding",
        company_id=company.id,
        branch_id=branch.id,
        title="Overspeed Warning",
        message="Vehicle 102 exceeded 120 km/h",
    )
    assert len(disabled_notifs) == 0


@pytest.mark.django_db
def test_settings_service_override():
    company = CompanyFactory()

    # Global setting
    set_setting("max_speed_kmh", 120, company_id=None)
    assert get_setting("max_speed_kmh") == 120
    assert get_setting("max_speed_kmh", company_id=company.id) == 120

    # Company specific override
    set_setting("max_speed_kmh", 100, company_id=company.id)
    assert get_setting("max_speed_kmh", company_id=company.id) == 100
    assert get_setting("max_speed_kmh") == 120


@pytest.mark.django_db
def test_audit_log_trigger():
    acting_user = UserFactory()
    set_db_app_user_id(str(acting_user.id))

    curr = Currency.objects.create(code="AUD", name="Australian Dollar", decimal_places=2)

    # Check if trigger wrote to audit_logs
    log = AuditLog.objects.filter(entity_type="currencies", entity_id=curr.id).first()
    assert log is not None
    assert log.action == "create"
    assert log.new_values["code"] == "AUD"
    assert log.user_id == acting_user.id
