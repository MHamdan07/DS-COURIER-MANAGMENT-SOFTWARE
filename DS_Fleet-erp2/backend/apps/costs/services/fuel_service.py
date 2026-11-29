from datetime import timedelta
from decimal import Decimal
from typing import Any
import uuid
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.notification_service import notify_role
from apps.platform.services.number_sequence_service import get_next_number
from apps.platform.services.settings_service import get_setting
from apps.operations.services.exception_service import raise_exception
from apps.masterdata.models import Driver, Location, Vehicle, Vendor
from apps.operations.models import Trip
from apps.costs.models import (
    FuelSensorReading,
    FuelSensorReadingType,
    FuelStatus,
    FuelTransaction,
)
from apps.costs.services.closed_period_guard import check_closed_financial_period


def validate_fuel_transaction_relations(
    company_id: uuid.UUID,
    branch_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    driver_id: uuid.UUID | None = None,
    trip_id: uuid.UUID | None = None,
    fuel_station_location_id: uuid.UUID | None = None,
    vendor_id: uuid.UUID | None = None,
    receipt_document_id: uuid.UUID | None = None,
) -> None:
    """
    Validates same-company consistency and specific business constraints for fuel transactions:
    - Trip vehicle must equal fuel vehicle.
    - Station location must be location_type 'fuel_station'.
    - Vendor must be vendor_type 'fuel'.
    """
    vehicle = Vehicle.objects.filter(id=vehicle_id, company_id=company_id).first()
    if not vehicle:
        raise BusinessRuleViolation(f"Vehicle {vehicle_id} does not belong to company {company_id}.")

    if driver_id:
        driver = Driver.objects.filter(id=driver_id, company_id=company_id).first()
        if not driver:
            raise BusinessRuleViolation(f"Driver {driver_id} does not belong to company {company_id}.")

    if trip_id:
        trip = Trip.objects.filter(id=trip_id, company_id=company_id).first()
        if not trip:
            raise BusinessRuleViolation(f"Trip {trip_id} does not belong to company {company_id}.")
        if str(trip.vehicle_id) != str(vehicle_id):
            raise BusinessRuleViolation(
                f"Fuel transaction vehicle {vehicle_id} does not match trip vehicle {trip.vehicle_id}."
            )

    if fuel_station_location_id:
        location = Location.objects.filter(id=fuel_station_location_id, company_id=company_id).first()
        if not location:
            raise BusinessRuleViolation(
                f"Fuel station location {fuel_station_location_id} does not belong to company {company_id}."
            )
        if location.location_type != "fuel_station":
            raise BusinessRuleViolation(
                f"Location {fuel_station_location_id} must have location_type fuel_station (found: {location.location_type})."
            )

    if vendor_id:
        vendor = Vendor.objects.filter(id=vendor_id, company_id=company_id).first()
        if not vendor:
            raise BusinessRuleViolation(f"Vendor {vendor_id} does not belong to company {company_id}.")
        if vendor.vendor_type != "fuel":
            raise BusinessRuleViolation(
                f"Vendor {vendor_id} must have vendor_type fuel (found: {vendor.vendor_type})."
            )


def create_fuel_transaction(
    company_id: uuid.UUID,
    branch_id: uuid.UUID,
    transacted_at,
    vehicle_id: uuid.UUID,
    litres: Decimal,
    rate_per_litre: Decimal,
    fuel_type: str = "diesel",
    odometer_km: Decimal | None = None,
    driver_id: uuid.UUID | None = None,
    trip_id: uuid.UUID | None = None,
    fuel_station_location_id: uuid.UUID | None = None,
    vendor_id: uuid.UUID | None = None,
    receipt_document_id: uuid.UUID | None = None,
    source: str = "manual",
    fuel_no: str | None = None,
    user: Any = None,
) -> FuelTransaction:
    """
    Creates a new draft fuel transaction with sequence numbering and relation validation.
    """
    if user and not can(user, "fuel:write", branch_id=branch_id):
        raise PermissionDeniedError(f"Permission fuel:write required in branch {branch_id}.")

    validate_fuel_transaction_relations(
        company_id=company_id,
        branch_id=branch_id,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        trip_id=trip_id,
        fuel_station_location_id=fuel_station_location_id,
        vendor_id=vendor_id,
        receipt_document_id=receipt_document_id,
    )

    t_date = transacted_at.date() if hasattr(transacted_at, "date") else transacted_at
    if not fuel_no:
        fuel_no = get_next_number(company_id, branch_id, "fuel", date=t_date)

    user_id = getattr(user, "id", user)

    fuel = FuelTransaction.objects.create(
        company_id=company_id,
        branch_id=branch_id,
        fuel_no=fuel_no,
        transacted_at=transacted_at,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        trip_id=trip_id,
        fuel_station_location_id=fuel_station_location_id,
        vendor_id=vendor_id,
        fuel_type=fuel_type,
        odometer_km=odometer_km,
        litres=litres,
        rate_per_litre=rate_per_litre,
        receipt_document_id=receipt_document_id,
        source=source,
        status=FuelStatus.DRAFT,
        created_by=user_id,
        updated_by=user_id,
    )
    return fuel


def update_fuel_transaction(
    fuel_id: uuid.UUID,
    data: dict,
    user: Any = None,
) -> FuelTransaction:
    """
    Updates a fuel transaction. Drafts may be edited only while 'draft'.
    """
    fuel = FuelTransaction.objects.filter(id=fuel_id).first()
    if not fuel:
        raise BusinessRuleViolation(f"Fuel transaction {fuel_id} not found.")

    if fuel.status != FuelStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Fuel transaction {fuel.fuel_no} cannot be edited (status: {fuel.status}; required: draft)."
        )

    branch_id = data.get("branch_id", fuel.branch_id)
    if user and not can(user, "fuel:write", branch_id=branch_id):
        raise PermissionDeniedError(f"Permission fuel:write required in branch {branch_id}.")

    validate_fuel_transaction_relations(
        company_id=fuel.company_id,
        branch_id=branch_id,
        vehicle_id=data.get("vehicle_id", fuel.vehicle_id),
        driver_id=data.get("driver_id", fuel.driver_id),
        trip_id=data.get("trip_id", fuel.trip_id),
        fuel_station_location_id=data.get("fuel_station_location_id", fuel.fuel_station_location_id),
        vendor_id=data.get("vendor_id", fuel.vendor_id),
        receipt_document_id=data.get("receipt_document_id", fuel.receipt_document_id),
    )

    for field, value in data.items():
        if hasattr(fuel, field) and field not in ["id", "fuel_no", "company_id", "total_cost", "status"]:
            setattr(fuel, field, value)

    user_id = getattr(user, "id", user)
    fuel.updated_by = user_id
    fuel.save()
    return fuel


def check_fuel_anomalies(fuel: FuelTransaction) -> None:
    """
    Checks for 4 types of anomalies:
    1. fuel_odometer_regression: odometer lower than previous fill
    2. fuel_efficiency_deviation: deviation > fuel_anomaly_pct vs trailing average
    3. fuel_duplicate: same vehicle, same litres within fuel_duplicate_window_minutes
    4. fuel_sensor_mismatch: discrepancy vs sensor telemetry within fuel_sensor_window_minutes
    """
    company_id = fuel.company_id
    vehicle = fuel.vehicle
    unit_no = vehicle.unit_no if vehicle else str(fuel.vehicle_id)

    # Settings with defaults
    s_anomaly_pct = get_setting("fuel_anomaly_pct", company_id=company_id)
    anomaly_pct = Decimal(str(s_anomaly_pct)) if s_anomaly_pct is not None else Decimal("25")

    s_trailing_fills = get_setting("fuel_trailing_fills", company_id=company_id)
    trailing_fills = int(s_trailing_fills) if s_trailing_fills is not None else 5

    s_dup_window = get_setting("fuel_duplicate_window_minutes", company_id=company_id)
    dup_window_minutes = int(s_dup_window) if s_dup_window is not None else 10

    s_sensor_window = get_setting("fuel_sensor_window_minutes", company_id=company_id)
    sensor_window_minutes = int(s_sensor_window) if s_sensor_window is not None else 120

    s_sensor_tol = get_setting("fuel_sensor_tolerance_pct", company_id=company_id)
    sensor_tolerance_pct = Decimal(str(s_sensor_tol)) if s_sensor_tol is not None else Decimal("10")

    # Fetch previous non-rejected fill for same vehicle
    prev = (
        FuelTransaction.objects.filter(
            vehicle_id=fuel.vehicle_id,
            transacted_at__lte=fuel.transacted_at,
        )
        .exclude(id=fuel.id)
        .exclude(status=FuelStatus.REJECTED)
        .order_by("-transacted_at", "-created_at")
        .first()
    )

    # 1. fuel_odometer_regression
    if prev and fuel.odometer_km is not None and prev.odometer_km is not None:
        if fuel.odometer_km < prev.odometer_km:
            raise_exception(
                company_id=fuel.company_id,
                branch_id=fuel.branch_id,
                exception_type="fuel_odometer_regression",
                source_module="fuel",
                vehicle_id=fuel.vehicle_id,
                driver_id=fuel.driver_id,
                trip_id=fuel.trip_id,
                source_entity_type="fuel_transaction",
                source_entity_id=fuel.id,
            )
            notify_role(
                alert_type_code="fuel_anomaly",
                company_id=fuel.company_id,
                branch_id=fuel.branch_id,
                title=f"Fuel Odometer Regression: {unit_no}",
                message=f"Odometer reading {fuel.odometer_km} km is lower than previous fill ({prev.odometer_km} km).",
                entity_type="fuel_transactions",
                entity_id=fuel.id,
            )

    # 2. fuel_efficiency_deviation
    if (
        prev
        and fuel.odometer_km is not None
        and prev.odometer_km is not None
        and fuel.odometer_km > prev.odometer_km
        and fuel.litres > 0
    ):
        curr_eff = (fuel.odometer_km - prev.odometer_km) / fuel.litres

        # Fetch past trailing fills
        past_fills = list(
            FuelTransaction.objects.filter(
                vehicle_id=fuel.vehicle_id,
                odometer_km__isnull=False,
            )
            .exclude(id=fuel.id)
            .exclude(status=FuelStatus.REJECTED)
            .order_by("-transacted_at", "-created_at")[:trailing_fills]
        )
        # Order them chronologically to compute step efficiencies
        past_fills.sort(key=lambda x: (x.transacted_at, x.created_at))

        efficiencies = []
        for i in range(1, len(past_fills)):
            p_prev = past_fills[i - 1]
            p_curr = past_fills[i]
            if (
                p_curr.odometer_km is not None
                and p_prev.odometer_km is not None
                and p_curr.odometer_km > p_prev.odometer_km
                and p_curr.litres > 0
            ):
                eff = (p_curr.odometer_km - p_prev.odometer_km) / p_curr.litres
                efficiencies.append(eff)

        if len(efficiencies) >= 3:
            avg_eff = sum(efficiencies) / len(efficiencies)
            if avg_eff > 0:
                dev_pct = abs(curr_eff - avg_eff) / avg_eff * 100
                if dev_pct > anomaly_pct:
                    raise_exception(
                        company_id=fuel.company_id,
                        branch_id=fuel.branch_id,
                        exception_type="fuel_efficiency_deviation",
                        source_module="fuel",
                        vehicle_id=fuel.vehicle_id,
                        driver_id=fuel.driver_id,
                        trip_id=fuel.trip_id,
                        source_entity_type="fuel_transaction",
                        source_entity_id=fuel.id,
                    )
                    notify_role(
                        alert_type_code="fuel_anomaly",
                        company_id=fuel.company_id,
                        branch_id=fuel.branch_id,
                        title=f"Fuel Efficiency Deviation: {unit_no}",
                        message=(
                            f"Fuel efficiency of {curr_eff:.2f} km/L deviates > {anomaly_pct}% "
                            f"from historical baseline ({avg_eff:.2f} km/L)."
                        ),
                        entity_type="fuel_transactions",
                        entity_id=fuel.id,
                    )

    # 3. fuel_duplicate - only flagged on the LATER entry referencing the earlier one
    dup_window = timedelta(minutes=dup_window_minutes)
    earlier_dup = (
        FuelTransaction.objects.filter(
            vehicle_id=fuel.vehicle_id,
            litres=fuel.litres,
            transacted_at__gte=fuel.transacted_at - dup_window,
            transacted_at__lte=fuel.transacted_at,
        )
        .exclude(id=fuel.id)
        .exclude(status=FuelStatus.REJECTED)
        .filter(
            Q(transacted_at__lt=fuel.transacted_at)
            | Q(transacted_at=fuel.transacted_at, created_at__lt=fuel.created_at)
        )
        .order_by("-transacted_at", "-created_at")
        .first()
    )
    if earlier_dup:
        raise_exception(
            company_id=fuel.company_id,
            branch_id=fuel.branch_id,
            exception_type="fuel_duplicate",
            source_module="fuel",
            vehicle_id=fuel.vehicle_id,
            driver_id=fuel.driver_id,
            trip_id=fuel.trip_id,
            source_entity_type="fuel_transaction",
            source_entity_id=fuel.id,
        )
        notify_role(
            alert_type_code="fuel_anomaly",
            company_id=fuel.company_id,
            branch_id=fuel.branch_id,
            title=f"Duplicate Fuel Entry: {unit_no}",
            message=f"Possible duplicate of {earlier_dup.fuel_no}. Another fill of {fuel.litres} L exists within {dup_window_minutes} minutes.",
            entity_type="fuel_transactions",
            entity_id=fuel.id,
        )

    # 4. fuel_sensor_mismatch
    sensor_window = timedelta(minutes=sensor_window_minutes)
    sensor_readings = FuelSensorReading.objects.filter(
        vehicle_id=fuel.vehicle_id,
        recorded_at__gte=fuel.transacted_at - sensor_window,
        recorded_at__lte=fuel.transacted_at + sensor_window,
    )
    if sensor_readings.exists():
        refuel_reading = (
            sensor_readings.filter(reading_type=FuelSensorReadingType.REFUEL)
            .order_by("recorded_at")
            .first()
        )
        mismatch = False
        if not refuel_reading:
            mismatch = True
        elif refuel_reading.quantity_litres is not None and fuel.litres > 0:
            diff_pct = abs(refuel_reading.quantity_litres - fuel.litres) / fuel.litres * 100
            if diff_pct > sensor_tolerance_pct:
                mismatch = True

        if mismatch:
            raise_exception(
                company_id=fuel.company_id,
                branch_id=fuel.branch_id,
                exception_type="fuel_sensor_mismatch",
                source_module="fuel",
                vehicle_id=fuel.vehicle_id,
                driver_id=fuel.driver_id,
                trip_id=fuel.trip_id,
                source_entity_type="fuel_transaction",
                source_entity_id=fuel.id,
            )
            notify_role(
                alert_type_code="fuel_anomaly",
                company_id=fuel.company_id,
                branch_id=fuel.branch_id,
                title=f"Fuel Sensor Mismatch: {unit_no}",
                message=(
                    f"Fuel transaction of {fuel.litres} L mismatches sensor refuel telemetry "
                    f"within {sensor_window_minutes} minutes."
                ),
                entity_type="fuel_transactions",
                entity_id=fuel.id,
            )


def submit_fuel_transaction(fuel_id: uuid.UUID, user: Any = None) -> FuelTransaction:
    """
    Submits a fuel transaction for approval.
    Enforces closed period check, marks status 'submitted', runs anomaly checks,
    and submits for approval or auto-approves if no approval rule applies.
    """
    fuel = FuelTransaction.objects.select_related("vehicle").filter(id=fuel_id).first()
    if not fuel:
        raise BusinessRuleViolation(f"Fuel transaction {fuel_id} not found.")

    if user and not can(user, "fuel:write", branch_id=fuel.branch_id):
        raise PermissionDeniedError(f"Permission fuel:write required in branch {fuel.branch_id}.")

    if fuel.status != FuelStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Fuel transaction {fuel.fuel_no} is not in draft status (found: {fuel.status})."
        )

    # Closed-period rule
    check_closed_financial_period(fuel.company_id, fuel.transacted_at.date())

    with transaction.atomic():
        fuel.status = FuelStatus.SUBMITTED
        fuel.updated_by = getattr(user, "id", user)
        fuel.save(update_fields=["status", "updated_by", "updated_at"])

        # Check anomalies
        check_fuel_anomalies(fuel)

        # Check approval rule
        amount = fuel.total_cost
        if has_applicable_rule(fuel.company_id, "fuel", amount):
            submit_for_approval(
                company_id=fuel.company_id,
                branch_id=fuel.branch_id,
                document_type="fuel",
                document_id=fuel.id,
                amount=amount,
                requested_by=user,
            )
        else:
            # Auto-approve
            handle_missing_approval_rule(
                company_id=fuel.company_id,
                branch_id=fuel.branch_id,
                document_type="fuel",
                document_id=fuel.id,
                amount=amount,
                requested_by=user,
            )
            fuel.status = FuelStatus.APPROVED
            fuel.save(update_fields=["status", "updated_at"])

            from core.events import publish

            f_id = fuel.id
            transaction.on_commit(lambda: publish("fuel_approved", fuel_id=f_id))

    return fuel


def delete_fuel_transaction(
    fuel_id: uuid.UUID,
    user: Any = None,
) -> None:
    """
    Deletes a draft fuel transaction.
    Drafts may be deleted by their creator or anyone holding 'fuel:write'.
    Drafts only — submitted, approved, posted, or rejected cannot be deleted.
    Logs deletion in the Audit Trail.
    """
    fuel = FuelTransaction.objects.filter(id=fuel_id).first()
    if not fuel:
        raise BusinessRuleViolation(f"Fuel transaction {fuel_id} not found.")

    if fuel.status != FuelStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Fuel transaction {fuel.fuel_no} cannot be deleted (status: {fuel.status}; required: draft)."
        )

    user_id = getattr(user, "id", None) or getattr(user, "pk", None)
    is_creator = str(fuel.created_by) == str(user_id) if user_id and fuel.created_by else False
    has_perm = can(user, "fuel:write", branch_id=fuel.branch_id) if user else False
    if user and not (is_creator or has_perm or getattr(user, "is_superuser", False)):
        raise PermissionDeniedError(
            f"Permission fuel:write required to delete draft fuel transaction {fuel.fuel_no}."
        )

    from apps.platform.models import AuditLog

    user_obj = user if hasattr(user, "is_authenticated") and user.is_authenticated else None
    AuditLog.objects.create(
        company_id=fuel.company_id,
        branch_id=fuel.branch_id,
        user=user_obj,
        action="delete",
        entity_type="fuel_transaction",
        entity_id=fuel.id,
        old_values={
            "fuel_no": fuel.fuel_no,
            "litres": str(fuel.litres),
            "transacted_at": str(fuel.transacted_at),
            "status": fuel.status,
            "vehicle_id": str(fuel.vehicle_id),
        },
        new_values={},
    )
    c_id = fuel.company_id
    v_id = fuel.vehicle_id
    t_date = fuel.transacted_at.date()
    fuel.delete()

    from core.events import publish
    from django.db import transaction
    transaction.on_commit(lambda: publish("fuel_deleted", company_id=c_id, vehicle_id=v_id, target_date=t_date))

