import datetime
from decimal import Decimal
import uuid
from django.db import transaction
from django.db.models import F, Q, Sum
from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.masterdata.models import Vehicle, Vendor
from apps.operations.models import Dispatch, Trip
from apps.maintenance.models import (
    Tyre,
    TyreFitment,
    TyreRetread,
    TyreRetreadStatus,
    TyreStatus,
)
from django.utils import timezone
from .utils import get_user_uuid


def fit_tyre(
    tyre_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    position: str,
    installed_at: datetime.date,
    installed_km: Decimal,
    tread_mm: Decimal | None = None,
    user=None,
) -> TyreFitment:
    pos = position.strip()
    if not pos:
        raise BusinessRuleViolation("Position cannot be empty.")

    tyre = Tyre.objects.filter(id=tyre_id).first()
    if not tyre:
        raise NotFoundError(f"Tyre {tyre_id} not found.")

    vehicle = Vehicle.objects.filter(id=vehicle_id, deleted_at__isnull=True).first()
    if not vehicle:
        raise NotFoundError(f"Vehicle {vehicle_id} not found or deleted.")

    if tyre.company_id != vehicle.company_id:
        raise BusinessRuleViolation(
            f"Tyre company {tyre.company_id} does not match vehicle company {vehicle.company_id}."
        )

    if tyre.status != TyreStatus.IN_STOCK:
        raise BusinessRuleViolation(
            f"Tyre {tyre.serial_no} cannot be fitted (status: {tyre.status}; required: in_stock)."
        )

    if vehicle.current_status == "disposed":
        raise BusinessRuleViolation(f"Cannot fit tyre to disposed vehicle {vehicle.unit_no}.")

    if vehicle.current_odometer_km is not None and installed_km < vehicle.current_odometer_km:
        raise BusinessRuleViolation(
            f"Installed odometer reading ({installed_km} km) cannot be less than "
            f"vehicle's current odometer reading ({vehicle.current_odometer_km} km)."
        )

    # Check open trip on vehicle (as vehicle_id OR trailer_id)
    open_trip_statuses = [
        "created",
        "dispatched",
        "started",
        "in_transit",
        "arrived",
        "delivered",
    ]
    if Trip.objects.filter(
        Q(vehicle_id=vehicle.id) | Q(trailer_id=vehicle.id),
        status__in=open_trip_statuses,
    ).exists():
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} has an open trip. Tyre fitment not allowed during active trip."
        )

    # Check active dispatch
    if Dispatch.objects.filter(
        Q(vehicle_id=vehicle.id) | Q(trailer_id=vehicle.id),
        is_active=True,
    ).exclude(status="cancelled").exists():
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} is on an active dispatch. Tyre fitment not allowed."
        )

    with transaction.atomic():
        # Check position is free on vehicle
        if TyreFitment.objects.filter(
            vehicle=vehicle,
            position=pos,
            removed_at__isnull=True,
        ).exists():
            raise BusinessRuleViolation(
                f"Position '{pos}' on vehicle {vehicle.unit_no} is already occupied by an installed tyre."
            )

        # Check tyre has no open fitment
        if TyreFitment.objects.filter(
            tyre=tyre,
            removed_at__isnull=True,
        ).exists():
            raise BusinessRuleViolation(f"Tyre {tyre.serial_no} already has an open fitment.")

        user_id = get_user_uuid(user)
        fitment = TyreFitment.objects.create(
            tyre=tyre,
            vehicle=vehicle,
            position=pos,
            installed_at=installed_at,
            installed_km=installed_km,
            tread_depth_install_mm=tread_mm,
            created_by=user_id,
            updated_by=user_id,
        )

        tyre.status = TyreStatus.FITTED
        tyre.current_vehicle = vehicle
        tyre.current_position = pos
        tyre.updated_by = user_id
        tyre.save(update_fields=["status", "current_vehicle", "current_position", "updated_by", "updated_at"])

    return fitment


def remove_tyre(
    tyre_id: uuid.UUID,
    removed_at: datetime.date,
    removed_km: Decimal,
    tread_mm: Decimal | None,
    reason: str,
    next_status: str,
    vendor_id: uuid.UUID | None = None,
    user=None,
) -> TyreFitment:
    tyre = Tyre.objects.filter(id=tyre_id).first()
    if not tyre:
        raise NotFoundError(f"Tyre {tyre_id} not found.")

    if tyre.status != TyreStatus.FITTED:
        raise BusinessRuleViolation(f"Tyre {tyre.serial_no} is not fitted (status: {tyre.status}).")

    if next_status not in [TyreStatus.IN_STOCK, TyreStatus.RETREADING, TyreStatus.SCRAPPED]:
        raise BusinessRuleViolation(
            f"Invalid next status: {next_status}. Allowed: in_stock, retreading, scrapped."
        )

    vehicle = tyre.current_vehicle
    if not vehicle:
        raise BusinessRuleViolation(f"Tyre {tyre.serial_no} does not have an associated vehicle.")

    open_trip_statuses = [
        "created",
        "dispatched",
        "started",
        "in_transit",
        "arrived",
        "delivered",
    ]
    if Trip.objects.filter(
        Q(vehicle_id=vehicle.id) | Q(trailer_id=vehicle.id),
        status__in=open_trip_statuses,
    ).exists():
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} has an open trip. Tyre removal not allowed during active trip."
        )

    if Dispatch.objects.filter(
        Q(vehicle_id=vehicle.id) | Q(trailer_id=vehicle.id),
        is_active=True,
    ).exclude(status="cancelled").exists():
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} is on an active dispatch. Tyre removal not allowed."
        )

    vendor = None
    if next_status == TyreStatus.RETREADING:
        if not vendor_id:
            raise BusinessRuleViolation("Vendor is required when moving tyre to retreading status.")
        vendor = Vendor.objects.filter(id=vendor_id).first()
        if not vendor:
            raise NotFoundError(f"Vendor {vendor_id} not found.")
        if vendor.company_id != tyre.company_id:
            raise BusinessRuleViolation("Retread vendor company does not match tyre company.")

    with transaction.atomic():
        fitment = (
            TyreFitment.objects.filter(tyre=tyre, removed_at__isnull=True)
            .order_by("-installed_at")
            .first()
        )
        if not fitment:
            raise NotFoundError(f"No open fitment found for tyre {tyre.serial_no}.")

        if removed_km < fitment.installed_km:
            raise BusinessRuleViolation(
                f"Removal km ({removed_km}) cannot be less than installed km ({fitment.installed_km})."
            )

        if removed_at < fitment.installed_at:
            raise BusinessRuleViolation(
                f"Removal date ({removed_at}) cannot be earlier than install date ({fitment.installed_at})."
            )

        user_id = get_user_uuid(user)
        fitment.removed_at = removed_at
        fitment.removed_km = removed_km
        fitment.tread_depth_removal_mm = tread_mm
        fitment.removal_reason = reason
        fitment.updated_by = user_id
        fitment.save(
            update_fields=[
                "removed_at",
                "removed_km",
                "tread_depth_removal_mm",
                "removal_reason",
                "updated_by",
                "updated_at",
            ]
        )

        tyre.status = next_status
        tyre.current_vehicle = None
        tyre.current_position = None
        tyre.updated_by = user_id
        tyre.save(update_fields=["status", "current_vehicle", "current_position", "updated_by", "updated_at"])

        if next_status == TyreStatus.RETREADING:
            TyreRetread.objects.create(
                tyre=tyre,
                vendor=vendor,
                sent_at=removed_at,
                status=TyreRetreadStatus.SENT,
                created_by=user_id,
                updated_by=user_id,
            )

    return fitment


def receive_retread(
    retread_id: uuid.UUID,
    returned_at: datetime.date,
    cost: Decimal | None,
    accepted: bool,
    user=None,
) -> TyreRetread:
    with transaction.atomic():
        retread = TyreRetread.objects.select_for_update().filter(id=retread_id).first()
        if not retread:
            raise NotFoundError(f"Tyre retread {retread_id} not found.")

        if retread.status != TyreRetreadStatus.SENT:
            raise BusinessRuleViolation(
                f"Tyre retread {retread_id} cannot be received (status: {retread.status}; required: sent)."
            )

        if returned_at < retread.sent_at:
            raise BusinessRuleViolation(
                f"Return date ({returned_at}) cannot be before sent date ({retread.sent_at})."
            )

        actual_cost = cost if cost is not None else Decimal("0.00")
        if actual_cost < 0:
            raise BusinessRuleViolation("Retread cost cannot be negative.")

        tyre = Tyre.objects.select_for_update().filter(id=retread.tyre_id).first()
        user_id = get_user_uuid(user)

        if accepted:
            retread.status = TyreRetreadStatus.RETURNED
            retread.returned_at = returned_at
            retread.cost = actual_cost
            retread.updated_by = user_id
            retread.save(update_fields=["status", "returned_at", "cost", "updated_by", "updated_at"])

            tyre.status = TyreStatus.IN_STOCK
            tyre.retread_count += 1
            tyre.updated_by = user_id
            tyre.save(update_fields=["status", "retread_count", "updated_by", "updated_at"])
        else:
            retread.status = TyreRetreadStatus.REJECTED
            retread.returned_at = returned_at
            retread.cost = actual_cost
            retread.updated_by = user_id
            retread.save(update_fields=["status", "returned_at", "cost", "updated_by", "updated_at"])

            tyre.status = TyreStatus.SCRAPPED
            tyre.disposed_at = returned_at
            tyre.disposal_value = Decimal("0.00")
            tyre.updated_by = user_id
            tyre.save(update_fields=["status", "disposed_at", "disposal_value", "updated_by", "updated_at"])

    return retread


def scrap_tyre(
    tyre_id: uuid.UUID,
    disposed_at: datetime.date,
    disposal_value: Decimal | None = None,
    user=None,
) -> Tyre:
    tyre = Tyre.objects.filter(id=tyre_id).first()
    if not tyre:
        raise NotFoundError(f"Tyre {tyre_id} not found.")

    if tyre.status == TyreStatus.FITTED:
        raise BusinessRuleViolation(
            f"Fitted tyre {tyre.serial_no} cannot be scrapped directly. Remove tyre from vehicle first."
        )

    user_id = get_user_uuid(user)
    tyre.status = TyreStatus.SCRAPPED
    tyre.disposed_at = disposed_at
    tyre.disposal_value = disposal_value if disposal_value is not None else Decimal("0.00")
    tyre.updated_by = user_id
    tyre.save(update_fields=["status", "disposed_at", "disposal_value", "updated_by", "updated_at"])
    return tyre


def get_tyre_cost_per_km(tyre_id: uuid.UUID) -> Decimal | None:
    tyre = Tyre.objects.filter(id=tyre_id).first()
    if not tyre:
        return None

    purchase_cost = tyre.purchase_cost or Decimal("0.00")
    retread_cost = (
        TyreRetread.objects.filter(tyre=tyre, status=TyreRetreadStatus.RETURNED).aggregate(
            total=Sum("cost")
        )["total"]
        or Decimal("0.00")
    )

    total_cost = purchase_cost + retread_cost

    # Km from completed fitments
    closed_km = (
        TyreFitment.objects.filter(tyre=tyre, removed_at__isnull=False).aggregate(
            total=Sum(F("removed_km") - F("installed_km"))
        )["total"]
        or Decimal("0.0")
    )

    # Km from open fitment
    open_fitment = TyreFitment.objects.filter(tyre=tyre, removed_at__isnull=True).select_related("vehicle").first()
    open_km = Decimal("0.0")
    if open_fitment and open_fitment.vehicle.current_odometer_km is not None:
        open_km = max(Decimal("0.0"), open_fitment.vehicle.current_odometer_km - open_fitment.installed_km)

    total_km = closed_km + open_km
    if total_km <= 0:
        return None

    return round(total_cost / total_km, 4)


def correct_fitment_odometer(
    fitment_id: uuid.UUID,
    new_installed_km: Decimal,
    reason: str,
    user=None,
) -> TyreFitment:
    """
    Corrects a tyre fitment's installed odometer reading with mandatory reason and AuditLog.
    """
    if not reason or not reason.strip():
        raise BusinessRuleViolation("A reason is mandatory for correcting a fitment odometer reading.")

    new_km = Decimal(str(new_installed_km))
    with transaction.atomic():
        fitment = TyreFitment.objects.select_for_update().filter(id=fitment_id).select_related("tyre", "vehicle").first()
        if not fitment:
            raise NotFoundError(f"Tyre fitment {fitment_id} not found.")

        old_km = fitment.installed_km
        fitment.installed_km = new_km
        user_id = get_user_uuid(user)
        fitment.updated_by = user_id
        fitment.save(update_fields=["installed_km", "updated_by", "updated_at"])

        from apps.platform.models import AuditLog
        user_obj = user if hasattr(user, "is_authenticated") and user.is_authenticated else None

        AuditLog.objects.create(
            company=fitment.vehicle.company,
            branch=fitment.vehicle.home_branch,
            user=user_obj,
            action="update",
            entity_type="TyreFitmentOdometer",
            entity_id=fitment.id,
            old_values={"installed_km": str(old_km)},
            new_values={"installed_km": str(new_km), "reason": reason.strip()},
        )

        return fitment
