import datetime
from typing import Any
import uuid
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.notification_service import notify_role
from apps.platform.services.settings_service import get_setting
from apps.operations.models import (
    Dispatch,
    DispatchStatus,
    ExceptionDetectedBy,
    ExceptionSourceModule,
    ExceptionStatus,
    ExceptionType,
    OperationException,
    Trip,
    TripStatus,
)
from .utils import get_user_uuid


def raise_exception(
    company_id: uuid.UUID | Any | None = None,
    branch_id: uuid.UUID | Any | None = None,
    exception_type: str = "",
    source_module: str = ExceptionSourceModule.OPERATIONS,
    vehicle_id: uuid.UUID | Any | None = None,
    driver_id: uuid.UUID | Any | None = None,
    job_id: uuid.UUID | Any | None = None,
    trip_id: uuid.UUID | Any | None = None,
    source_entity_type: str | None = None,
    source_entity_id: uuid.UUID | None = None,
    detected_by: str = ExceptionDetectedBy.SYSTEM,
    company: Any = None,
    branch: Any = None,
    vehicle: Any = None,
    driver: Any = None,
    job: Any = None,
    trip: Any = None,
) -> OperationException:
    """
    Idempotently records an operational or tracking exception.
    If an open exception already exists with the same signature, returns the existing record.
    """
    if company is not None:
        company_id = getattr(company, "id", company)
    if branch is not None:
        branch_id = getattr(branch, "id", branch)
    if vehicle is not None:
        vehicle_id = getattr(vehicle, "id", vehicle)
    if driver is not None:
        driver_id = getattr(driver, "id", driver)
    if job is not None:
        job_id = getattr(job, "id", job)
    if trip is not None:
        trip_id = getattr(trip, "id", trip)

    existing = OperationException.objects.filter(
        company_id=company_id,
        exception_type=exception_type,
        vehicle_id=vehicle_id,
        job_id=job_id,
        trip_id=trip_id,
        source_entity_id=source_entity_id,
        status=ExceptionStatus.OPEN,
    ).first()

    if existing:
        return existing

    ex = OperationException.objects.create(
        company_id=company_id,
        branch_id=branch_id,
        exception_type=exception_type,
        source_module=source_module,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        job_id=job_id,
        trip_id=trip_id,
        source_entity_type=source_entity_type,
        source_entity_id=source_entity_id,
        detected_by=detected_by,
        detected_at=timezone.now(),
        status=ExceptionStatus.OPEN,
    )
    return ex


def resolve_exception(
    exception_id: uuid.UUID | Any,
    resolution_note: str = "",
    user: Any = None,
    ip_address: str | None = None,
) -> OperationException:
    """
    Resolves an open operational exception.
    Requires 'exceptions:write' permission and a non-empty resolution note.
    """
    if hasattr(exception_id, "id"):
        ex = exception_id
    else:
        ex = OperationException.objects.filter(id=exception_id).first()

    if not ex:
        raise BusinessRuleViolation(f"Exception {exception_id} not found.")

    if not can(user, "exceptions:write", branch_id=ex.branch_id):
        raise PermissionDeniedError("Unauthorized to resolve exceptions in this branch.")

    if not resolution_note or not resolution_note.strip():
        raise BusinessRuleViolation("A resolution note is required to resolve an exception.")

    ex.status = ExceptionStatus.RESOLVED
    ex.resolved_by_id = get_user_uuid(user)
    ex.resolution_note = resolution_note.strip()
    ex.save(update_fields=["status", "resolved_by", "resolution_note", "updated_at"])

    from apps.platform.models import AuditLog
    user_obj = user if hasattr(user, "is_authenticated") and user.is_authenticated else None
    AuditLog.objects.create(
        company_id=ex.company_id,
        branch_id=ex.branch_id,
        user=user_obj,
        action="resolve_exception",
        entity_type="operation_exception",
        entity_id=str(ex.id),
        new_values={"resolution_note": ex.resolution_note, "exception_type": ex.exception_type},
        ip_address=ip_address,
    )
    return ex


def detect_delays() -> int:
    """
    Detects delayed trips where dispatch ETA + grace period has elapsed
    and trip has not reached arrival or delivery.
    """
    now = timezone.now()
    dispatches = (
        Dispatch.objects.filter(
            is_active=True,
            status=DispatchStatus.CONFIRMED,
            eta_at__isnull=False,
        )
        .select_related("trip", "job")
    )

    detected_count = 0
    for disp in dispatches:
        trip = getattr(disp, "trip", None)
        if not trip:
            continue

        if trip.status in [
            TripStatus.ARRIVED,
            TripStatus.DELIVERED,
            TripStatus.RETURN_CLOSED,
            TripStatus.VERIFIED,
            TripStatus.FINANCIALLY_CLOSED,
        ]:
            continue

        # Look up delay grace minutes from settings
        grace_minutes = get_setting("delay_grace_minutes", company_id=trip.company_id)
        if grace_minutes is None:
            grace_minutes = 30
        try:
            grace_minutes = int(grace_minutes)
        except (ValueError, TypeError):
            grace_minutes = 30

        threshold = disp.eta_at + datetime.timedelta(minutes=grace_minutes)
        if now > threshold:
            ex = raise_exception(
                company_id=trip.company_id,
                branch_id=trip.branch_id,
                exception_type=ExceptionType.DELAY,
                source_module=ExceptionSourceModule.OPERATIONS,
                vehicle_id=trip.vehicle_id,
                driver_id=trip.driver_id,
                job_id=trip.job_id,
                trip_id=trip.id,
                source_entity_type="trips",
                source_entity_id=trip.id,
                detected_by=ExceptionDetectedBy.SYSTEM,
            )

            notify_role(
                alert_type_code="delayed_dispatch",
                company_id=trip.company_id,
                branch_id=trip.branch_id,
                title="Delayed Dispatch",
                message=f"Trip {trip.trip_no} has exceeded ETA by over {grace_minutes} minutes.",
                entity_type="trips",
                entity_id=trip.id,
            )
            detected_count += 1

    return detected_count
