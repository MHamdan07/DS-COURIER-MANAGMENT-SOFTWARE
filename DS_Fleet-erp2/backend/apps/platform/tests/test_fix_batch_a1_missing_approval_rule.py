from decimal import Decimal
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.platform.models import (
    User,
    Company,
    Branch,
    AuditLog,
    Notification,
    ApprovalRule,
    Permission,
    Role,
)
from apps.operations.models import OperationException, ExceptionType, ExceptionStatus
from apps.billing.models import Invoice, InvoiceStatus
from apps.billing.services.invoice_service import submit_invoice
from apps.billing.api.serializers import InvoiceSerializer
from apps.billing.tests.factories import InvoiceFactory, InvoiceLineFactory
from apps.platform.tests.factories import (
    CompanyFactory,
    BranchFactory,
    UserFactory,
    RoleFactory,
    UserRoleAssignmentFactory,
)


@pytest.mark.django_db
def test_missing_approval_rule_auto_approves_and_creates_exception_audit_notification():
    company = Company.objects.filter(code="ML").first() or CompanyFactory(code="ML")
    branch = Branch.objects.filter(company=company, code="ISB").first() or BranchFactory(company=company, code="ISB")

    # Manager with approvals:write permission
    perm, _ = Permission.objects.get_or_create(
        code="approvals:write",
        defaults={"module": "approvals", "action": "write"},
    )
    role = RoleFactory(code=f"app_mgr_{company.id.hex[:6]}")
    from apps.platform.models.identity import RolePermission
    RolePermission.objects.create(role=role, permission=perm)
    rule_manager = UserFactory()
    UserRoleAssignmentFactory(
        user=rule_manager,
        role=role,
        company=company,
        valid_from=timezone.now().date(),
    )

    submitter = UserFactory()

    # Ensure no approval rule exists for invoice or expense
    ApprovalRule.objects.filter(company=company, document_type__in=["invoice", "expense"]).delete()

    # 1. Test Invoice submission with no approval rule
    inv = InvoiceFactory(
        company=company,
        branch=branch,
        subtotal=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status=InvoiceStatus.DRAFT,
        created_by=submitter,
    )
    InvoiceLineFactory(invoice=inv, rate=Decimal("1000.00"), quantity=Decimal("1.00"))

    submit_invoice(inv.id, user=submitter)
    inv.refresh_from_db()
    # Should be auto-approved
    assert inv.status == InvoiceStatus.APPROVED

    # OperationException of type no_approval_rule created
    exc = OperationException.objects.filter(
        company=company,
        source_entity_type="invoice",
        source_entity_id=inv.id,
        exception_type=ExceptionType.NO_APPROVAL_RULE,
    ).first()
    assert exc is not None
    assert exc.status == ExceptionStatus.OPEN
    assert exc.exception_type == ExceptionType.NO_APPROVAL_RULE
    assert exc.detected_by == "system"

    # Serializer flag
    serializer_data = InvoiceSerializer(inv).data
    assert "Auto-approved — no approval rule configured" in serializer_data.get("control_flags", [])

    # Resolving the exception
    exc.status = ExceptionStatus.RESOLVED
    exc.resolved_by = submitter
    exc.save()

    # Now control_flags won't include it because status is resolved
    serializer_data2 = InvoiceSerializer(inv).data
    assert "Auto-approved — no approval rule configured" not in serializer_data2.get("control_flags", [])

    # AuditLog entry created with actor = System (user=None)
    audit = AuditLog.objects.filter(
        company=company,
        entity_type="invoice",
        entity_id=inv.id,
        action="approve",
    ).first()
    assert audit is not None
    assert audit.user is None

    # Notification generated for approval rule managers
    notifs = Notification.objects.filter(
        entity_type="missing_approval_rule_invoice",
    )
    assert notifs.count() >= 1
    assert "no approval rule" in notifs.first().title.lower()

    count_before = notifs.count()
    # 2. Throttled notification: submitting another invoice on the same day does not duplicate notification
    inv2 = InvoiceFactory(
        company=company,
        branch=branch,
        subtotal=Decimal("2000.00"),
        total_amount=Decimal("2000.00"),
        status=InvoiceStatus.DRAFT,
        created_by=submitter,
    )
    InvoiceLineFactory(invoice=inv2, rate=Decimal("2000.00"), quantity=Decimal("1.00"))
    submit_invoice(inv2.id, user=submitter)
    inv2.refresh_from_db()
    assert inv2.status == InvoiceStatus.APPROVED

    count_after = Notification.objects.filter(
        entity_type="missing_approval_rule_invoice",
    ).count()
    # Once per document type per day
    assert count_after == count_before


@pytest.mark.django_db
def test_job_and_dispatch_with_no_approval_rule_creates_no_exception():
    from apps.operations.tests.factories import JobFactory
    from apps.operations.services.job_service import mark_job_ready
    from apps.operations.services.dispatch_service import plan_dispatch
    from apps.masterdata.tests.factories import VehicleFactory, DriverFactory

    company = CompanyFactory()
    branch = BranchFactory(company=company)
    user = UserFactory()
    role = RoleFactory(code=f"role_ops_{company.id.hex[:6]}")
    from apps.platform.models.identity import RolePermission
    for code in ["jobs:write", "dispatch:write", "dispatches:write", "jobs:read", "dispatch:read"]:
        mod, act = code.split(":")
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": mod, "action": act})
        RolePermission.objects.get_or_create(role=role, permission=p)
    UserRoleAssignmentFactory(user=user, role=role, company=company, branch=branch, valid_from=timezone.now().date())

    # Ensure no approval rules for job or dispatch
    ApprovalRule.objects.filter(company=company, document_type__in=["job", "dispatch"]).delete()

    job = JobFactory(
        company=company,
        branch=branch,
        scheduled_pickup_at=timezone.now(),
        status="new",
    )

    # 1. Job mark ready with no approval rule -> READY, NO no_approval_rule exception
    mark_job_ready(job.id, user=user)
    job.refresh_from_db()
    assert job.status == "ready"

    job_exceptions = OperationException.objects.filter(
        source_entity_type__in=["job", "jobs"],
        source_entity_id=job.id,
        exception_type=ExceptionType.NO_APPROVAL_RULE,
    )
    assert job_exceptions.count() == 0

    # 2. Dispatch plan with no approval rule -> AUTHORIZED, NO no_approval_rule exception
    vehicle = VehicleFactory(company=company, home_branch=branch, current_status="available")
    driver = DriverFactory(company=company, home_branch=branch)
    dispatch = plan_dispatch(
        job_id=job.id,
        vehicle_id=vehicle.id,
        driver_id=driver.id,
        planned_departure_at=timezone.now(),
        user=user,
    )
    assert dispatch.status == "authorized"

    dispatch_exceptions = OperationException.objects.filter(
        source_entity_type__in=["dispatch", "dispatches"],
        source_entity_id=dispatch.id,
        exception_type=ExceptionType.NO_APPROVAL_RULE,
    )
    assert dispatch_exceptions.count() == 0
