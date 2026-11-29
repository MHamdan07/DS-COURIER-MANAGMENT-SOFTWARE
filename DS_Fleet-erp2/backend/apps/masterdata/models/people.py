from django.db import models
from core.models import BaseModel, SoftDeleteModel


DRIVER_STATUS_CHOICES = [
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("left", "Left"),
]


class Driver(SoftDeleteModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="drivers",
    )
    home_branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        db_column="home_branch_id",
        related_name="drivers",
    )
    user = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="user_id",
        related_name="driver_profile",
    )
    employee_code = models.CharField(max_length=50)
    full_name = models.CharField(max_length=150)
    cnic = models.CharField(max_length=15, null=True, blank=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=DRIVER_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "drivers"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "employee_code"],
                name="uq_drivers_company_emp",
            ),
            models.UniqueConstraint(
                fields=["company", "cnic"],
                condition=models.Q(cnic__isnull=False) & ~models.Q(cnic=""),
                name="uq_drivers_company_cnic",
            ),
        ]
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.employee_code})"


class DriverLicense(BaseModel):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.RESTRICT,
        db_column="driver_id",
        related_name="licenses",
    )
    license_no = models.CharField(max_length=50)
    license_class = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="e.g. Category 6 (Heavy Truck), Category 3 (Light Vehicle)",
    )
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField()
    is_current = models.BooleanField(default=True)
    document = models.ForeignKey(
        "masterdata.Document",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="document_id",
        related_name="driver_licenses",
    )

    class Meta:
        db_table = "driver_licenses"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(issue_date__isnull=True)
                | models.Q(expiry_date__gte=models.F("issue_date")),
                name="chk_driver_licenses_dates",
            ),
            models.UniqueConstraint(
                fields=["driver"],
                condition=models.Q(is_current=True),
                name="uq_driver_licenses_current",
            ),
        ]
        ordering = ["-is_current", "-expiry_date"]

    def __str__(self):
        return f"{self.driver.full_name} - Lic: {self.license_no} (Exp: {self.expiry_date})"


class DriverAssignment(BaseModel):
    driver = models.ForeignKey(
        Driver,
        on_delete=models.RESTRICT,
        db_column="driver_id",
        related_name="assignments",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="driver_assignments",
    )
    assigned_from = models.DateTimeField()
    assigned_to = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "driver_assignments"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(assigned_to__isnull=True)
                | models.Q(assigned_to__gt=models.F("assigned_from")),
                name="chk_driver_assignments_dates",
            ),
        ]
        ordering = ["-assigned_from"]

    def __str__(self):
        return f"{self.driver.full_name} -> {self.vehicle.unit_no} ({self.assigned_from})"
