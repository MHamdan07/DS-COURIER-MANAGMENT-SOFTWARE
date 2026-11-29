from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.notification_service import notify_role
from apps.operations.models import (
    ExceptionDetectedBy,
    ExceptionSourceModule,
    ExceptionType,
    JobStatus,
    ReadingSource,
    Trip,
    TripEvent,
    TripEventSource,
    TripEventType,
    TripReading,
    TripReadingType,
    TripStatus,
)
from apps.operations.services.exception_service import raise_exception
from apps.operations.services.rrr_service import sync_rrr_status
from .utils import get_user_uuid


_TRIP_FINANCIAL_CLOSE_GUARDS = []


def register_trip_financial_close_guard(guard_callable):
    """
    Registers a guard callable for trip financial close validation.
    Callable signature: guard(trip: Trip, user: Any) -> None
    Should raise BusinessRuleViolation if financial close is blocked.
    """
    if guard_callable not in _TRIP_FINANCIAL_CLOSE_GUARDS:
        _TRIP_FINANCIAL_CLOSE_GUARDS.append(guard_callable)


def transition_trip_status(
    trip_id: uuid.UUID | Any,
    to_status: str,
    occurred_at=None,
    note: str | None = None,
    user: Any = None,
) -> Trip:
    """
    State machine for trip execution. Enforces odometer checks, location resolution,
    and verification rules. Records trip events and raises exceptions on missing data.
    """
    if hasattr(trip_id, "id"):
        trip = trip_id
    else:
        trip = (
            Trip.objects.select_related("job", "vehicle", "job__delivery_location", "dispatch")
            .filter(id=trip_id)
            .first()
        )
    if not trip:
        raise BusinessRuleViolation(f"Trip {trip_id} not found.")

    if occurred_at is None:
        occurred_at = timezone.now()

    # Rule 4 & 2: 'verified' and 'financially_closed' require trips:verify; others require trips:write
    if to_status in [TripStatus.VERIFIED, TripStatus.FINANCIALLY_CLOSED]:
        if not can(user, "trips:verify", branch_id=trip.branch_id):
            raise PermissionDeniedError(
                f"Permission 'trips:verify' is required to transition trip to '{to_status}'."
            )
    else:
        if not can(user, "trips:write", branch_id=trip.branch_id):
            raise PermissionDeniedError(
                f"Permission 'trips:write' is required to transition trip in this branch."
            )

    with transaction.atomic():
        from_status = trip.status

        if to_status == TripStatus.STARTED:
            if trip.start_odometer_km is None:
                reading = (
                    TripReading.objects.filter(
                        trip=trip,
                        reading_type=TripReadingType.START_ODOMETER,
                        is_accepted=True,
                    )
                    .first()
                )
                if not reading:
                    raise BusinessRuleViolation(
                        "An accepted start odometer reading is required before trip can start."
                    )
                trip.start_odometer_km = Decimal(str(reading.value))

            if trip.vehicle and trip.vehicle.current_odometer_km is not None and trip.start_odometer_km < trip.vehicle.current_odometer_km:
                raise BusinessRuleViolation(
                    f"Start odometer ({trip.start_odometer_km} km) cannot be less than vehicle current odometer ({trip.vehicle.current_odometer_km} km)."
                )

            trip.status = TripStatus.STARTED
            trip.start_at = occurred_at
            trip.job.status = JobStatus.IN_TRANSIT
            trip.job.save(update_fields=["status", "updated_at"])

        elif to_status == TripStatus.IN_TRANSIT:
            trip.status = TripStatus.IN_TRANSIT

        elif to_status == TripStatus.ARRIVED:
            trip.status = TripStatus.ARRIVED
            trip.arrived_at = occurred_at

        elif to_status == TripStatus.DELIVERED:
            trip.status = TripStatus.DELIVERED
            trip.delivered_at = occurred_at
            trip.job.status = JobStatus.DELIVERED
            trip.job.save(update_fields=["status", "updated_at"])

        elif to_status == TripStatus.RETURN_CLOSED:
            if trip.end_odometer_km is None:
                reading = (
                    TripReading.objects.filter(
                        trip=trip,
                        reading_type=TripReadingType.END_ODOMETER,
                        is_accepted=True,
                    )
                    .first()
                )
                if not reading:
                    raise BusinessRuleViolation(
                        "An accepted end odometer reading is required before trip return can be closed."
                    )
                trip.end_odometer_km = Decimal(str(reading.value))

            if trip.start_odometer_km is not None and trip.end_odometer_km < trip.start_odometer_km:
                raise BusinessRuleViolation(
                    f"End odometer ({trip.end_odometer_km}) cannot be less than start odometer ({trip.start_odometer_km})."
                )

            if trip.vehicle and trip.vehicle.current_odometer_km is not None and trip.end_odometer_km < trip.vehicle.current_odometer_km:
                raise BusinessRuleViolation(
                    f"End odometer ({trip.end_odometer_km} km) cannot be less than vehicle current odometer ({trip.vehicle.current_odometer_km} km)."
                )

            # Rule 4: return_closed sets end_location to the job's delivery location when empty
            if not trip.end_location_id:
                trip.end_location = trip.job.delivery_location

            trip.status = TripStatus.RETURN_CLOSED
            trip.end_at = occurred_at

            # Update vehicle odometer and status
            trip.vehicle.current_odometer_km = trip.end_odometer_km
            trip.vehicle.current_status = "available"
            trip.vehicle.save(update_fields=["current_odometer_km", "current_status", "updated_at"])

            # Update trailer status if assigned
            if trip.trailer:
                trip.trailer.current_status = "available"
                trip.trailer.save(update_fields=["current_status", "updated_at"])

            if trip.dispatch_id:
                trip.dispatch.is_active = False
                trip.dispatch.save(update_fields=["is_active", "updated_at"])

        elif to_status == TripStatus.VERIFIED:
            # Enforce completeness of operational readings
            if (
                trip.start_odometer_km is None
                or trip.end_odometer_km is None
                or trip.start_at is None
                or trip.end_at is None
            ):
                raise_exception(
                    company_id=trip.company_id,
                    branch_id=trip.branch_id,
                    exception_type=ExceptionType.MISSING_INFORMATION,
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
                    alert_type_code="trip_missing_information",
                    company_id=trip.company_id,
                    branch_id=trip.branch_id,
                    title="Trip Missing Information",
                    message=f"Trip {trip.trip_no} is missing required odometer or timestamp readings.",
                    entity_type="trips",
                    entity_id=trip.id,
                )

                raise BusinessRuleViolation(
                    f"Trip {trip.trip_no} cannot be verified: missing start/end odometer or timestamps."
                )

            user_uid = get_user_uuid(user)
            trip.status = TripStatus.VERIFIED
            trip.verified_by_id = user_uid
            trip.verified_at = occurred_at

            trip.job.status = JobStatus.TRIP_CLOSED
            trip.job.save(update_fields=["status", "updated_at"])
            sync_rrr_status(trip.job.rrr_id)

        elif to_status == TripStatus.FINANCIALLY_CLOSED:
            for guard in _TRIP_FINANCIAL_CLOSE_GUARDS:
                guard(trip, user)
            trip.status = TripStatus.FINANCIALLY_CLOSED
            trip.financially_closed_at = occurred_at

        else:
            raise BusinessRuleViolation(f"Invalid target trip status '{to_status}'.")

        user_uid = get_user_uuid(user)
        trip.updated_by = user_uid
        trip.save()

        # Audit status transition
        TripEvent.objects.create(
            trip=trip,
            event_type=TripEventType.STATUS_CHANGE,
            from_status=from_status,
            to_status=to_status,
            occurred_at=occurred_at,
            source=TripEventSource.MANUAL,
            recorded_by_id=user_uid,
            created_by=user_uid,
            updated_by=user_uid,
        )

        if note and note.strip():
            TripEvent.objects.create(
                trip=trip,
                event_type=TripEventType.NOTE,
                from_status=to_status,
                to_status=to_status,
                occurred_at=occurred_at,
                source=TripEventSource.MANUAL,
                recorded_by_id=user_uid,
                created_by=user_uid,
                updated_by=user_uid,
            )

        return trip


def record_trip_reading(
    trip_id: uuid.UUID | Any | None = None,
    reading_type: str = "",
    value: Decimal = Decimal("0"),
    source: str = ReadingSource.MANUAL,
    override_reason: str | None = None,
    user: Any = None,
    trip: Any = None,
) -> TripReading:
    """
    Records a telemetry or manual reading (start/end odometer, fuel).
    If an accepted reading already exists, requires 'trips:override' and an override reason.
    """
    if trip is not None:
        trip_obj = trip
    else:
        trip_obj = Trip.objects.filter(id=trip_id).first()

    if not trip_obj:
        raise BusinessRuleViolation(f"Trip {trip_id or trip} not found.")

    trip = trip_obj

    if not can(user, "trips:write", branch_id=trip.branch_id):
        raise PermissionDeniedError("Unauthorized to record readings for trips in this branch.")

    with transaction.atomic():
        existing = TripReading.objects.filter(
            trip=trip,
            reading_type=reading_type,
            is_accepted=True,
        ).first()

        if existing:
            is_start_odo_pre_start = (
                reading_type == TripReadingType.START_ODOMETER
                and trip.status in [TripStatus.CREATED, TripStatus.DISPATCHED]
            )
            has_override_perm = can(user, "trips:override", branch_id=trip.branch_id)
            has_write_perm = can(user, "trips:write", branch_id=trip.branch_id)

            if not (
                source == ReadingSource.MANUAL
                and (has_override_perm or (is_start_odo_pre_start and has_write_perm))
                and override_reason
                and override_reason.strip()
            ):
                raise PermissionDeniedError(
                    f"An accepted reading of type '{reading_type}' already exists. "
                    "Start odometer correction before trip start requires a non-empty audit reason."
                )

            user_uid = get_user_uuid(user)
            existing.is_accepted = False
            existing.updated_by = user_uid
            existing.save(update_fields=["is_accepted", "updated_by", "updated_at"])

            from apps.platform.models import AuditLog
            AuditLog.objects.create(
                company_id=trip.company_id,
                user_id=user_uid,
                action="update",
                entity_type="Trip",
                entity_id=trip.id,
                old_values={"value": float(existing.value)},
                new_values={
                    "reading_type": str(reading_type),
                    "value": float(value),
                    "reason": override_reason.strip(),
                },
            )

        if reading_type == TripReadingType.START_ODOMETER and trip.vehicle:
            if Decimal(str(value)) < trip.vehicle.current_odometer_km:
                raise BusinessRuleViolation(
                    f"Trip start odometer ({value} km) cannot be lower than vehicle current odometer ({trip.vehicle.current_odometer_km} km)."
                )

        user_uid = get_user_uuid(user)
        reading = TripReading.objects.create(
            trip=trip,
            reading_type=reading_type,
            value=value,
            source=source,
            captured_at=timezone.now(),
            captured_by_id=user_uid,
            is_accepted=True,
            override_reason=override_reason.strip() if override_reason else None,
            created_by=user_uid,
            updated_by=user_uid,
        )

        # Sync accepted readings into trip model directly
        if reading_type == TripReadingType.START_ODOMETER:
            trip.start_odometer_km = Decimal(str(round(value, 1)))
            trip.save(update_fields=["start_odometer_km", "distance_km", "updated_at"])
        elif reading_type == TripReadingType.END_ODOMETER:
            trip.end_odometer_km = Decimal(str(round(value, 1)))
            trip.save(update_fields=["end_odometer_km", "distance_km", "updated_at"])

        return reading
