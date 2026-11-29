from django.db import models
from django.utils import timezone
from core.models import BaseModel
from apps.platform.models import Branch, Company, User
from apps.masterdata.models import Driver, Vehicle
from .job import Job
from .trip import Trip


class ExceptionType(models.TextChoices):
    # Operations
    DELAY = "delay", "Delay"
    MISSING_INFORMATION = "missing_information", "Missing Information"
    MISSING_RATE = "missing_rate", "Missing Rate"
    KM_MISMATCH = "km_mismatch", "KM Mismatch"
    # Tracking
    STATIONARY_AFTER_START = "stationary_after_start", "Stationary After Start"
    ROUTE_DEVIATION = "route_deviation", "Route Deviation"
    NOT_AT_PICKUP = "not_at_pickup", "Not At Pickup"
    EXCESSIVE_IDLING = "excessive_idling", "Excessive Idling"
    TRACKER_OFFLINE = "tracker_offline", "Tracker Offline"
    NO_MOVEMENT = "no_movement", "No Movement"
    # Fuel
    FUEL_ANOMALY = "fuel_anomaly", "Fuel Anomaly"
    FUEL_ODOMETER_REGRESSION = "fuel_odometer_regression", "Fuel Odometer Regression"
    FUEL_EFFICIENCY_DEVIATION = "fuel_efficiency_deviation", "Fuel Efficiency Deviation"
    FUEL_DUPLICATE = "fuel_duplicate", "Fuel Duplicate"
    FUEL_SENSOR_MISMATCH = "fuel_sensor_mismatch", "Fuel Sensor Mismatch"
    FUEL_DRAIN = "fuel_drain", "Fuel Drain"
    # Expense
    EXPENSE_CONTROL = "expense_control", "Expense Control"
    EXPENSE_ABOVE_LIMIT = "expense_above_limit", "Expense Above Limit"
    EXPENSE_MISSING_RECEIPT = "expense_missing_receipt", "Expense Missing Receipt"
    EXPENSE_DUPLICATE_RECEIPT = "expense_duplicate_receipt", "Expense Duplicate Receipt"
    EXPENSE_UNUSUAL_AMOUNT = "expense_unusual_amount", "Expense Unusual Amount"
    EXPENSE_UNAPPROVED_CATEGORY = "expense_unapproved_category", "Expense Unapproved Category"
    EXPENSE_CLOSED_TRIP = "expense_closed_trip", "Expense Closed Trip"
    EXPENSE_UNAVAILABLE_VEHICLE = "expense_unavailable_vehicle", "Expense Unavailable Vehicle"
    # Governance & Controls
    NO_APPROVAL_RULE = "no_approval_rule", "No Approval Rule"


class ExceptionSourceModule(models.TextChoices):
    OPERATIONS = "operations", "Operations"
    TRACKING = "tracking", "Tracking"
    FUEL = "fuel", "Fuel"
    EXPENSE = "expense", "Expense"
    BILLING = "billing", "Billing"
    MAINTENANCE = "maintenance", "Maintenance"


class ExceptionStatus(models.TextChoices):
    OPEN = "open", "Open"
    RESOLVED = "resolved", "Resolved"


class ExceptionDetectedBy(models.TextChoices):
    SYSTEM = "system", "System"
    USER = "user", "User"


class OperationException(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="exceptions",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="exceptions",
    )
    exception_type = models.CharField(
        max_length=50,
        choices=ExceptionType.choices,
    )
    source_module = models.CharField(
        max_length=20,
        choices=ExceptionSourceModule.choices,
        default=ExceptionSourceModule.OPERATIONS,
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_id",
        related_name="exceptions",
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="driver_id",
        related_name="exceptions",
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="job_id",
        related_name="exceptions",
    )
    trip = models.ForeignKey(
        Trip,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trip_id",
        related_name="exceptions",
    )
    source_entity_type = models.CharField(max_length=50, null=True, blank=True)
    source_entity_id = models.UUIDField(null=True, blank=True)
    detected_by = models.CharField(
        max_length=20,
        choices=ExceptionDetectedBy.choices,
        default=ExceptionDetectedBy.SYSTEM,
    )
    detected_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(
        max_length=20,
        choices=ExceptionStatus.choices,
        default=ExceptionStatus.OPEN,
    )
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="resolved_by",
        related_name="resolved_exceptions",
    )
    resolution_note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "exceptions"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(vehicle__isnull=False)
                | models.Q(job__isnull=False)
                | models.Q(trip__isnull=False)
                | models.Q(source_entity_id__isnull=False),
                name="chk_exceptions_entity",
            ),
            models.UniqueConstraint(
                fields=["company", "exception_type", "vehicle", "job", "trip", "source_entity_id"],
                condition=models.Q(status="open"),
                nulls_distinct=False,
                name="uq_exceptions_open",
            ),
        ]

    def __str__(self):
        return f"Exception {self.id} ({self.exception_type}) - {self.status}"
