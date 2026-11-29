from django.db import models
from django.db.models import F
from django.db.models.functions import Round
from core.models import BaseModel
from apps.platform.models import Branch, Company
from apps.masterdata.models import Incident, Vehicle, Vendor
from .workshop import ServiceCategory, Workshop
from .plan import MaintenanceSchedule


class MaintenanceType(models.TextChoices):
    PREVENTIVE = "preventive", "Preventive"
    CORRECTIVE = "corrective", "Corrective"
    ACCIDENT_REPAIR = "accident_repair", "Accident Repair"
    BREAKDOWN_REPAIR = "breakdown_repair", "Breakdown Repair"


class MaintenanceJobStatus(models.TextChoices):
    REQUESTED = "requested", "Requested"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class MaintenanceJob(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="maintenance_jobs",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="maintenance_jobs",
    )
    job_card_no = models.CharField(max_length=100)
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="maintenance_jobs",
    )
    workshop = models.ForeignKey(
        Workshop,
        on_delete=models.RESTRICT,
        db_column="workshop_id",
        related_name="maintenance_jobs",
    )
    maintenance_type = models.CharField(
        max_length=30,
        choices=MaintenanceType.choices,
    )
    service_category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="service_category_id",
        related_name="maintenance_jobs",
    )
    maintenance_schedule = models.ForeignKey(
        MaintenanceSchedule,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="maintenance_schedule_id",
        related_name="maintenance_jobs",
    )
    incident = models.ForeignKey(
        Incident,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="incident_id",
        related_name="maintenance_jobs",
    )
    problem = models.TextField()
    diagnosis = models.TextField(null=True, blank=True)
    work_performed = models.TextField(null=True, blank=True)
    odometer_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    labour_cost = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
    )
    parts_cost = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
    )
    external_services_cost = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
    )
    total_cost = models.GeneratedField(
        expression=F("labour_cost") + F("parts_cost") + F("external_services_cost"),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    warranty_until = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=MaintenanceJobStatus.choices,
        default=MaintenanceJobStatus.REQUESTED,
    )

    class Meta:
        db_table = "maintenance_jobs"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "job_card_no"],
                name="uq_maintenance_jobs_company_card",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(end_at__isnull=True)
                    | models.Q(start_at__isnull=True)
                    | models.Q(end_at__gte=models.F("start_at"))
                ),
                name="chk_maintenance_jobs_dates",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(maintenance_type="accident_repair")
                    | models.Q(incident__isnull=False)
                ),
                name="chk_maintenance_jobs_accident",
            ),
            models.CheckConstraint(
                condition=models.Q(odometer_km__isnull=True) | models.Q(odometer_km__gte=0),
                name="chk_maintenance_jobs_odometer",
            ),
            models.CheckConstraint(
                condition=models.Q(labour_cost__gte=0),
                name="chk_maintenance_jobs_labour_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(parts_cost__gte=0),
                name="chk_maintenance_jobs_parts_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(external_services_cost__gte=0),
                name="chk_maintenance_jobs_ext_cost",
            ),
        ]

    def __str__(self):
        return f"{self.job_card_no} - {self.vehicle.unit_no} ({self.status})"


class MaintenanceLabour(BaseModel):
    maintenance_job = models.ForeignKey(
        MaintenanceJob,
        on_delete=models.RESTRICT,
        db_column="maintenance_job_id",
        related_name="labour_entries",
    )
    description = models.TextField()
    hours = models.DecimalField(max_digits=8, decimal_places=2)
    rate = models.DecimalField(max_digits=18, decimal_places=2)
    amount = models.GeneratedField(
        expression=Round(F("hours") * F("rate"), 2),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )

    class Meta:
        db_table = "maintenance_labour"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(hours__gt=0),
                name="chk_maintenance_labour_hours",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0),
                name="chk_maintenance_labour_rate",
            ),
        ]

    def __str__(self):
        return f"Labour {self.id} for Job {self.maintenance_job.job_card_no}"


class MaintenanceExternalService(BaseModel):
    maintenance_job = models.ForeignKey(
        MaintenanceJob,
        on_delete=models.RESTRICT,
        db_column="maintenance_job_id",
        related_name="external_services",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        db_column="vendor_id",
        related_name="maintenance_services",
    )
    description = models.TextField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    vendor_invoice_ref = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        db_table = "maintenance_external_services"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="chk_maintenance_ext_amount",
            ),
        ]

    def __str__(self):
        return f"Ext Service {self.id} for Job {self.maintenance_job.job_card_no}"
