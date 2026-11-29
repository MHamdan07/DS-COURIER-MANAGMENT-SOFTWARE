from decimal import Decimal
from django.db import models
from core.models import BaseModel, SoftDeleteModel


VEHICLE_CATEGORY_CHOICES = [
    ("prime_mover", "Prime Mover"),
    ("truck_rigid", "Truck (Rigid)"),
    ("trailer", "Trailer"),
    ("container", "Container"),
    ("other", "Other"),
]

TRACKER_DEVICE_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]

FUEL_TYPE_CHOICES = [
    ("diesel", "Diesel"),
    ("petrol", "Petrol"),
    ("cng", "CNG"),
    ("electric", "Electric"),
    ("other", "Other"),
]

OWNERSHIP_STATUS_CHOICES = [
    ("owned", "Owned"),
    ("leased", "Leased"),
    ("rented", "Rented"),
]

VEHICLE_STATUS_CHOICES = [
    ("available", "Available"),
    ("assigned", "Assigned"),
    ("on_trip", "On Trip"),
    ("in_workshop", "In Workshop"),
    ("out_of_service", "Out of Service"),
    ("disposed", "Disposed"),
]

ATTACHMENT_CHANGE_TYPE_CHOICES = [
    ("attach", "Attach"),
    ("replacement", "Replacement"),
]


class VehicleType(BaseModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=20, choices=VEHICLE_CATEGORY_CHOICES)

    class Meta:
        db_table = "vehicle_types"
        ordering = ["code"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class TrackerDevice(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="tracker_devices",
    )
    device_id = models.CharField(max_length=100)
    provider = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=TRACKER_DEVICE_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "tracker_devices"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "device_id"],
                name="uq_tracker_devices_company_device",
            ),
        ]
        ordering = ["device_id"]

    def __str__(self):
        return f"{self.device_id} ({self.company.code})"


class Vehicle(SoftDeleteModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="vehicles",
    )
    home_branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        db_column="home_branch_id",
        related_name="vehicles",
    )
    vehicle_type = models.ForeignKey(
        VehicleType,
        on_delete=models.RESTRICT,
        db_column="vehicle_type_id",
        related_name="vehicles",
    )
    unit_no = models.CharField(max_length=50)
    registration_no = models.CharField(max_length=50)
    manufacturer = models.CharField(max_length=100, null=True, blank=True)
    model = models.CharField(max_length=100, null=True, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    capacity = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    engine_no = models.CharField(max_length=100, null=True, blank=True)
    fuel_type = models.CharField(
        max_length=20,
        choices=FUEL_TYPE_CHOICES,
        null=True,
        blank=True,
    )
    ownership_status = models.CharField(
        max_length=20,
        choices=OWNERSHIP_STATUS_CHOICES,
        default="owned",
    )
    owner_vendor = models.ForeignKey(
        "masterdata.Vendor",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="owner_vendor_id",
        related_name="owned_vehicles",
    )
    monthly_rent = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    tracker_device = models.OneToOneField(
        TrackerDevice,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="tracker_device_id",
        related_name="vehicle",
    )
    current_odometer_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        default=Decimal("0.0"),
    )
    current_status = models.CharField(
        max_length=20,
        choices=VEHICLE_STATUS_CHOICES,
        default="available",
    )
    last_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    last_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    last_location_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "vehicles"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "unit_no"],
                name="uq_vehicles_company_unit",
            ),
            models.UniqueConstraint(
                fields=["company", "registration_no"],
                name="uq_vehicles_company_reg",
            ),
            models.CheckConstraint(
                condition=models.Q(year__gte=1950, year__lte=2100) | models.Q(year__isnull=True),
                name="chk_vehicles_year",
            ),
            models.CheckConstraint(
                condition=models.Q(current_odometer_km__gte=Decimal("0.0")),
                name="chk_vehicles_odometer",
            ),
            models.CheckConstraint(
                condition=models.Q(monthly_rent__isnull=True) | models.Q(monthly_rent__gte=Decimal("0.0")),
                name="chk_vehicles_monthly_rent",
            ),
            models.CheckConstraint(
                condition=models.Q(ownership_status="owned") | models.Q(owner_vendor__isnull=False),
                name="chk_vehicles_ownership",
            ),
        ]
        ordering = ["unit_no"]

    def __str__(self):
        return f"{self.unit_no} ({self.registration_no})"


class VehicleAttachment(BaseModel):
    prime_mover = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="prime_mover_id",
        related_name="prime_mover_attachments",
    )
    trailer = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="trailer_id",
        related_name="trailer_attachments",
    )
    attached_at = models.DateTimeField()
    detached_at = models.DateTimeField(null=True, blank=True)
    change_type = models.CharField(
        max_length=20,
        choices=ATTACHMENT_CHANGE_TYPE_CHOICES,
        default="attach",
    )
    reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "vehicle_attachments"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(detached_at__isnull=True)
                | models.Q(detached_at__gt=models.F("attached_at")),
                name="chk_vehicle_attachments_detached",
            ),
            models.CheckConstraint(
                condition=~models.Q(prime_mover=models.F("trailer")),
                name="chk_vehicle_attachments_diff",
            ),
        ]
        ordering = ["-attached_at"]

    def __str__(self):
        return f"{self.prime_mover.unit_no} -> {self.trailer.unit_no} ({self.attached_at})"
