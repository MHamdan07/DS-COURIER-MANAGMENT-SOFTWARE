import datetime
import uuid
from django.utils import timezone
from apps.platform.services.notification_service import notify_role
from apps.masterdata.models import Vehicle
from apps.maintenance.models import (
    MaintenancePlan,
    MaintenanceSchedule,
    PlanStatus,
    ScheduleStatus,
)


def generate_maintenance_schedules(company_id: uuid.UUID) -> int:
    plans = MaintenancePlan.objects.filter(company_id=company_id, status=PlanStatus.ACTIVE)
    now_date = timezone.now().date()
    created_count = 0

    for plan in plans:
        vehicles_qs = Vehicle.objects.filter(company_id=company_id, deleted_at__isnull=True)
        if plan.vehicle_type_id:
            vehicles_qs = vehicles_qs.filter(vehicle_type_id=plan.vehicle_type_id)

        for vehicle in vehicles_qs:
            exists = MaintenanceSchedule.objects.filter(
                maintenance_plan=plan,
                vehicle=vehicle,
            ).exists()
            if not exists:
                next_date = (
                    now_date + datetime.timedelta(days=plan.interval_days)
                    if plan.interval_days
                    else None
                )
                next_km = (
                    vehicle.current_odometer_km + plan.interval_km
                    if plan.interval_km and vehicle.current_odometer_km is not None
                    else None
                )
                MaintenanceSchedule.objects.create(
                    maintenance_plan=plan,
                    vehicle=vehicle,
                    next_due_date=next_date,
                    next_due_km=next_km,
                    status=ScheduleStatus.OK,
                )
                created_count += 1

    return created_count


def refresh_maintenance_schedules(company_id: uuid.UUID) -> int:
    schedules = (
        MaintenanceSchedule.objects.filter(
            maintenance_plan__company_id=company_id,
            vehicle__deleted_at__isnull=True,
        )
        .select_related("maintenance_plan", "vehicle")
    )

    now_date = timezone.now().date()
    updated_count = 0

    for sched in schedules:
        plan = sched.maintenance_plan
        vehicle = sched.vehicle
        old_status = sched.status

        # 1. Check overdue
        is_overdue = False
        if sched.next_due_date and sched.next_due_date < now_date:
            is_overdue = True
        elif sched.next_due_km and vehicle.current_odometer_km is not None and vehicle.current_odometer_km >= sched.next_due_km:
            is_overdue = True

        if is_overdue:
            new_status = ScheduleStatus.OVERDUE
        else:
            # 2. Check due
            is_due = False
            if sched.next_due_date and plan.reminder_before_days is not None:
                threshold_date = now_date + datetime.timedelta(days=plan.reminder_before_days)
                if sched.next_due_date <= threshold_date:
                    is_due = True
            if sched.next_due_km and plan.reminder_before_km is not None and vehicle.current_odometer_km is not None:
                threshold_km = sched.next_due_km - plan.reminder_before_km
                if vehicle.current_odometer_km >= threshold_km:
                    is_due = True

            if is_due:
                new_status = ScheduleStatus.DUE
            else:
                new_status = ScheduleStatus.OK

        if new_status != old_status:
            sched.status = new_status
            sched.save(update_fields=["status", "updated_at"])

            if new_status == ScheduleStatus.DUE:
                notify_role(
                    alert_type_code="maintenance_due",
                    company_id=company_id,
                    branch_id=vehicle.home_branch_id,
                    title=f"Maintenance Due: {vehicle.unit_no}",
                    message=f"Maintenance is due for vehicle {vehicle.unit_no} under plan '{plan.name}'.",
                    entity_type="maintenance_schedules",
                    entity_id=sched.id,
                )
            elif new_status == ScheduleStatus.OVERDUE:
                notify_role(
                    alert_type_code="vehicle_maintenance_overdue",
                    company_id=company_id,
                    branch_id=vehicle.home_branch_id,
                    title=f"Maintenance Overdue: {vehicle.unit_no}",
                    message=f"Maintenance is overdue for vehicle {vehicle.unit_no}!",
                    entity_type="maintenance_schedules",
                    entity_id=sched.id,
                )

            updated_count += 1

    return updated_count
