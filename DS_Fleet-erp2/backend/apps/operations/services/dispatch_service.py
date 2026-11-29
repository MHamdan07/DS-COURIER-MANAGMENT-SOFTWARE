from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.models import ApprovalRequest
from apps.platform.services.approval_service import (
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.number_sequence_service import get_next_number
from apps.masterdata.models import Driver, Vehicle
from apps.operations.models import (
    Dispatch,
    DispatchStatus,
    Job,
    JobStatus,
    Trip,
    TripEvent,
    TripEventSource,
    TripEventType,
    TripStatus,
)
from apps.operations.services.rrr_service import sync_rrr_status
from .utils import get_user_uuid


def plan_dispatch(
    job_id: uuid.UUID | Any | None = None,
    vehicle_id: uuid.UUID | Any | None = None,
    planned_departure_at=None,
    trailer_id: uuid.UUID | Any | None = None,
    driver_id: uuid.UUID | Any | None = None,
    eta_at=None,
    user: Any = None,
    job: Any = None,
    vehicle: Any = None,
    driver: Any = None,
    trailer: Any = None,
) -> Dispatch:
    """
    Plans resource dispatch for a ready or assigned job.
    Enforces prime mover category, active status, and driver requirements.
    Deactivates any prior active dispatch for the job.
    Auto-authorizes if no approval rule applies; otherwise requests approval.
    """
    if job is not None:
        job_obj = job
    else:
        job_obj = Job.objects.select_related("rrr_line", "company", "branch").filter(id=job_id).first()

    if not job_obj:
        raise BusinessRuleViolation(f"Job {job_id or job} not found.")
    job = job_obj

    if not can(user, "dispatch:write", branch_id=job.branch_id):
        raise PermissionDeniedError("Unauthorized to plan dispatch in this branch.")

    if job.status not in [JobStatus.READY, JobStatus.ASSIGNED]:
        raise BusinessRuleViolation(
            f"Job {job.job_no} must be in status 'ready' or 'assigned' to plan dispatch (current: '{job.status}')."
        )

    # 1. Validate vehicle
    if vehicle is not None:
        vehicle_obj = vehicle
    else:
        vehicle_obj = (
            Vehicle.objects.select_related("vehicle_type")
            .filter(id=vehicle_id, deleted_at__isnull=True)
            .first()
        )
    if not vehicle_obj:
        raise BusinessRuleViolation(f"Vehicle {vehicle_id or vehicle} not found.")
    vehicle = vehicle_obj

    if driver is not None:
        driver_id = getattr(driver, "id", driver)
    if trailer is not None:
        trailer_id = getattr(trailer, "id", trailer)

    if vehicle.company_id != job.company_id:
        raise BusinessRuleViolation("Vehicle belongs to a different company.")

    if vehicle.vehicle_type.category != "prime_mover":
        raise BusinessRuleViolation(f"Vehicle {vehicle.unit_no} is not a prime mover.")

    if vehicle.current_status not in ["available", "assigned"]:
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} is not available/assigned (current status: '{vehicle.current_status}')."
        )

    other_active = Dispatch.objects.filter(
        vehicle_id=vehicle_id,
        is_active=True,
    ).exclude(job_id=job_id).exists()
    if other_active:
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} is already assigned to another active dispatch."
        )

    # 2. Validate trailer if provided
    trailer = None
    if trailer_id:
        trailer = (
            Vehicle.objects.select_related("vehicle_type")
            .filter(id=trailer_id, deleted_at__isnull=True)
            .first()
        )
        if not trailer:
            raise BusinessRuleViolation(f"Trailer {trailer_id} not found.")
        if trailer.company_id != job.company_id:
            raise BusinessRuleViolation("Trailer belongs to a different company.")
        if trailer.vehicle_type.category not in ["trailer", "container"]:
            raise BusinessRuleViolation(f"Vehicle {trailer.unit_no} is not a trailer or container.")

    # 3. Validate driver
    driver = None
    if job.rrr_line.driver_required and not driver_id:
        raise BusinessRuleViolation(f"Driver is required for job {job.job_no} per RRR line specification.")

    if driver_id:
        driver = Driver.objects.filter(id=driver_id, deleted_at__isnull=True).first()
        if not driver:
            raise BusinessRuleViolation(f"Driver {driver_id} not found.")
        if driver.company_id != job.company_id:
            raise BusinessRuleViolation("Driver belongs to a different company.")
        if driver.status != "active":
            raise BusinessRuleViolation(f"Driver {driver.full_name} is not active (status: '{driver.status}').")

    user_uid = get_user_uuid(user)
    with transaction.atomic():
        # Deactivate previous active dispatch for this job if reassigning
        prev_dispatches = Dispatch.objects.filter(job_id=job_id, is_active=True)
        for prev in prev_dispatches:
            prev.is_active = False
            prev.status = DispatchStatus.CANCELLED
            prev.updated_by = user_uid
            prev.save(update_fields=["is_active", "status", "updated_by", "updated_at"])

            if prev.vehicle_id != vehicle_id:
                Vehicle.objects.filter(
                    id=prev.vehicle_id, current_status="assigned"
                ).update(current_status="available", updated_at=timezone.now())

        # Check approval rule
        rule_exists = has_applicable_rule(
            company_id=job.company_id,
            document_type="dispatch",
            amount=Decimal("0.00"),
        )

        if rule_exists:
            initial_status = DispatchStatus.PLANNED
            authorized_by_id = None
        else:
            initial_status = DispatchStatus.AUTHORIZED
            authorized_by_id = user_uid

        dispatch = Dispatch.objects.create(
            job=job,
            vehicle=vehicle,
            trailer=trailer,
            driver=driver,
            planned_departure_at=planned_departure_at,
            eta_at=eta_at,
            status=initial_status,
            authorized_by_id=authorized_by_id,
            is_active=True,
            created_by=user_uid,
            updated_by=user_uid,
        )

        if rule_exists:
            submit_for_approval(
                company_id=job.company_id,
                branch_id=job.branch_id,
                document_type="dispatch",
                document_id=dispatch.id,
                amount=Decimal("0.00"),
                requested_by=user,
            )

        # Update vehicle status
        vehicle.current_status = "assigned"
        vehicle.save(update_fields=["current_status", "updated_at"])

        # Update job status
        job.status = JobStatus.ASSIGNED
        job.save(update_fields=["status", "updated_at"])

        sync_rrr_status(job.rrr_id)
        return dispatch


def confirm_dispatch(dispatch_id: uuid.UUID | Any, user: Any = None) -> Trip:
    """
    Confirms an authorized dispatch, generating the corresponding Trip record
    and marking resources as dispatched.
    """
    if hasattr(dispatch_id, "id"):
        dispatch = dispatch_id
    else:
        dispatch = (
            Dispatch.objects.select_related("job", "vehicle", "trailer", "driver")
            .filter(id=dispatch_id)
            .first()
        )
    if not dispatch:
        raise BusinessRuleViolation(f"Dispatch {dispatch_id} not found.")

    if not can(user, "dispatch:write", branch_id=dispatch.job.branch_id):
        raise PermissionDeniedError("Unauthorized to confirm dispatch in this branch.")

    if dispatch.status != DispatchStatus.AUTHORIZED:
        raise BusinessRuleViolation(
            f"Dispatch must be 'authorized' before confirmation (current status: '{dispatch.status}')."
        )

    if not dispatch.is_active:
        raise BusinessRuleViolation("Cannot confirm an inactive dispatch.")

    with transaction.atomic():
        now = timezone.now()
        trip_no = get_next_number(
            company_id=dispatch.job.company_id,
            branch_id=dispatch.job.branch_id,
            document_type="trip",
        )

        user_uid = get_user_uuid(user)
        trip = Trip.objects.create(
            company_id=dispatch.job.company_id,
            branch_id=dispatch.job.branch_id,
            trip_no=trip_no,
            job=dispatch.job,
            dispatch=dispatch,
            vehicle=dispatch.vehicle,
            trailer=dispatch.trailer,
            driver=dispatch.driver,
            route=dispatch.job.route,
            status=TripStatus.DISPATCHED,
            created_by=user_uid,
            updated_by=user_uid,
        )

        # Rule 4: Trip creation writes trip_events for created and dispatched
        TripEvent.objects.create(
            trip=trip,
            event_type=TripEventType.STATUS_CHANGE,
            from_status=None,
            to_status=TripStatus.CREATED,
            occurred_at=now,
            source=TripEventSource.SYSTEM,
            recorded_by_id=user_uid,
            created_by=user_uid,
            updated_by=user_uid,
        )
        TripEvent.objects.create(
            trip=trip,
            event_type=TripEventType.STATUS_CHANGE,
            from_status=TripStatus.CREATED,
            to_status=TripStatus.DISPATCHED,
            occurred_at=now,
            source=TripEventSource.SYSTEM,
            recorded_by_id=user_uid,
            created_by=user_uid,
            updated_by=user_uid,
        )

        # Update dispatch status
        dispatch.status = DispatchStatus.CONFIRMED
        dispatch.confirmed_at = now
        dispatch.updated_by = user_uid
        dispatch.save(update_fields=["status", "confirmed_at", "updated_by", "updated_at"])

        # Update vehicle status
        dispatch.vehicle.current_status = "on_trip"
        dispatch.vehicle.save(update_fields=["current_status", "updated_at"])

        # Update trailer status if assigned
        if dispatch.trailer:
            dispatch.trailer.current_status = "on_trip"
            dispatch.trailer.save(update_fields=["current_status", "updated_at"])

        # Update job status
        dispatch.job.status = JobStatus.DISPATCHED
        dispatch.job.save(update_fields=["status", "updated_at"])

        sync_rrr_status(dispatch.job.rrr_id)
        return trip


def cancel_dispatch(
    dispatch_id: uuid.UUID | Any,
    reason: str | None = None,
    user: Any = None,
) -> Dispatch:
    """
    Cancels a planned or authorized dispatch before confirmation/trip execution.
    Closes any pending approval requests and reverts vehicle and job states.
    """
    if hasattr(dispatch_id, "id"):
        dispatch = dispatch_id
    else:
        dispatch = (
            Dispatch.objects.select_related("job", "vehicle")
            .filter(id=dispatch_id)
            .first()
        )
    if not dispatch:
        raise BusinessRuleViolation(f"Dispatch {dispatch_id} not found.")

    if not can(user, "dispatch:write", branch_id=dispatch.job.branch_id):
        raise PermissionDeniedError("Unauthorized to cancel dispatch in this branch.")

    # Rule 3: cancel_dispatch only from 'planned' or 'authorized'
    if dispatch.status not in [DispatchStatus.PLANNED, DispatchStatus.AUTHORIZED]:
        raise BusinessRuleViolation(
            f"Dispatch cannot be cancelled from status '{dispatch.status}' (only 'planned' or 'authorized')."
        )

    with transaction.atomic():
        # Rule 3: close pending approval request as rejected
        ApprovalRequest.objects.filter(
            document_type="dispatch",
            document_id=dispatch.id,
            status="pending",
        ).update(
            status="rejected",
            closed_at=timezone.now(),
            updated_at=timezone.now(),
        )

        dispatch.status = DispatchStatus.CANCELLED
        dispatch.is_active = False
        dispatch.updated_by = get_user_uuid(user)
        dispatch.save(update_fields=["status", "is_active", "updated_by", "updated_at"])

        # Free vehicle if assigned
        if dispatch.vehicle.current_status == "assigned":
            dispatch.vehicle.current_status = "available"
            dispatch.vehicle.save(update_fields=["current_status", "updated_at"])

        # Revert job status back to 'ready'
        dispatch.job.status = JobStatus.READY
        dispatch.job.save(update_fields=["status", "updated_at"])

        sync_rrr_status(dispatch.job.rrr_id)
        return dispatch
