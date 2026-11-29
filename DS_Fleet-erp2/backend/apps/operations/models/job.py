from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import BaseModel, SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.masterdata.models import Contract, Customer, Location, RateCardLine, Route
from .requisition import RRR, RRRLine


class JobStatus(models.TextChoices):
    NEW = "new", "New"
    READY = "ready", "Ready"
    ASSIGNED = "assigned", "Assigned"
    DISPATCHED = "dispatched", "Dispatched"
    IN_TRANSIT = "in_transit", "In Transit"
    DELIVERED = "delivered", "Delivered"
    TRIP_CLOSED = "trip_closed", "Trip Closed"
    INVOICED = "invoiced", "Invoiced"


class ChargeType(models.TextChoices):
    FREIGHT = "freight", "Freight"
    PARKING = "parking", "Parking"
    RENTAL = "rental", "Rental"
    OTHER = "other", "Other"


class ChargeSource(models.TextChoices):
    RATE_CARD = "rate_card", "Rate Card"
    MANUAL = "manual", "Manual"


class CommunicationChannel(models.TextChoices):
    CALL = "call", "Call"
    SMS = "sms", "SMS"
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    NOTE = "note", "Note"


class CommunicationParty(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    DRIVER = "driver", "Driver"
    INTERNAL = "internal", "Internal"


class Job(SoftDeleteModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="jobs",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="jobs",
    )
    job_no = models.CharField(max_length=50)
    rrr = models.ForeignKey(
        RRR,
        on_delete=models.RESTRICT,
        db_column="rrr_id",
        related_name="jobs",
    )
    rrr_line = models.ForeignKey(
        RRRLine,
        on_delete=models.RESTRICT,
        db_column="rrr_line_id",
        related_name="jobs",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="jobs",
    )
    contract = models.ForeignKey(
        Contract,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="contract_id",
        related_name="jobs",
    )
    route = models.ForeignKey(
        Route,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="route_id",
        related_name="jobs",
    )
    pickup_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        db_column="pickup_location_id",
        related_name="job_pickups",
    )
    delivery_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        db_column="delivery_location_id",
        related_name="job_deliveries",
    )
    scheduled_pickup_at = models.DateTimeField(null=True, blank=True)
    scheduled_delivery_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=JobStatus.choices,
        default=JobStatus.NEW,
    )

    class Meta:
        db_table = "jobs"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "job_no"],
                name="uq_jobs_company_no",
            ),
        ]

    def __str__(self):
        return f"Job {self.job_no} ({self.status})"


class JobCharge(BaseModel):
    job = models.ForeignKey(
        Job,
        on_delete=models.RESTRICT,
        db_column="job_id",
        related_name="charges",
    )
    rate_card_line = models.ForeignKey(
        RateCardLine,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="rate_card_line_id",
        related_name="job_charges",
    )
    charge_type = models.CharField(
        max_length=20,
        choices=ChargeType.choices,
        default=ChargeType.FREIGHT,
    )
    description = models.TextField(null=True, blank=True)
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("1.00"),
    )
    rate = models.DecimalField(max_digits=18, decimal_places=2)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    source = models.CharField(
        max_length=20,
        choices=ChargeSource.choices,
        default=ChargeSource.RATE_CARD,
    )

    class Meta:
        db_table = "job_charges"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="chk_job_charges_quantity",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0),
                name="chk_job_charges_rate",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.quantity is not None and self.rate is not None:
            self.amount = round(self.quantity * self.rate, 2)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.job.job_no} Charge: {self.charge_type} ({self.amount})"


class JobCommunication(BaseModel):
    job = models.ForeignKey(
        Job,
        on_delete=models.RESTRICT,
        db_column="job_id",
        related_name="communications",
    )
    channel = models.CharField(
        max_length=20,
        choices=CommunicationChannel.choices,
    )
    party = models.CharField(
        max_length=20,
        choices=CommunicationParty.choices,
    )
    summary = models.TextField()
    occurred_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="recorded_by",
        related_name="recorded_job_communications",
    )

    class Meta:
        db_table = "job_communications"

    def __str__(self):
        return f"{self.job.job_no} {self.channel} with {self.party}"
