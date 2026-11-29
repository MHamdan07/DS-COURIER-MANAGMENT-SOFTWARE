from django.db import models
from core.models import BaseModel
from apps.platform.models import Company
from apps.masterdata.models import Vehicle, VehicleType
from .workshop import ServiceCategory


class PlanStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class ScheduleStatus(models.TextChoices):
    OK = "ok", "OK"
    DUE = "due", "Due"
    OVERDUE = "overdue", "Overdue"


class MaintenancePlan(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="maintenance_plans",
    )
    name = models.CharField(max_length=255)
    service_category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.RESTRICT,
        db_column="service_category_id",
        related_name="maintenance_plans",
    )
    vehicle_type = models.ForeignKey(
        VehicleType,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_type_id",
        related_name="maintenance_plans",
    )
    interval_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    interval_days = models.IntegerField(null=True, blank=True)
    interval_usage_hours = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )
    reminder_before_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    reminder_before_days = models.IntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=PlanStatus.choices,
        default=PlanStatus.ACTIVE,
    )

    class Meta:
        db_table = "maintenance_plans"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(interval_km__isnull=False)
                    | models.Q(interval_days__isnull=False)
                    | models.Q(interval_usage_hours__isnull=False)
                ),
                name="chk_maintenance_plans_interval",
            ),
            models.CheckConstraint(
                condition=models.Q(interval_km__isnull=True) | models.Q(interval_km__gt=0),
                name="chk_maintenance_plans_interval_km",
            ),
            models.CheckConstraint(
                condition=models.Q(interval_days__isnull=True) | models.Q(interval_days__gt=0),
                name="chk_maintenance_plans_interval_days",
            ),
            models.CheckConstraint(
                condition=models.Q(interval_usage_hours__isnull=True) | models.Q(interval_usage_hours__gt=0),
                name="chk_maintenance_plans_interval_hours",
            ),
            models.CheckConstraint(
                condition=models.Q(reminder_before_km__isnull=True) | models.Q(reminder_before_km__gte=0),
                name="chk_maintenance_plans_reminder_km",
            ),
            models.CheckConstraint(
                condition=models.Q(reminder_before_days__isnull=True) | models.Q(reminder_before_days__gte=0),
                name="chk_maintenance_plans_reminder_days",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.service_category.name})"


class MaintenanceSchedule(BaseModel):
    maintenance_plan = models.ForeignKey(
        MaintenancePlan,
        on_delete=models.RESTRICT,
        db_column="maintenance_plan_id",
        related_name="schedules",
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="maintenance_schedules",
    )
    last_done_date = models.DateField(null=True, blank=True)
    last_done_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    next_due_date = models.DateField(null=True, blank=True)
    next_due_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=ScheduleStatus.choices,
        default=ScheduleStatus.OK,
    )

    class Meta:
        db_table = "maintenance_schedules"
        constraints = [
            models.UniqueConstraint(
                fields=["maintenance_plan", "vehicle"],
                name="uq_maintenance_schedules_plan_vehicle",
            ),
            models.CheckConstraint(
                condition=models.Q(last_done_km__isnull=True) | models.Q(last_done_km__gte=0),
                name="chk_maintenance_schedules_last_km",
            ),
            models.CheckConstraint(
                condition=models.Q(next_due_km__isnull=True) | models.Q(next_due_km__gte=0),
                name="chk_maintenance_schedules_next_km",
            ),
        ]

    def __str__(self):
        return f"{self.maintenance_plan.name} - {self.vehicle.unit_no} [{self.status}]"
