import datetime
from decimal import Decimal
import uuid
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.platform.models import ApprovalRequest
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.number_sequence_service import get_next_number
from apps.masterdata.models import Incident, Vehicle, Vendor
from apps.operations.models import Dispatch, Trip
from apps.maintenance.models import (
    MaintenanceExternalService,
    MaintenanceJob,
    MaintenanceJobStatus,
    MaintenanceLabour,
    MaintenancePlan,
    MaintenanceSchedule,
    MaintenanceType,
    ScheduleStatus,
    ServiceCategory,
    StockMovement,
    StockMovementType,
    Workshop,
)
from .utils import get_user_uuid


def request_maintenance(
    vehicle_id: uuid.UUID,
    workshop_id: uuid.UUID,
    maintenance_type: str,
    problem: str,
    service_category_id: uuid.UUID | None = None,
    schedule_id: uuid.UUID | None = None,
    incident_id: uuid.UUID | None = None,
    odometer_km: Decimal | None = None,
    user=None,
) -> MaintenanceJob:
    vehicle = Vehicle.objects.filter(id=vehicle_id, deleted_at__isnull=True).first()
    if not vehicle:
        raise NotFoundError(f"Vehicle {vehicle_id} not found or deleted.")

    if not vehicle.home_branch_id:
        raise BusinessRuleViolation(f"Vehicle {vehicle.unit_no} does not have a home branch configured.")

    if service_category_id:
        from apps.maintenance.models.workshop import ServiceCategory
        cat = ServiceCategory.objects.filter(id=service_category_id).first()
        if not cat:
            raise NotFoundError(f"Service category {service_category_id} not found.")
        if not cat.is_active:
            raise BusinessRuleViolation(f"Service category '{cat.name}' is inactive and cannot be selected.")

    workshop = Workshop.objects.filter(id=workshop_id).first()
    if not workshop:
        raise NotFoundError(f"Workshop {workshop_id} not found.")

    if workshop.company_id != vehicle.company_id:
        raise BusinessRuleViolation(
            f"Workshop company {workshop.company_id} does not match vehicle company {vehicle.company_id}."
        )

    if workshop.status != "active":
        raise BusinessRuleViolation(f"Workshop {workshop.code} is not active.")

    if incident_id:
        incident = Incident.objects.filter(id=incident_id).first()
        if not incident:
            raise NotFoundError(f"Incident {incident_id} not found.")
        if incident.vehicle_id != vehicle.id:
            raise BusinessRuleViolation(
                f"Incident {incident_id} belongs to vehicle {incident.vehicle_id}, not vehicle {vehicle.id}."
            )
        if incident.company_id != vehicle.company_id:
            raise BusinessRuleViolation("Incident company does not match vehicle company.")
    elif maintenance_type == MaintenanceType.ACCIDENT_REPAIR:
        raise BusinessRuleViolation("Incident is required for accident_repair maintenance jobs.")

    if schedule_id:
        schedule = MaintenanceSchedule.objects.filter(id=schedule_id).first()
        if not schedule:
            raise NotFoundError(f"Maintenance schedule {schedule_id} not found.")
        if schedule.vehicle_id != vehicle.id:
            raise BusinessRuleViolation(
                f"Schedule {schedule_id} belongs to vehicle {schedule.vehicle_id}, not vehicle {vehicle.id}."
            )

    if odometer_km is not None:
        try:
            odo_val = Decimal(str(odometer_km))
        except Exception:
            raise BusinessRuleViolation("Invalid odometer reading.")
        if vehicle.current_odometer_km is not None and odo_val < vehicle.current_odometer_km:
            raise BusinessRuleViolation(
                f"Odometer reading ({odo_val} km) cannot be less than vehicle's current odometer ({vehicle.current_odometer_km} km)."
            )
        initial_odometer = odo_val
    else:
        initial_odometer = vehicle.current_odometer_km

    has_rule = has_applicable_rule(vehicle.company_id, "maintenance", Decimal(0))
    initial_status = (
        MaintenanceJobStatus.REQUESTED if has_rule else MaintenanceJobStatus.APPROVED
    )

    with transaction.atomic():
        job_card_no = get_next_number(
            company_id=vehicle.company_id,
            branch_id=vehicle.home_branch_id,
            document_type="job_card",
        )

        user_id = get_user_uuid(user)
        job = MaintenanceJob.objects.create(
            company=vehicle.company,
            branch=vehicle.home_branch,
            job_card_no=job_card_no,
            vehicle=vehicle,
            workshop=workshop,
            maintenance_type=maintenance_type,
            service_category_id=service_category_id,
            maintenance_schedule_id=schedule_id,
            incident_id=incident_id,
            problem=problem,
            status=initial_status,
            odometer_km=initial_odometer,
            created_by=user_id,
            updated_by=user_id,
        )

        if has_rule:
            submit_for_approval(
                company_id=vehicle.company_id,
                branch_id=vehicle.home_branch_id,
                document_type="maintenance",
                document_id=job.id,
                amount=Decimal(0),
                requested_by=user,
            )
        else:
            handle_missing_approval_rule(
                company_id=vehicle.company_id,
                branch_id=vehicle.home_branch_id,
                document_type="maintenance",
                document_id=job.id,
                amount=Decimal(0),
                requested_by=user,
            )

    return job


def start_maintenance(
    job_id: uuid.UUID,
    odometer_km: Decimal | None = None,
    user=None,
) -> MaintenanceJob:
    with transaction.atomic():
        job = MaintenanceJob.objects.select_for_update().filter(id=job_id).first()
        if not job:
            raise NotFoundError(f"Maintenance job {job_id} not found.")

        if job.status != MaintenanceJobStatus.APPROVED:
            raise BusinessRuleViolation(
                f"Maintenance job {job.job_card_no} cannot be started (status: {job.status}; required: approved)."
            )

        vehicle = Vehicle.objects.select_for_update().filter(id=job.vehicle_id).first()
        if not vehicle:
            raise NotFoundError(f"Vehicle {job.vehicle_id} not found.")

        # Check if vehicle has an open trip (as vehicle_id OR trailer_id)
        open_trip_statuses = [
            "created",
            "dispatched",
            "started",
            "in_transit",
            "arrived",
            "delivered",
        ]
        has_open_trip = Trip.objects.filter(
            models.Q(vehicle_id=vehicle.id) | models.Q(trailer_id=vehicle.id),
            status__in=open_trip_statuses,
        ).exists()

        if has_open_trip:
            if job.maintenance_type not in [
                MaintenanceType.BREAKDOWN_REPAIR,
                MaintenanceType.ACCIDENT_REPAIR,
            ]:
                raise BusinessRuleViolation(
                    f"Vehicle {vehicle.unit_no} has an open trip. Only breakdown_repair and accident_repair are permitted during an open trip."
                )
            # Vehicle status is unchanged
        else:
            # Check active dispatch
            has_active_dispatch = Dispatch.objects.filter(
                models.Q(vehicle_id=vehicle.id) | models.Q(trailer_id=vehicle.id),
                is_active=True,
            ).exclude(status="cancelled").exists()

            if has_active_dispatch:
                raise BusinessRuleViolation(
                    f"Vehicle {vehicle.unit_no} is on an active dispatch and cannot enter workshop."
                )

            vehicle.current_status = "in_workshop"
            vehicle.updated_by = get_user_uuid(user)
            vehicle.save(update_fields=["current_status", "updated_by", "updated_at"])

        final_odometer = (
            odometer_km
            if odometer_km is not None
            else (job.odometer_km if job.odometer_km is not None else vehicle.current_odometer_km)
        )

        if final_odometer is not None and vehicle.current_odometer_km is not None:
            if final_odometer < vehicle.current_odometer_km:
                raise BusinessRuleViolation(
                    f"Start odometer ({final_odometer} km) cannot be less than vehicle's "
                    f"current odometer ({vehicle.current_odometer_km} km)."
                )

        job.status = MaintenanceJobStatus.IN_PROGRESS
        job.start_at = timezone.now()
        job.odometer_km = final_odometer
        job.updated_by = get_user_uuid(user)
        job.save(update_fields=["status", "start_at", "odometer_km", "updated_by", "updated_at"])

    return job


def add_maintenance_labour(
    job_id: uuid.UUID,
    description: str,
    hours: Decimal,
    rate: Decimal | None = None,
    user=None,
) -> MaintenanceLabour:
    with transaction.atomic():
        job = MaintenanceJob.objects.select_for_update().filter(id=job_id).first()
        if not job:
            raise NotFoundError(f"Maintenance job {job_id} not found.")

        if job.status not in [MaintenanceJobStatus.APPROVED, MaintenanceJobStatus.IN_PROGRESS]:
            raise BusinessRuleViolation(
                f"Labour cannot be added to job {job.job_card_no} in status {job.status} (allowed: approved, in_progress)."
            )

        if rate is None:
            rate = job.workshop.labour_rate_per_hour or Decimal("0.00")

        if hours <= 0:
            raise BusinessRuleViolation("Hours must be greater than zero.")
        if rate < 0:
            raise BusinessRuleViolation("Rate cannot be negative.")

        user_id = get_user_uuid(user)
        labour = MaintenanceLabour.objects.create(
            maintenance_job=job,
            description=description,
            hours=hours,
            rate=rate,
            created_by=user_id,
            updated_by=user_id,
        )

        recalc_maintenance_costs(job.id)

    return labour


def add_external_service(
    job_id: uuid.UUID,
    vendor_id: uuid.UUID,
    description: str,
    amount: Decimal,
    vendor_invoice_ref: str | None = None,
    user=None,
) -> MaintenanceExternalService:
    with transaction.atomic():
        job = MaintenanceJob.objects.select_for_update().filter(id=job_id).first()
        if not job:
            raise NotFoundError(f"Maintenance job {job_id} not found.")

        if job.status not in [MaintenanceJobStatus.APPROVED, MaintenanceJobStatus.IN_PROGRESS]:
            raise BusinessRuleViolation(
                f"External service cannot be added to job {job.job_card_no} in status {job.status} (allowed: approved, in_progress)."
            )

        vendor = Vendor.objects.filter(id=vendor_id).first()
        if not vendor:
            raise NotFoundError(f"Vendor {vendor_id} not found.")

        if vendor.company_id != job.company_id:
            raise BusinessRuleViolation("Vendor company does not match job company.")

        if amount < 0:
            raise BusinessRuleViolation("Amount cannot be negative.")

        user_id = get_user_uuid(user)
        service = MaintenanceExternalService.objects.create(
            maintenance_job=job,
            vendor=vendor,
            description=description,
            amount=amount,
            vendor_invoice_ref=vendor_invoice_ref,
            created_by=user_id,
            updated_by=user_id,
        )

        recalc_maintenance_costs(job.id)

    return service


def recalc_maintenance_costs(job_id: uuid.UUID) -> None:
    job = MaintenanceJob.objects.filter(id=job_id).first()
    if not job:
        return

    labour_total = (
        MaintenanceLabour.objects.filter(maintenance_job_id=job_id).aggregate(
            total=Sum(models.F("hours") * models.F("rate"))
        )["total"]
        or Decimal("0.00")
    )

    ext_total = (
        MaintenanceExternalService.objects.filter(maintenance_job_id=job_id).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.00")
    )

    # parts cost = sum(issues) - sum(returns)
    issue_cost = (
        StockMovement.objects.filter(
            maintenance_job_id=job_id,
            movement_type=StockMovementType.ISSUE,
        ).aggregate(
            total=Sum(models.F("quantity") * models.F("unit_cost"))
        )["total"]
        or Decimal("0.00")
    )

    return_cost = (
        StockMovement.objects.filter(
            maintenance_job_id=job_id,
            movement_type=StockMovementType.RETURN,
        ).aggregate(
            total=Sum(models.F("quantity") * models.F("unit_cost"))
        )["total"]
        or Decimal("0.00")
    )

    parts_total = max(Decimal("0.00"), issue_cost - return_cost)

    job.labour_cost = round(labour_total, 2)
    job.external_services_cost = round(ext_total, 2)
    job.parts_cost = round(parts_total, 2)
    job.save(update_fields=["labour_cost", "external_services_cost", "parts_cost", "updated_at"])


def complete_maintenance(
    job_id: uuid.UUID,
    work_performed: str,
    odometer_km: Decimal | None = None,
    warranty_until: datetime.date | None = None,
    user=None,
) -> MaintenanceJob:
    with transaction.atomic():
        job = MaintenanceJob.objects.select_for_update().filter(id=job_id).first()
        if not job:
            raise NotFoundError(f"Maintenance job {job_id} not found.")

        if job.status != MaintenanceJobStatus.IN_PROGRESS:
            raise BusinessRuleViolation(
                f"Job {job.job_card_no} cannot be completed (status: {job.status}; required: in_progress)."
            )

        vehicle = Vehicle.objects.select_for_update().filter(id=job.vehicle_id).first()
        if not vehicle:
            raise NotFoundError(f"Vehicle {job.vehicle_id} not found.")

        recalc_maintenance_costs(job.id)

        final_km = (
            odometer_km
            if odometer_km is not None
            else (job.odometer_km if job.odometer_km is not None else vehicle.current_odometer_km)
        )

        if final_km is not None and vehicle.current_odometer_km is not None:
            if final_km < vehicle.current_odometer_km:
                raise BusinessRuleViolation(
                    f"Completion odometer ({final_km} km) cannot be less than vehicle's "
                    f"current odometer ({vehicle.current_odometer_km} km)."
                )

        job.status = MaintenanceJobStatus.COMPLETED
        job.end_at = timezone.now()
        job.work_performed = work_performed
        job.odometer_km = final_km
        if warranty_until:
            job.warranty_until = warranty_until
        job.updated_by = get_user_uuid(user)
        job.save(
            update_fields=[
                "status",
                "end_at",
                "work_performed",
                "odometer_km",
                "warranty_until",
                "updated_by",
                "updated_at",
            ]
        )

        # Vehicle returns to 'available' if 'in_workshop'
        if vehicle.current_status == "in_workshop":
            vehicle.current_status = "available"

        # Update vehicle odometer if higher
        if odometer_km is not None and odometer_km > vehicle.current_odometer_km:
            vehicle.current_odometer_km = odometer_km

        vehicle.updated_by = get_user_uuid(user)
        vehicle.save(update_fields=["current_status", "current_odometer_km", "updated_by", "updated_at"])

        # Update linked schedule and any schedule of matching plan & vehicle
        now_date = timezone.now().date()
        schedules_qs = MaintenanceSchedule.objects.filter(vehicle=vehicle)
        if job.maintenance_schedule_id:
            schedules_qs = schedules_qs.filter(
                models.Q(id=job.maintenance_schedule_id)
                | (
                    models.Q(maintenance_plan__service_category_id=job.service_category_id)
                    if job.service_category_id
                    else models.Q(pk__in=[])
                )
            )
        elif job.service_category_id:
            schedules_qs = schedules_qs.filter(
                maintenance_plan__service_category_id=job.service_category_id
            )
        else:
            schedules_qs = MaintenanceSchedule.objects.none()

        for sched in schedules_qs.select_related("maintenance_plan"):
            plan = sched.maintenance_plan
            next_date = (
                now_date + datetime.timedelta(days=plan.interval_days)
                if plan.interval_days
                else None
            )
            next_km = (
                final_km + plan.interval_km
                if plan.interval_km and final_km is not None
                else None
            )

            # Recompute schedule status
            if (next_date is not None and next_date < now_date) or (
                next_km is not None and final_km is not None and final_km >= next_km
            ):
                new_status = ScheduleStatus.OVERDUE
            else:
                new_status = ScheduleStatus.OK

            sched.last_done_date = now_date
            sched.last_done_km = final_km
            sched.next_due_date = next_date
            sched.next_due_km = next_km
            sched.status = new_status
            sched.updated_by = get_user_uuid(user)
            sched.save(
                update_fields=[
                    "last_done_date",
                    "last_done_km",
                    "next_due_date",
                    "next_due_km",
                    "status",
                    "updated_by",
                    "updated_at",
                ]
            )

        from core.events import publish

        j_id = job.id
        transaction.on_commit(lambda: publish("maintenance_completed", job_id=j_id))

    return job


def cancel_maintenance(job_id: uuid.UUID, user=None) -> MaintenanceJob:
    with transaction.atomic():
        job = MaintenanceJob.objects.select_for_update().filter(id=job_id).first()
        if not job:
            raise NotFoundError(f"Maintenance job {job_id} not found.")

        if job.status not in [MaintenanceJobStatus.REQUESTED, MaintenanceJobStatus.APPROVED]:
            raise BusinessRuleViolation(
                f"Job {job.job_card_no} cannot be cancelled (status: {job.status}; allowed: requested, approved)."
            )

        # Close pending approval request
        ApprovalRequest.objects.filter(
            document_type="maintenance",
            document_id=job.id,
            status="pending",
        ).update(
            status="rejected",
            closed_at=timezone.now(),
            updated_at=timezone.now(),
        )

        job.status = MaintenanceJobStatus.CANCELLED
        job.updated_by = get_user_uuid(user)
        job.save(update_fields=["status", "updated_by", "updated_at"])

    return job
