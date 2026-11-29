from zoneinfo import ZoneInfo
from django.db import models
from django.utils import timezone
from core.models import BaseModel, SoftDeleteModel
from apps.platform.models import Branch, Company
from apps.masterdata.models import Contract, Customer, Location, Route, VehicleType


def get_current_date():
    return timezone.now().astimezone(ZoneInfo("Asia/Karachi")).date()


# Backwards compatibility alias for existing migrations referencing get_dubai_date
get_dubai_date = get_current_date


class RRRPriority(models.TextChoices):
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"
    URGENT = "urgent", "Urgent"


class RRRStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    ASSIGNED = "assigned", "Assigned"
    JOB_CREATED = "job_created", "Job Created"
    DISPATCHED = "dispatched", "Dispatched"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class RRR(SoftDeleteModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="rrrs",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="rrrs",
    )
    rrr_no = models.CharField(max_length=50)
    request_date = models.DateField(default=get_current_date)
    customer = models.ForeignKey(
        Customer,
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="rrrs",
    )
    requesting_department = models.CharField(max_length=100, null=True, blank=True)
    pickup_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        db_column="pickup_location_id",
        related_name="rrr_pickups",
    )
    destination_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        db_column="destination_location_id",
        related_name="rrr_destinations",
    )
    route = models.ForeignKey(
        Route,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="route_id",
        related_name="rrrs",
    )
    loading_information = models.TextField(null=True, blank=True)
    unloading_information = models.TextField(null=True, blank=True)
    required_at = models.DateTimeField()
    required_delivery_at = models.DateTimeField(null=True, blank=True)
    priority = models.CharField(
        max_length=20,
        choices=RRRPriority.choices,
        default=RRRPriority.NORMAL,
    )
    special_instructions = models.TextField(null=True, blank=True)
    contract = models.ForeignKey(
        Contract,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="contract_id",
        related_name="rrrs",
    )
    customer_reference = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=RRRStatus.choices,
        default=RRRStatus.DRAFT,
    )

    class Meta:
        db_table = "rrrs"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "rrr_no"],
                name="uq_rrrs_company_no",
            ),
            models.CheckConstraint(
                condition=~models.Q(pickup_location=models.F("destination_location")),
                name="chk_rrrs_diff_locations",
            ),
            models.CheckConstraint(
                condition=models.Q(required_delivery_at__isnull=True)
                | models.Q(required_delivery_at__gte=models.F("required_at")),
                name="chk_rrrs_delivery_at",
            ),
        ]

    def __str__(self):
        return f"RRR {self.rrr_no} - {self.customer.name}"


class RRRLine(BaseModel):
    rrr = models.ForeignKey(
        RRR,
        on_delete=models.RESTRICT,
        db_column="rrr_id",
        related_name="lines",
    )
    vehicle_type = models.ForeignKey(
        VehicleType,
        on_delete=models.RESTRICT,
        db_column="vehicle_type_id",
        related_name="rrr_lines",
    )
    quantity = models.IntegerField(default=1)
    driver_required = models.BooleanField(default=True)

    class Meta:
        db_table = "rrr_lines"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="chk_rrr_lines_quantity",
            ),
        ]

    def __str__(self):
        return f"{self.rrr.rrr_no} Line: {self.quantity} x {self.vehicle_type.name}"
