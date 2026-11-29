import datetime
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.masterdata.models import Driver, DriverAssignment, DriverLicense, Vehicle


def assign_driver(
    driver_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    assigned_from: timezone.datetime | None = None,
    user=None,
) -> DriverAssignment:
    """
    Assigns a driver to a vehicle.
    Rules: driver active, same company as vehicle, no overlapping period.
    """
    if assigned_from is None:
        assigned_from = timezone.now()

    with transaction.atomic():
        driver = (
            Driver.objects.select_for_update()
            .filter(id=driver_id)
            .first()
        )
        if not driver:
            raise BusinessRuleViolation(f"Driver {driver_id} not found.")

        if driver.status != "active":
            raise BusinessRuleViolation(
                f"Cannot assign driver {driver.full_name}: status is '{driver.status}', must be 'active'."
            )

        vehicle = (
            Vehicle.objects.select_for_update()
            .filter(id=vehicle_id)
            .first()
        )
        if not vehicle:
            raise BusinessRuleViolation(f"Vehicle {vehicle_id} not found.")

        if driver.company_id != vehicle.company_id:
            raise BusinessRuleViolation("Driver and vehicle must belong to the same company.")

        # Check existing open assignment for this driver
        active_assignment = DriverAssignment.objects.filter(
            driver_id=driver_id,
            assigned_to__isnull=True,
        ).first()

        if active_assignment:
            if assigned_from <= active_assignment.assigned_from:
                raise BusinessRuleViolation(
                    "New assignment start time must be strictly after the current active assignment start."
                )
            active_assignment.assigned_to = assigned_from
            active_assignment.save(update_fields=["assigned_to", "updated_at"])

        assignment = DriverAssignment.objects.create(
            driver=driver,
            vehicle=vehicle,
            assigned_from=assigned_from,
        )
        return assignment


def unassign_driver(
    assignment_id: uuid.UUID,
    assigned_to: timezone.datetime | None = None,
    user=None,
) -> DriverAssignment:
    """
    Closes an active driver assignment.
    """
    if assigned_to is None:
        assigned_to = timezone.now()

    with transaction.atomic():
        assignment = (
            DriverAssignment.objects.select_for_update()
            .filter(id=assignment_id)
            .first()
        )
        if not assignment:
            raise BusinessRuleViolation(f"Driver assignment {assignment_id} not found.")

        if assignment.assigned_to is not None:
            raise BusinessRuleViolation("Driver assignment is already closed.")

        if assigned_to <= assignment.assigned_from:
            raise BusinessRuleViolation("End time must be strictly after start time.")

        assignment.assigned_to = assigned_to
        assignment.save(update_fields=["assigned_to", "updated_at"])
        return assignment


def add_driver_license(
    driver_id: uuid.UUID,
    license_no: str,
    license_class: str | None,
    issue_date: datetime.date | None,
    expiry_date: datetime.date,
    document_id: uuid.UUID | None = None,
    is_current: bool = True,
    user=None,
) -> DriverLicense:
    """
    Records a driver license. If is_current is True, unsets current flag
    on any existing licenses for this driver.
    """
    if issue_date and expiry_date < issue_date:
        raise BusinessRuleViolation("License expiry date cannot be earlier than issue date.")

    with transaction.atomic():
        driver = Driver.objects.filter(id=driver_id).first()
        if not driver:
            raise BusinessRuleViolation(f"Driver {driver_id} not found.")

        if is_current:
            DriverLicense.objects.filter(driver_id=driver_id, is_current=True).update(is_current=False)

        license_obj = DriverLicense.objects.create(
            driver=driver,
            license_no=license_no,
            license_class=license_class,
            issue_date=issue_date,
            expiry_date=expiry_date,
            document_id=document_id,
            is_current=is_current,
        )
        return license_obj
