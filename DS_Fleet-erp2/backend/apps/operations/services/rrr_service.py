from decimal import Decimal
from typing import Any
import uuid
from zoneinfo import ZoneInfo
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.models import ApprovalRequest, Branch, Company
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.notification_service import notify_role
from apps.platform.services.number_sequence_service import get_next_number
from apps.masterdata.models import Contract, Customer, Location, Route, VehicleType
from apps.operations.models import (
    Job,
    JobStatus,
    RRR,
    RRRLine,
    RRRPriority,
    RRRStatus,
)
from .utils import get_user_uuid


def create_rrr(
    company_id: uuid.UUID | Any | None = None,
    branch_id: uuid.UUID | Any | None = None,
    customer_id: uuid.UUID | Any | None = None,
    pickup_location_id: uuid.UUID | Any | None = None,
    destination_location_id: uuid.UUID | Any | None = None,
    required_at=None,
    required_delivery_at=None,
    request_date=None,
    route_id: uuid.UUID | Any | None = None,
    priority: str = RRRPriority.NORMAL,
    special_instructions: str | None = None,
    contract_id: uuid.UUID | Any | None = None,
    customer_reference: str | None = None,
    requesting_department: str | None = None,
    loading_information: str | None = None,
    unloading_information: str | None = None,
    lines: list[dict] | None = None,
    user: Any = None,
    company: Any = None,
    branch: Any = None,
    customer: Any = None,
    pickup_location: Any = None,
    destination_location: Any = None,
    route: Any = None,
    contract: Any = None,
    lines_data: list[dict] | None = None,
) -> RRR:
    """
    Creates a new Resource Request Requisition (RRR) and its initial line items.
    """
    if company is not None:
        company_id = getattr(company, "id", company)
    if branch is not None:
        branch_id = getattr(branch, "id", branch)
    if customer is not None:
        customer_id = getattr(customer, "id", customer)
    if pickup_location is not None:
        pickup_location_id = getattr(pickup_location, "id", pickup_location)
    if destination_location is not None:
        destination_location_id = getattr(destination_location, "id", destination_location)
    if route is not None:
        route_id = getattr(route, "id", route)
    if contract is not None:
        contract_id = getattr(contract, "id", contract)
    if lines_data is not None and lines is None:
        lines = lines_data

    if not can(user, "rrr:write", branch_id=branch_id):
        raise PermissionDeniedError("Unauthorized to create RRR in this branch.")

    # Validate same company
    branch_obj = Branch.objects.filter(id=branch_id, company_id=company_id).first()
    if not branch_obj:
        raise BusinessRuleViolation(f"Branch {branch_id} does not belong to company {company_id}.")

    cust_obj = Customer.objects.filter(id=customer_id, company_id=company_id).first()
    if not cust_obj:
        raise BusinessRuleViolation(f"Customer {customer_id} does not belong to company {company_id}.")

    pickup = Location.objects.filter(id=pickup_location_id, company_id=company_id).first()
    dest = Location.objects.filter(id=destination_location_id, company_id=company_id).first()
    if not pickup or not dest:
        raise BusinessRuleViolation("Pickup or destination location not found or belongs to another company.")

    if pickup_location_id == destination_location_id:
        raise BusinessRuleViolation("Pickup and destination locations must be distinct.")

    if required_delivery_at and required_delivery_at < required_at:
        raise BusinessRuleViolation("Required delivery timestamp cannot be earlier than required pickup.")

    if route_id:
        route = Route.objects.filter(id=route_id, company_id=company_id).first()
        if not route:
            raise BusinessRuleViolation(f"Route {route_id} does not belong to company {company_id}.")
        if str(route.origin_location_id) != str(pickup_location_id) or str(route.destination_location_id) != str(destination_location_id):
            raise BusinessRuleViolation("Selected route does not match pickup and destination locations (direction matters).")

    if contract_id:
        contract = Contract.objects.filter(id=contract_id, company_id=company_id).first()
        if not contract:
            raise BusinessRuleViolation(f"Contract {contract_id} does not belong to company {company_id}.")

    with transaction.atomic():
        rrr_no = get_next_number(
            company_id=company_id,
            branch_id=branch_id,
            document_type="rrr",
        )

        user_uid = get_user_uuid(user)
        req_date = request_date or timezone.now().astimezone(ZoneInfo("Asia/Karachi")).date()
        rrr = RRR.objects.create(
            company_id=company_id,
            branch_id=branch_id,
            rrr_no=rrr_no,
            request_date=req_date,
            customer_id=customer_id,
            requesting_department=requesting_department,
            pickup_location_id=pickup_location_id,
            destination_location_id=destination_location_id,
            route_id=route_id,
            loading_information=loading_information,
            unloading_information=unloading_information,
            required_at=required_at,
            required_delivery_at=required_delivery_at,
            priority=priority,
            special_instructions=special_instructions,
            contract_id=contract_id,
            customer_reference=customer_reference,
            status=RRRStatus.DRAFT,
            created_by=user_uid,
            updated_by=user_uid,
        )

        if lines:
            for line_data in lines:
                vtype = VehicleType.objects.filter(id=line_data["vehicle_type_id"]).first()
                if not vtype:
                    raise BusinessRuleViolation(f"Vehicle type {line_data['vehicle_type_id']} not found.")
                RRRLine.objects.create(
                    rrr=rrr,
                    vehicle_type=vtype,
                    quantity=line_data.get("quantity", 1),
                    driver_required=line_data.get("driver_required", True),
                    created_by=user_uid,
                    updated_by=user_uid,
                )

        return rrr


def submit_rrr(rrr_id: uuid.UUID | Any, user: Any) -> RRR:
    """
    Submits an RRR in draft status.
    If an approval rule applies, sets status to 'submitted' and initiates approval workflow.
    If no approval rule applies, auto-approves and generates jobs immediately.
    """
    if hasattr(rrr_id, "id"):
        rrr = rrr_id
    else:
        rrr = RRR.objects.filter(id=rrr_id).first()

    if not rrr:
        raise BusinessRuleViolation(f"RRR {rrr_id} not found.")

    if not can(user, "rrr:write", branch_id=rrr.branch_id):
        raise PermissionDeniedError("Unauthorized to submit RRR in this branch.")

    if rrr.status != RRRStatus.DRAFT:
        raise BusinessRuleViolation(f"RRR is in status '{rrr.status}', expected 'draft'.")

    if not rrr.lines.exists():
        raise BusinessRuleViolation("RRR must have at least one line item before submitting.")

    user_uid = get_user_uuid(user)
    with transaction.atomic():
        rule_exists = has_applicable_rule(
            company_id=rrr.company_id,
            document_type="rrr",
            amount=Decimal("0.00"),
        )

        if rule_exists:
            rrr.status = RRRStatus.SUBMITTED
            rrr.updated_by = user_uid
            rrr.save(update_fields=["status", "updated_by", "updated_at"])

            submit_for_approval(
                company_id=rrr.company_id,
                branch_id=rrr.branch_id,
                document_type="rrr",
                document_id=rrr.id,
                amount=Decimal("0.00"),
                requested_by=user,
            )

            notify_role(
                alert_type_code="rrr_pending_approval",
                company_id=rrr.company_id,
                branch_id=rrr.branch_id,
                title="RRR Pending Approval",
                message=f"RRR {rrr.rrr_no} requires approval.",
                entity_type="rrrs",
                entity_id=rrr.id,
            )
        else:
            # Auto-approve immediately and create jobs
            handle_missing_approval_rule(
                company_id=rrr.company_id,
                branch_id=rrr.branch_id,
                document_type="rrr",
                document_id=rrr.id,
                amount=Decimal("0.00"),
                requested_by=user,
            )
            rrr.status = RRRStatus.APPROVED
            rrr.updated_by = user_uid
            rrr.save(update_fields=["status", "updated_by", "updated_at"])

            from apps.operations.services.job_service import create_jobs_for_rrr

            create_jobs_for_rrr(rrr_id=rrr.id, user=user)

            rrr.status = RRRStatus.JOB_CREATED
            rrr.save(update_fields=["status", "updated_at"])

        return rrr


def cancel_rrr(rrr_id: uuid.UUID | Any, user: Any) -> RRR:
    """
    Cancels an RRR. Can be cancelled from draft, submitted, or approved.
    Closes any pending approval requests as rejected.
    Prohibited if any active jobs exist for this RRR.
    """
    if hasattr(rrr_id, "id"):
        rrr = rrr_id
        rrr_id = rrr.id
    else:
        rrr = RRR.objects.filter(id=rrr_id).first()

    if not rrr:
        raise BusinessRuleViolation(f"RRR {rrr_id} not found.")

    if not can(user, "rrr:write", branch_id=rrr.branch_id):
        raise PermissionDeniedError("Unauthorized to cancel RRR in this branch.")

    if rrr.status not in [RRRStatus.DRAFT, RRRStatus.SUBMITTED, RRRStatus.APPROVED]:
        raise BusinessRuleViolation(f"RRR cannot be cancelled from status '{rrr.status}'.")

    # Check if any non-cancelled jobs or dispatches exist
    has_active_jobs = Job.objects.filter(
        rrr_id=rrr_id,
        deleted_at__isnull=True,
    ).exclude(status=JobStatus.NEW).exists()

    if has_active_jobs:
        raise BusinessRuleViolation("RRR cannot be cancelled because active jobs exist.")

    with transaction.atomic():
        # Close any pending approval requests
        ApprovalRequest.objects.filter(
            document_type="rrr",
            document_id=rrr.id,
            status="pending",
        ).update(
            status="rejected",
            closed_at=timezone.now(),
            updated_at=timezone.now(),
        )

        rrr.status = RRRStatus.CANCELLED
        rrr.updated_by = get_user_uuid(user)
        rrr.save(update_fields=["status", "updated_by", "updated_at"])
        return rrr


def sync_rrr_status(rrr_id: uuid.UUID) -> None:
    """
    Rollup helper: updates RRR status based on completion state of underlying jobs.
    """
    rrr = RRR.objects.filter(id=rrr_id).first()
    if not rrr or rrr.status == RRRStatus.CANCELLED:
        return

    jobs = Job.objects.filter(rrr_id=rrr_id, deleted_at__isnull=True)
    total = jobs.count()
    if total == 0:
        return

    completed = jobs.filter(status__in=[JobStatus.TRIP_CLOSED, JobStatus.INVOICED]).count()
    dispatched = jobs.filter(
        status__in=[
            JobStatus.DISPATCHED,
            JobStatus.IN_TRANSIT,
            JobStatus.DELIVERED,
            JobStatus.TRIP_CLOSED,
            JobStatus.INVOICED,
        ]
    ).count()
    assigned = jobs.filter(
        status__in=[
            JobStatus.ASSIGNED,
            JobStatus.DISPATCHED,
            JobStatus.IN_TRANSIT,
            JobStatus.DELIVERED,
            JobStatus.TRIP_CLOSED,
            JobStatus.INVOICED,
        ]
    ).count()

    target = None
    if completed == total:
        target = RRRStatus.COMPLETED
    elif dispatched == total:
        target = RRRStatus.DISPATCHED
    elif assigned == total:
        target = RRRStatus.ASSIGNED

    if target and target != rrr.status:
        rrr.status = target
        rrr.save(update_fields=["status", "updated_at"])
