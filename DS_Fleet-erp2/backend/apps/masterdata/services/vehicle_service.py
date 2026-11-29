from decimal import Decimal
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.masterdata.models import Vehicle, VehicleAttachment, VEHICLE_STATUS_CHOICES


def attach_trailer(
    prime_mover_id: uuid.UUID,
    trailer_id: uuid.UUID,
    attached_at: timezone.datetime | None = None,
    change_type: str = "attach",
    reason: str | None = None,
    user=None,
) -> VehicleAttachment:
    """
    Attaches a trailer to a prime mover.
    Enforces category checks, same company, and exclusion rules.
    If change_type == 'replacement', closes the prime mover's current attachment
    at attached_at.
    """
    if str(prime_mover_id) == str(trailer_id):
        raise BusinessRuleViolation("Prime mover and trailer cannot be the same vehicle.")

    if attached_at is None:
        attached_at = timezone.now()

    with transaction.atomic():
        pm = (
            Vehicle.objects.select_for_update()
            .select_related("vehicle_type", "company")
            .filter(id=prime_mover_id)
            .first()
        )
        if not pm:
            raise BusinessRuleViolation(f"Prime mover vehicle {prime_mover_id} not found.")

        tr = (
            Vehicle.objects.select_for_update()
            .select_related("vehicle_type", "company")
            .filter(id=trailer_id)
            .first()
        )
        if not tr:
            raise BusinessRuleViolation(f"Trailer vehicle {trailer_id} not found.")

        if pm.company_id != tr.company_id:
            raise BusinessRuleViolation("Prime mover and trailer must belong to the same company.")

        if pm.vehicle_type.category != "prime_mover":
            raise BusinessRuleViolation(
                f"Vehicle {pm.unit_no} is not a prime mover (category: {pm.vehicle_type.category})."
            )

        if tr.vehicle_type.category != "trailer":
            raise BusinessRuleViolation(
                f"Vehicle {tr.unit_no} is not a trailer (category: {tr.vehicle_type.category})."
            )

        # Check existing active attachment on trailer
        active_tr_att = VehicleAttachment.objects.filter(
            trailer_id=trailer_id,
            detached_at__isnull=True,
        ).first()
        if active_tr_att:
            raise BusinessRuleViolation(
                f"Trailer {tr.unit_no} is already attached to vehicle {active_tr_att.prime_mover_id}."
            )

        # Check existing active attachment on prime mover
        active_pm_att = VehicleAttachment.objects.filter(
            prime_mover_id=prime_mover_id,
            detached_at__isnull=True,
        ).first()

        if active_pm_att:
            if change_type == "replacement":
                if attached_at <= active_pm_att.attached_at:
                    raise BusinessRuleViolation(
                        "Replacement attached_at must be strictly after the previous attachment time."
                    )
                active_pm_att.detached_at = attached_at
                active_pm_att.save(update_fields=["detached_at", "updated_at"])
            else:
                raise BusinessRuleViolation(
                    f"Prime mover {pm.unit_no} already has an active attached trailer. "
                    "Use change_type='replacement' to replace."
                )

        attachment = VehicleAttachment.objects.create(
            prime_mover=pm,
            trailer=tr,
            attached_at=attached_at,
            change_type=change_type,
            reason=reason,
        )
        return attachment


def detach_trailer(
    attachment_id: uuid.UUID,
    detached_at: timezone.datetime | None = None,
    user=None,
) -> VehicleAttachment:
    """
    Detaches a currently attached trailer.
    """
    if detached_at is None:
        detached_at = timezone.now()

    with transaction.atomic():
        attachment = (
            VehicleAttachment.objects.select_for_update()
            .filter(id=attachment_id)
            .first()
        )
        if not attachment:
            raise BusinessRuleViolation(f"Vehicle attachment {attachment_id} not found.")

        if attachment.detached_at is not None:
            raise BusinessRuleViolation("Vehicle attachment is already detached.")

        if detached_at <= attachment.attached_at:
            raise BusinessRuleViolation("Detached time must be strictly after attached time.")

        attachment.detached_at = detached_at
        attachment.save(update_fields=["detached_at", "updated_at"])
        return attachment


def update_vehicle_odometer(
    vehicle_id: uuid.UUID,
    new_odometer_km: Decimal | float | int,
    user=None,
    reason: str | None = None,
) -> Vehicle:
    """
    Thread-safely updates vehicle odometer, ensuring values are monotonically increasing.
    Records AuditLog with old/new readings and reason.
    """
    new_km = Decimal(str(new_odometer_km))
    with transaction.atomic():
        vehicle = Vehicle.objects.select_for_update().filter(id=vehicle_id).first()
        if not vehicle:
            raise BusinessRuleViolation(f"Vehicle {vehicle_id} not found.")

        if new_km < vehicle.current_odometer_km:
            raise BusinessRuleViolation(
                f"New odometer reading ({new_km} km) cannot be less than "
                f"current reading ({vehicle.current_odometer_km} km)."
            )

        old_km = vehicle.current_odometer_km
        vehicle.current_odometer_km = new_km
        vehicle.save(update_fields=["current_odometer_km", "updated_at"])

        from apps.platform.models import AuditLog
        user_obj = user if hasattr(user, "is_authenticated") and user.is_authenticated else None
        AuditLog.objects.create(
            company=vehicle.company,
            branch=vehicle.home_branch,
            user=user_obj,
            action="update",
            entity_type="VehicleOdometer",
            entity_id=vehicle.id,
            old_values={"odometer_km": str(old_km)},
            new_values={"odometer_km": str(new_km), "reason": reason or ""},
        )
        return vehicle


def update_vehicle_status(
    vehicle_id: uuid.UUID,
    new_status: str,
    user=None,
) -> Vehicle:
    """
    Updates the operational status of a vehicle.
    """
    allowed_statuses = [choice[0] for choice in VEHICLE_STATUS_CHOICES]
    if new_status not in allowed_statuses:
        raise BusinessRuleViolation(
            f"Invalid vehicle status '{new_status}'. Allowed: {', '.join(allowed_statuses)}."
        )

    with transaction.atomic():
        vehicle = Vehicle.objects.select_for_update().filter(id=vehicle_id).first()
        if not vehicle:
            raise BusinessRuleViolation(f"Vehicle {vehicle_id} not found.")

        vehicle.current_status = new_status
        vehicle.save(update_fields=["current_status", "updated_at"])
        return vehicle
