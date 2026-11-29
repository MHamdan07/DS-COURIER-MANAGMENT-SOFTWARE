from django.db import models
from django.db.models import Q
from django.utils import timezone
from core.models import BaseModel


class CategoryStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class PolicyAppliesTo(models.TextChoices):
    TRIP = "trip", "Trip"
    DRIVER = "driver", "Driver"
    VEHICLE = "vehicle", "Vehicle"


class PolicyLimitBasis(models.TextChoices):
    PER_TRANSACTION = "per_transaction", "Per Transaction"
    PER_DAY = "per_day", "Per Day"
    PER_TRIP = "per_trip", "Per Trip"


class AdvanceStatus(models.TextChoices):
    OPEN = "open", "Open"
    SETTLED = "settled", "Settled"


class ExpenseStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    RECONCILED = "reconciled", "Reconciled"


class IncentiveStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class AllocationSourceType(models.TextChoices):
    EXPENSE = "expense", "Expense"
    OVERHEAD = "overhead", "Overhead"


class AllocationBasis(models.TextChoices):
    KM = "km", "KM"
    TRIPS = "trips", "Trips"
    FIXED = "fixed", "Fixed"


class PLBucket(models.TextChoices):
    FUEL = "fuel", "Fuel"
    TOLLS = "tolls", "Tolls"
    DRIVER = "driver", "Driver"
    MAINTENANCE = "maintenance", "Maintenance"
    TYRES = "tyres", "Tyres"
    OTHER = "other", "Other"


class ExpenseCategory(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="expense_categories",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=150)
    requires_receipt = models.BooleanField(default=True)
    is_approved_category = models.BooleanField(default=True)
    pl_bucket = models.CharField(
        max_length=20,
        choices=PLBucket.choices,
        default=PLBucket.OTHER,
        help_text="Vehicle P&L cost bucket",
    )
    status = models.CharField(
        max_length=20,
        choices=CategoryStatus.choices,
        default=CategoryStatus.ACTIVE,
    )

    def save(self, *args, **kwargs):
        if not self.pl_bucket or self.pl_bucket == PLBucket.OTHER:
            c = (self.code or "").lower()
            if c == "tolls":
                self.pl_bucket = PLBucket.TOLLS
            elif c == "tyres":
                self.pl_bucket = PLBucket.TYRES
            elif c == "repairs":
                self.pl_bucket = PLBucket.MAINTENANCE
            elif c in ("driver", "meals"):
                self.pl_bucket = PLBucket.DRIVER
            elif c == "fuel":
                self.pl_bucket = PLBucket.FUEL
        super().save(*args, **kwargs)

    class Meta:
        db_table = "expense_categories"
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code"],
                name="uq_expense_categories_company_code",
            ),
            models.CheckConstraint(
                check=Q(status__in=["active", "inactive"]),
                name="chk_expense_categories_status",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_exp_cat_company"),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class ExpensePolicy(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="expense_policies",
    )
    expense_category = models.ForeignKey(
        ExpenseCategory,
        on_delete=models.RESTRICT,
        db_column="expense_category_id",
        related_name="policies",
    )
    applies_to = models.CharField(
        max_length=20,
        choices=PolicyAppliesTo.choices,
    )
    limit_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    limit_basis = models.CharField(
        max_length=20,
        choices=PolicyLimitBasis.choices,
        default=PolicyLimitBasis.PER_TRANSACTION,
    )
    unusual_amount_threshold = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=CategoryStatus.choices,
        default=CategoryStatus.ACTIVE,
    )

    class Meta:
        db_table = "expense_policies"
        constraints = [
            models.CheckConstraint(
                check=Q(limit_amount__isnull=False) | Q(unusual_amount_threshold__isnull=False),
                name="chk_expense_policies_threshold",
            ),
            models.CheckConstraint(
                check=Q(limit_amount__isnull=True) | Q(limit_amount__gt=0),
                name="chk_expense_policies_limit_amount",
            ),
            models.CheckConstraint(
                check=Q(unusual_amount_threshold__isnull=True) | Q(unusual_amount_threshold__gt=0),
                name="chk_expense_policies_unusual_amount",
            ),
            models.CheckConstraint(
                check=Q(applies_to__in=["trip", "driver", "vehicle"]),
                name="chk_expense_policies_applies_to",
            ),
            models.CheckConstraint(
                check=Q(limit_basis__in=["per_transaction", "per_day", "per_trip"]),
                name="chk_expense_policies_limit_basis",
            ),
            models.CheckConstraint(
                check=Q(status__in=["active", "inactive"]),
                name="chk_expense_policies_status",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_exp_policy_company"),
            models.Index(fields=["expense_category"], name="idx_exp_policy_category"),
        ]

    def __str__(self):
        return f"Policy {self.expense_category.code} ({self.applies_to})"


class DriverAdvance(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="driver_advances",
    )
    advance_no = models.CharField(max_length=100)
    driver = models.ForeignKey(
        "masterdata.Driver",
        on_delete=models.RESTRICT,
        db_column="driver_id",
        related_name="advances",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        db_column="trip_id",
        null=True,
        blank=True,
        related_name="driver_advances",
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        db_column="issued_by",
        null=True,
        blank=True,
        related_name="issued_advances",
    )
    settled_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
    )
    status = models.CharField(
        max_length=20,
        choices=AdvanceStatus.choices,
        default=AdvanceStatus.OPEN,
    )

    class Meta:
        db_table = "driver_advances"
        ordering = ["-issued_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "advance_no"],
                name="uq_driver_advances_company_no",
            ),
            models.CheckConstraint(
                check=Q(amount__gt=0),
                name="chk_driver_advances_amount",
            ),
            models.CheckConstraint(
                check=Q(settled_amount__gte=0),
                name="chk_driver_advances_settled_amount",
            ),
            models.CheckConstraint(
                check=Q(status__in=["open", "settled"]),
                name="chk_driver_advances_status",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_adv_company"),
            models.Index(fields=["driver"], name="idx_adv_driver"),
            models.Index(fields=["trip"], name="idx_adv_trip"),
            models.Index(fields=["status"], name="idx_adv_status"),
        ]

    def __str__(self):
        return f"{self.advance_no} - {self.driver_id} ({self.amount})"


class Expense(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="expenses",
    )
    branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="expenses",
    )
    expense_no = models.CharField(max_length=100)
    expense_date = models.DateField()
    expense_category = models.ForeignKey(
        ExpenseCategory,
        on_delete=models.RESTRICT,
        db_column="expense_category_id",
        related_name="expenses",
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        db_column="trip_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    job = models.ForeignKey(
        "operations.Job",
        on_delete=models.RESTRICT,
        db_column="job_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    driver = models.ForeignKey(
        "masterdata.Driver",
        on_delete=models.RESTRICT,
        db_column="driver_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    vendor = models.ForeignKey(
        "masterdata.Vendor",
        on_delete=models.RESTRICT,
        db_column="vendor_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    cost_centre = models.ForeignKey(
        "platform.CostCentre",
        on_delete=models.RESTRICT,
        db_column="cost_centre_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    driver_advance = models.ForeignKey(
        DriverAdvance,
        on_delete=models.RESTRICT,
        db_column="driver_advance_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    description = models.TextField(null=True, blank=True)
    receipt_no = models.CharField(max_length=100, null=True, blank=True)
    receipt_document = models.ForeignKey(
        "masterdata.Document",
        on_delete=models.RESTRICT,
        db_column="receipt_document_id",
        null=True,
        blank=True,
        related_name="expenses",
    )
    status = models.CharField(
        max_length=20,
        choices=ExpenseStatus.choices,
        default=ExpenseStatus.DRAFT,
    )
    reconciled_at = models.DateTimeField(null=True, blank=True)
    reconciled_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        db_column="reconciled_by",
        null=True,
        blank=True,
        related_name="reconciled_expenses",
    )

    class Meta:
        db_table = "expenses"
        ordering = ["-expense_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "expense_no"],
                name="uq_expenses_company_no",
            ),
            models.CheckConstraint(
                check=Q(amount__gt=0),
                name="chk_expenses_amount",
            ),
            models.CheckConstraint(
                check=Q(status__in=["draft", "submitted", "approved", "rejected", "reconciled"]),
                name="chk_expenses_status",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_expenses_company"),
            models.Index(fields=["branch"], name="idx_expenses_branch"),
            models.Index(fields=["expense_category"], name="idx_expenses_category"),
            models.Index(fields=["trip"], name="idx_expenses_trip"),
            models.Index(fields=["job"], name="idx_expenses_job"),
            models.Index(fields=["driver"], name="idx_expenses_driver"),
            models.Index(fields=["vehicle"], name="idx_expenses_vehicle"),
            models.Index(fields=["status"], name="idx_expenses_status"),
            models.Index(fields=["company", "receipt_no"], name="idx_expenses_co_receipt"),
        ]

    def __str__(self):
        return f"{self.expense_no} - {self.amount}"

    @property
    def is_date_outside_trip_window(self) -> bool:
        """
        Evaluates whether expense_date is outside the trip's operating window (#46).
        Uses actual start/end dates when available; falls back to planned dates.
        """
        if not self.trip_id:
            return False

        trip = self.trip
        if not trip:
            return False

        # Start date: use actual if present, else planned
        start_date = None
        if trip.start_at:
            start_date = trip.start_at.date() if hasattr(trip.start_at, "date") else trip.start_at
        else:
            dispatch = getattr(trip, "dispatch", None)
            if dispatch and dispatch.planned_departure_at:
                start_date = dispatch.planned_departure_at.date() if hasattr(dispatch.planned_departure_at, "date") else dispatch.planned_departure_at
            elif trip.job_id:
                job = trip.job
                if job and job.scheduled_pickup_at:
                    start_date = job.scheduled_pickup_at.date() if hasattr(job.scheduled_pickup_at, "date") else job.scheduled_pickup_at
                elif job and getattr(job, "rrr", None) and job.rrr.required_at:
                    start_date = job.rrr.required_at.date() if hasattr(job.rrr.required_at, "date") else job.rrr.required_at

        # End date: use actual if present, else planned
        end_date = None
        if trip.end_at:
            end_date = trip.end_at.date() if hasattr(trip.end_at, "date") else trip.end_at
        elif trip.delivered_at:
            end_date = trip.delivered_at.date() if hasattr(trip.delivered_at, "date") else trip.delivered_at
        elif trip.arrived_at:
            end_date = trip.arrived_at.date() if hasattr(trip.arrived_at, "date") else trip.arrived_at
        else:
            dispatch = getattr(trip, "dispatch", None)
            if dispatch and dispatch.eta_at:
                end_date = dispatch.eta_at.date() if hasattr(dispatch.eta_at, "date") else dispatch.eta_at
            elif trip.job_id:
                job = trip.job
                if job and job.scheduled_delivery_at:
                    end_date = job.scheduled_delivery_at.date() if hasattr(job.scheduled_delivery_at, "date") else job.scheduled_delivery_at
                elif job and getattr(job, "rrr", None) and job.rrr.required_delivery_at:
                    end_date = job.rrr.required_delivery_at.date() if hasattr(job.rrr.required_delivery_at, "date") else job.rrr.required_delivery_at

        exp_date = self.expense_date
        if hasattr(exp_date, "date"):
            exp_date = exp_date.date()

        if start_date and exp_date < start_date:
            return True
        if end_date and exp_date > end_date:
            return True
        return False


class Incentive(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="incentives",
    )
    driver = models.ForeignKey(
        "masterdata.Driver",
        on_delete=models.RESTRICT,
        db_column="driver_id",
        related_name="incentives",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        db_column="trip_id",
        null=True,
        blank=True,
        related_name="incentives",
    )
    incentive_date = models.DateField(default=timezone.now)
    incentive_type = models.CharField(max_length=50)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=IncentiveStatus.choices,
        default=IncentiveStatus.DRAFT,
    )

    class Meta:
        db_table = "incentives"
        ordering = ["-incentive_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                check=Q(amount__gt=0),
                name="chk_incentives_amount",
            ),
            models.CheckConstraint(
                check=Q(status__in=["draft", "submitted", "approved", "rejected"]),
                name="chk_incentives_status",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_incentives_company"),
            models.Index(fields=["driver"], name="idx_incentives_driver"),
            models.Index(fields=["trip"], name="idx_incentives_trip"),
            models.Index(fields=["status"], name="idx_incentives_status"),
        ]

    def __str__(self):
        return f"Incentive {self.driver_id} - {self.amount}"


class CostAllocation(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="cost_allocations",
    )
    financial_period = models.ForeignKey(
        "platform.FinancialPeriod",
        on_delete=models.RESTRICT,
        db_column="financial_period_id",
        related_name="cost_allocations",
    )
    source_type = models.CharField(
        max_length=20,
        choices=AllocationSourceType.choices,
    )
    source = models.ForeignKey(
        Expense,
        on_delete=models.RESTRICT,
        db_column="source_id",
        null=True,
        blank=True,
        related_name="cost_allocations",
    )
    cost_centre = models.ForeignKey(
        "platform.CostCentre",
        on_delete=models.RESTRICT,
        db_column="cost_centre_id",
        null=True,
        blank=True,
        related_name="cost_allocations",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="cost_allocations",
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    basis = models.CharField(
        max_length=20,
        choices=AllocationBasis.choices,
    )

    class Meta:
        db_table = "cost_allocations"
        constraints = [
            models.CheckConstraint(
                check=Q(amount__gte=0),
                name="chk_cost_allocations_amount",
            ),
            models.CheckConstraint(
                check=Q(basis__in=["km", "trips", "fixed"]),
                name="chk_cost_allocations_basis",
            ),
            models.CheckConstraint(
                check=Q(source_type__in=["expense", "overhead"]),
                name="chk_cost_allocations_source_type",
            ),
            models.CheckConstraint(
                check=(
                    (Q(source_type="overhead") & Q(source__isnull=True))
                    | (Q(source_type="expense") & Q(source__isnull=False))
                ),
                name="chk_cost_allocations_source",
            ),
            models.UniqueConstraint(
                fields=["source_type", "source", "financial_period", "cost_centre", "vehicle"],
                name="uq_cost_allocations",
                nulls_distinct=False,
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_cost_alloc_company"),
            models.Index(fields=["financial_period"], name="idx_cost_alloc_period"),
            models.Index(fields=["source"], name="idx_cost_alloc_source"),
            models.Index(fields=["cost_centre"], name="idx_cost_alloc_cost_centre"),
            models.Index(fields=["vehicle"], name="idx_cost_alloc_vehicle"),
        ]

    def __str__(self):
        return f"Alloc {self.source_type} -> {self.vehicle_id} ({self.amount})"
