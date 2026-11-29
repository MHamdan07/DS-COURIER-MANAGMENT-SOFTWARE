from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.approval_service import (
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.notification_service import notify_role
from apps.platform.services.number_sequence_service import get_next_number
from apps.masterdata.models import (
    Location,
    RateCard,
    RateCardLine,
    Route,
)
from apps.operations.models import (
    ChargeSource,
    ChargeType,
    CommunicationChannel,
    CommunicationParty,
    ExceptionSourceModule,
    ExceptionType,
    Job,
    JobCharge,
    JobCommunication,
    JobStatus,
    RRR,
    RRRLine,
)
from apps.operations.services.exception_service import raise_exception
from .utils import get_user_uuid


def create_jobs_for_rrr(rrr_id: uuid.UUID | Any, user: Any = None) -> list[Job]:
    """
    Creates individual Job records for all lines of an approved RRR.
    Looks up applicable freight rate from active contract rate cards.
    If no rate is matched, logs a 'missing_rate' exception without failing.
    """
    if hasattr(rrr_id, "id"):
        rrr = rrr_id
    else:
        rrr = RRR.objects.select_related("customer", "contract", "route").filter(id=rrr_id).first()

    if not rrr:
        raise BusinessRuleViolation(f"RRR {rrr_id} not found.")

    created_jobs = []

    with transaction.atomic():
        lines = rrr.lines.select_related("vehicle_type").all().order_by("created_at")
        user_uid = get_user_uuid(user)
        for line in lines:
            for _ in range(line.quantity):
                job_no = get_next_number(
                    company_id=rrr.company_id,
                    branch_id=rrr.branch_id,
                    document_type="job",
                    date=rrr.required_at.date() if rrr.required_at else rrr.request_date,
                )

                job = Job.objects.create(
                    company_id=rrr.company_id,
                    branch_id=rrr.branch_id,
                    job_no=job_no,
                    rrr=rrr,
                    rrr_line=line,
                    customer=rrr.customer,
                    contract=rrr.contract,
                    route=rrr.route,
                    pickup_location=rrr.pickup_location,
                    delivery_location=rrr.destination_location,
                    scheduled_pickup_at=rrr.required_at,
                    scheduled_delivery_at=rrr.required_delivery_at,
                    status=JobStatus.NEW,
                    created_by=user_uid,
                    updated_by=user_uid,
                )

                # Rate lookup per Rule 5:
                # Active rate card valid on RRR request_date, unit 'per_trip',
                # line's vehicle_type, preferring route_id = RRR route over route_id IS NULL
                matched_line = None
                if rrr.contract_id:
                    req_date = rrr.request_date
                    active_cards = RateCard.objects.filter(
                        contract_id=rrr.contract_id,
                        status="active",
                        valid_from__lte=req_date,
                    ).filter(
                        Q(valid_to__isnull=True) | Q(valid_to__gte=req_date)
                    ).order_by("-valid_from")

                    card = active_cards.first()
                    if card:
                        lines_qs = RateCardLine.objects.filter(
                            rate_card=card,
                            unit="per_trip",
                            vehicle_type_id=line.vehicle_type_id,
                        ).filter(
                            Q(route_id=rrr.route_id) | Q(route_id__isnull=True)
                        )

                        # Prefer exact route match
                        if rrr.route_id:
                            matched_line = lines_qs.filter(route_id=rrr.route_id).first()
                        if not matched_line:
                            matched_line = lines_qs.filter(route_id__isnull=True).first()

                if matched_line:
                    JobCharge.objects.create(
                        job=job,
                        rate_card_line=matched_line,
                        charge_type=matched_line.charge_type,
                        description="Contract freight rate",
                        quantity=Decimal("1.00"),
                        rate=matched_line.rate,
                        source=ChargeSource.RATE_CARD,
                        created_by=user_uid,
                        updated_by=user_uid,
                    )
                else:
                    # No matching rate found -> log missing_rate exception
                    raise_exception(
                        company_id=rrr.company_id,
                        branch_id=rrr.branch_id,
                        exception_type=ExceptionType.MISSING_RATE,
                        source_module=ExceptionSourceModule.OPERATIONS,
                        job_id=job.id,
                        source_entity_type="jobs",
                        source_entity_id=job.id,
                        detected_by="system",
                    )

                created_jobs.append(job)

    return created_jobs


def update_job_details(
    job_id: uuid.UUID,
    route_id: uuid.UUID | None = None,
    pickup_location_id: uuid.UUID | None = None,
    delivery_location_id: uuid.UUID | None = None,
    scheduled_pickup_at=None,
    scheduled_delivery_at=None,
    user: Any = None,
) -> Job:
    """
    Modifies route, locations, or schedule of a job in 'new', 'ready', or 'assigned' status.
    """
    job = Job.objects.filter(id=job_id).first()
    if not job:
        raise BusinessRuleViolation(f"Job {job_id} not found.")

    if not can(user, "jobs:write", branch_id=job.branch_id):
        raise PermissionDeniedError("Unauthorized to modify jobs in this branch.")

    if job.status not in [JobStatus.NEW, JobStatus.READY, JobStatus.ASSIGNED]:
        raise BusinessRuleViolation(
            f"Job details cannot be modified in status '{job.status}'."
        )

    if route_id is not None:
        route = Route.objects.filter(id=route_id, company_id=job.company_id).first()
        if not route:
            raise BusinessRuleViolation(f"Route {route_id} does not belong to company {job.company_id}.")
        job.route = route

    if pickup_location_id is not None:
        pickup = Location.objects.filter(id=pickup_location_id, company_id=job.company_id).first()
        if not pickup:
            raise BusinessRuleViolation("Pickup location not found in this company.")
        job.pickup_location = pickup

    if delivery_location_id is not None:
        deliv = Location.objects.filter(id=delivery_location_id, company_id=job.company_id).first()
        if not deliv:
            raise BusinessRuleViolation("Delivery location not found in this company.")
        job.delivery_location = deliv

    if scheduled_pickup_at is not None:
        job.scheduled_pickup_at = scheduled_pickup_at

    if scheduled_delivery_at is not None:
        job.scheduled_delivery_at = scheduled_delivery_at

    job.updated_by = get_user_uuid(user)
    job.save()
    return job


def mark_job_ready(job_id: uuid.UUID, user: Any) -> Job:
    """
    Validates job requirements and transitions status from 'new' to 'ready'.
    If an approval rule applies to the job amount, initiates approval workflow.
    """
    job = Job.objects.filter(id=job_id).first()
    if not job:
        raise BusinessRuleViolation(f"Job {job_id} not found.")

    if not can(user, "jobs:write", branch_id=job.branch_id):
        raise PermissionDeniedError("Unauthorized to mark job ready in this branch.")

    if job.status != JobStatus.NEW:
        raise BusinessRuleViolation(
            f"Job {job.job_no} must be in status 'new' to mark ready (current: '{job.status}')."
        )

    if not job.pickup_location_id or not job.delivery_location_id or not job.scheduled_pickup_at:
        raise BusinessRuleViolation(
            f"Job {job.job_no} is missing required pickup, delivery, or scheduled pickup time."
        )

    with transaction.atomic():
        total_charges = sum(
            c.amount for c in job.charges.all()
        ) or Decimal("0.00")

        rule_exists = has_applicable_rule(
            company_id=job.company_id,
            document_type="job",
            amount=total_charges,
        )

        if rule_exists:
            submit_for_approval(
                company_id=job.company_id,
                branch_id=job.branch_id,
                document_type="job",
                document_id=job.id,
                amount=total_charges,
                requested_by=user,
            )
            # Status remains 'new' until approval completes
        else:
            job.status = JobStatus.READY
            job.updated_by = get_user_uuid(user)
            job.save(update_fields=["status", "updated_by", "updated_at"])

            notify_role(
                alert_type_code="job_awaiting_assignment",
                company_id=job.company_id,
                branch_id=job.branch_id,
                title="Job Awaiting Assignment",
                message=f"Job {job.job_no} is ready for dispatch assignment.",
                entity_type="jobs",
                entity_id=job.id,
            )

        return job


def add_job_charge(
    job_id: uuid.UUID,
    charge_type: str,
    quantity: Decimal,
    rate: Decimal,
    description: str | None = None,
    user: Any = None,
) -> JobCharge:
    """
    Adds a manual charge to an unclosed job.
    """
    job = Job.objects.filter(id=job_id).first()
    if not job:
        raise BusinessRuleViolation(f"Job {job_id} not found.")

    if not can(user, "jobs:write", branch_id=job.branch_id):
        raise PermissionDeniedError("Unauthorized to add charges to jobs in this branch.")

    if job.status in [JobStatus.TRIP_CLOSED, JobStatus.INVOICED]:
        raise BusinessRuleViolation(f"Cannot add charges to closed job {job.job_no}.")

    user_uid = get_user_uuid(user)
    charge = JobCharge.objects.create(
        job=job,
        charge_type=charge_type,
        quantity=quantity,
        rate=rate,
        description=description,
        source=ChargeSource.MANUAL,
        created_by=user_uid,
        updated_by=user_uid,
    )

    from apps.operations.models.exception import OperationException, ExceptionStatus
    if charge_type.lower() == "freight" or "freight" in charge_type.lower():
        open_missing_rate_exs = OperationException.objects.filter(
            job_id=job.id,
            exception_type=ExceptionType.MISSING_RATE,
            status=ExceptionStatus.OPEN,
        )
        for ex in open_missing_rate_exs:
            ex.status = ExceptionStatus.RESOLVED
            ex.resolved_by_id = user_uid
            ex.resolution_note = f"Auto-resolved upon adding charge ({charge_type} at rate {rate})."
            ex.save(update_fields=["status", "resolved_by", "resolution_note", "updated_at"])
            from apps.platform.models import AuditLog
            AuditLog.objects.create(
                company_id=job.company_id,
                branch_id=job.branch_id,
                user_id=user_uid,
                action="resolve_exception",
                entity_type="operation_exception",
                entity_id=ex.id,
                old_values={"status": "open"},
                new_values={"status": "resolved", "reason": ex.resolution_note},
            )

    return charge


def record_communication(
    job_id: uuid.UUID,
    channel: str,
    party: str,
    summary: str,
    user: Any = None,
) -> JobCommunication:
    """
    Records an operational communication entry against a job.
    """
    job = Job.objects.filter(id=job_id).first()
    if not job:
        raise BusinessRuleViolation(f"Job {job_id} not found.")

    user_uid = get_user_uuid(user)
    comm = JobCommunication.objects.create(
        job=job,
        channel=channel,
        party=party,
        summary=summary,
        recorded_by_id=user_uid,
        created_by=user_uid,
        updated_by=user_uid,
    )
    return comm


def mark_jobs_invoiced(job_ids: list[uuid.UUID] | set[uuid.UUID], user: Any = None) -> list[Job]:
    """
    Transitions given jobs to 'invoiced' status upon invoice approval.
    Updates affected RRRs via sync_rrr_status.
    """
    if not job_ids:
        return []

    from apps.operations.services.rrr_service import sync_rrr_status

    user_uid = get_user_uuid(user)
    jobs = list(Job.objects.filter(id__in=job_ids))
    affected_rrr_ids = set()

    with transaction.atomic():
        for job in jobs:
            job.status = JobStatus.INVOICED
            job.updated_by = user_uid
            job.save(update_fields=["status", "updated_by", "updated_at"])
            if job.rrr_id:
                affected_rrr_ids.add(job.rrr_id)

        for rrr_id in affected_rrr_ids:
            sync_rrr_status(rrr_id)

    return jobs


def reapply_rate_to_job(job_id: uuid.UUID, user: Any = None) -> tuple[Job, Decimal]:
    """
    Recalculates contract freight charges for an un-invoiced job from the active rate card.
    Auto-resolves MISSING_RATE exception if a rate is successfully applied.
    """
    job = Job.objects.filter(id=job_id).select_related("rrr", "rrr_line", "route").first()
    if not job:
        raise BusinessRuleViolation(f"Job {job_id} not found.")

    if not can(user, "jobs:write", branch_id=job.branch_id):
        raise PermissionDeniedError("Unauthorized to modify jobs in this branch.")

    if job.status == JobStatus.INVOICED:
        raise BusinessRuleViolation(f"Cannot re-apply rates to already invoiced job {job.job_no}.")

    contract = getattr(job.rrr, "contract", None) if job.rrr else None
    if not contract:
        raise BusinessRuleViolation(f"Job {job.job_no} has no associated contract via RRR.")

    today = timezone.localdate()
    active_card = (
        RateCard.objects.filter(
            contract=contract,
            status="active",
            valid_from__lte=today,
        )
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
        .order_by("-valid_from")
        .first()
    )

    if not active_card:
        raise BusinessRuleViolation(f"No active rate card found for contract {contract.contract_no}.")

    lines_qs = RateCardLine.objects.filter(rate_card=active_card)
    vtype_id = getattr(job, "vehicle_type_id", None) or (
        getattr(job.rrr_line, "vehicle_type_id", None) if getattr(job, "rrr_line", None) else None
    )
    route_id = job.route_id or (job.rrr.route_id if job.rrr else None)

    matched_line = None
    if vtype_id:
        v_lines = lines_qs.filter(vehicle_type_id=vtype_id)
        if route_id:
            matched_line = v_lines.filter(route_id=route_id).first()
        if not matched_line:
            matched_line = v_lines.filter(route_id__isnull=True).first()

    if not matched_line and route_id:
        matched_line = lines_qs.filter(route_id=route_id, vehicle_type__isnull=True).first()

    if not matched_line:
        matched_line = lines_qs.filter(route_id__isnull=True, vehicle_type__isnull=True).first()

    if not matched_line:
        card_label = contract.contract_no
        from_str = active_card.valid_from.strftime("%d %b %Y")
        raise BusinessRuleViolation(
            f"No matching line in rate card {card_label} (from {from_str}) for this route/vehicle type."
        )

    user_uid = get_user_uuid(user)

    with transaction.atomic():
        freight_charge = JobCharge.objects.filter(job=job, charge_type="freight").first()
        if freight_charge:
            freight_charge.rate_card_line = matched_line
            freight_charge.rate = matched_line.rate
            freight_charge.source = ChargeSource.RATE_CARD
            freight_charge.updated_by = user_uid
            freight_charge.save(update_fields=["rate_card_line", "rate", "source", "updated_by", "updated_at"])
        else:
            freight_charge = JobCharge.objects.create(
                job=job,
                rate_card_line=matched_line,
                charge_type=matched_line.charge_type or "freight",
                description="Contract freight rate",
                quantity=Decimal("1.00"),
                rate=matched_line.rate,
                source=ChargeSource.RATE_CARD,
                created_by=user_uid,
                updated_by=user_uid,
            )

        from apps.operations.models.exception import OperationException, ExceptionStatus
        open_exceptions = OperationException.objects.filter(
            job_id=job.id,
            exception_type=ExceptionType.MISSING_RATE,
            status=ExceptionStatus.OPEN,
        )
        for ex in open_exceptions:
            ex.status = ExceptionStatus.RESOLVED
            ex.resolved_by_id = user_uid
            currency_str = getattr(job.currency, "code", "PKR") if getattr(job, "currency", None) else "PKR"
            ex.resolution_note = f"Auto-resolved via re-apply rate: matched line @ {currency_str} {matched_line.rate}"
            ex.save(update_fields=["status", "resolved_by", "resolution_note", "updated_at"])

    return job, matched_line.rate

