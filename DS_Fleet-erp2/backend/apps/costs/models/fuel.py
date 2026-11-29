from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Round
from core.models import BaseModel


class FuelType(models.TextChoices):
    DIESEL = "diesel", "Diesel"
    PETROL = "petrol", "Petrol"
    CNG = "cng", "CNG"
    OTHER = "other", "Other"


class FuelSource(models.TextChoices):
    MANUAL = "manual", "Manual"
    FUEL_SYSTEM = "fuel_system", "Fuel System"
    SENSOR = "sensor", "Sensor"


class FuelStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class FuelSensorReadingType(models.TextChoices):
    LEVEL = "level", "Level"
    REFUEL = "refuel", "Refuel"
    DRAIN = "drain", "Drain"


class FuelTransaction(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="fuel_transactions",
    )
    branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="fuel_transactions",
    )
    fuel_no = models.CharField(max_length=100)
    transacted_at = models.DateTimeField()
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="fuel_transactions",
    )
    driver = models.ForeignKey(
        "masterdata.Driver",
        on_delete=models.RESTRICT,
        db_column="driver_id",
        null=True,
        blank=True,
        related_name="fuel_transactions",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        db_column="trip_id",
        null=True,
        blank=True,
        related_name="fuel_transactions",
    )
    fuel_station_location = models.ForeignKey(
        "masterdata.Location",
        on_delete=models.RESTRICT,
        db_column="fuel_station_location_id",
        null=True,
        blank=True,
        related_name="fuel_transactions",
    )
    vendor = models.ForeignKey(
        "masterdata.Vendor",
        on_delete=models.RESTRICT,
        db_column="vendor_id",
        null=True,
        blank=True,
        related_name="fuel_transactions",
    )
    fuel_type = models.CharField(max_length=20, choices=FuelType.choices)
    odometer_km = models.DecimalField(max_digits=12, decimal_places=1, null=True, blank=True)
    litres = models.DecimalField(max_digits=12, decimal_places=3)
    rate_per_litre = models.DecimalField(max_digits=12, decimal_places=4)
    total_cost = models.GeneratedField(
        expression=Round(F("litres") * F("rate_per_litre"), 2),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    receipt_document = models.ForeignKey(
        "masterdata.Document",
        on_delete=models.RESTRICT,
        db_column="receipt_document_id",
        null=True,
        blank=True,
        related_name="fuel_transactions",
    )
    source = models.CharField(
        max_length=20,
        choices=FuelSource.choices,
        default=FuelSource.MANUAL,
    )
    status = models.CharField(
        max_length=20,
        choices=FuelStatus.choices,
        default=FuelStatus.DRAFT,
    )

    class Meta:
        db_table = "fuel_transactions"
        ordering = ["-transacted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "fuel_no"],
                name="uq_fuel_transactions_company_no",
            ),
            models.CheckConstraint(
                check=Q(odometer_km__isnull=True) | Q(odometer_km__gte=0),
                name="chk_fuel_transactions_odometer",
            ),
            models.CheckConstraint(
                check=Q(litres__gt=0),
                name="chk_fuel_transactions_litres",
            ),
            models.CheckConstraint(
                check=Q(rate_per_litre__gt=0),
                name="chk_fuel_transactions_rate",
            ),
            models.CheckConstraint(
                check=Q(fuel_type__in=["diesel", "petrol", "cng", "other"]),
                name="chk_fuel_transactions_fuel_type",
            ),
            models.CheckConstraint(
                check=Q(source__in=["manual", "fuel_system", "sensor"]),
                name="chk_fuel_transactions_source",
            ),
            models.CheckConstraint(
                check=Q(status__in=["draft", "submitted", "approved", "rejected"]),
                name="chk_fuel_transactions_status",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_fuel_trans_company"),
            models.Index(fields=["branch"], name="idx_fuel_trans_branch"),
            models.Index(fields=["vehicle"], name="idx_fuel_trans_vehicle"),
            models.Index(fields=["driver"], name="idx_fuel_trans_driver"),
            models.Index(fields=["trip"], name="idx_fuel_trans_trip"),
            models.Index(fields=["status"], name="idx_fuel_trans_status"),
        ]

    def __str__(self):
        return f"{self.fuel_no} ({self.vehicle_id})"


class FuelSensorReading(BaseModel):
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="fuel_sensor_readings",
    )
    recorded_at = models.DateTimeField()
    reading_type = models.CharField(
        max_length=20,
        choices=FuelSensorReadingType.choices,
    )
    fuel_level_litres = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    quantity_litres = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        db_table = "fuel_sensor_readings"
        ordering = ["-recorded_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["vehicle", "recorded_at", "reading_type"],
                name="uq_fuel_sensor_readings",
            ),
            models.CheckConstraint(
                check=Q(reading_type__in=["level", "refuel", "drain"]),
                name="chk_fuel_sensor_reading_type",
            ),
            models.CheckConstraint(
                check=Q(fuel_level_litres__isnull=True) | Q(fuel_level_litres__gte=0),
                name="chk_fuel_sensor_level",
            ),
            models.CheckConstraint(
                check=Q(quantity_litres__isnull=True) | Q(quantity_litres__gte=0),
                name="chk_fuel_sensor_qty",
            ),
            models.CheckConstraint(
                check=Q(latitude__isnull=True) | Q(latitude__range=(-90, 90)),
                name="chk_fuel_sensor_lat",
            ),
            models.CheckConstraint(
                check=Q(longitude__isnull=True) | Q(longitude__range=(-180, 180)),
                name="chk_fuel_sensor_lon",
            ),
        ]
        indexes = [
            models.Index(fields=["vehicle", "-recorded_at"], name="idx_fuel_sensor_veh_rec"),
        ]

    def __str__(self):
        return f"{self.vehicle_id} - {self.reading_type} @ {self.recorded_at}"
