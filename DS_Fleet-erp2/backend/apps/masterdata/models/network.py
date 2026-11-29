from decimal import Decimal
from django.db import models
from core.models import BaseModel


VENDOR_TYPE_CHOICES = [
    ("workshop", "Workshop"),
    ("fuel", "Fuel Station"),
    ("parts", "Parts Supplier"),
    ("rental", "Rental / Lease Provider"),
    ("other", "Other"),
]

VENDOR_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]

LOCATION_TYPE_CHOICES = [
    ("pickup", "Pickup Location"),
    ("delivery", "Delivery Location"),
    ("depot", "Company Depot"),
    ("warehouse", "Warehouse"),
    ("customer_site", "Customer Site"),
    ("customer_address", "Customer Address"),
    ("workshop", "Workshop"),
    ("fuel_station", "Fuel Station"),
    ("seaport", "Seaport"),
    ("dry_port", "Dry Port"),
    ("other", "Other"),
]

LOCATION_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]

ROUTE_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]


class City(BaseModel):
    name = models.CharField(max_length=100)
    province = models.CharField(
        max_length=100,
        help_text="Province (e.g. Punjab, Sindh, KP, Balochistan, ICT)",
    )
    country = models.CharField(
        max_length=100,
        default="Pakistan",
    )

    class Meta:
        db_table = "cities"
        constraints = [
            models.UniqueConstraint(
                fields=["name", "province", "country"],
                name="uq_cities",
            ),
        ]
        ordering = ["name"]
        verbose_name_plural = "Cities"

    def __str__(self):
        return f"{self.name}, {self.province} ({self.country})"


class Vendor(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="vendors",
    )
    vendor_code = models.CharField(max_length=50)
    name = models.CharField(max_length=150)
    vendor_type = models.CharField(
        max_length=20,
        choices=VENDOR_TYPE_CHOICES,
    )
    phone = models.CharField(max_length=50, null=True, blank=True)
    oracle_vendor_ref = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=VENDOR_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "vendors"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "vendor_code"],
                name="uq_vendors_company_code",
            ),
            models.UniqueConstraint(
                fields=["company", "oracle_vendor_ref"],
                condition=models.Q(oracle_vendor_ref__isnull=False),
                name="uq_vendors_oracle_ref",
            ),
        ]
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.vendor_code})"


class Location(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="locations",
    )
    location_type = models.CharField(
        max_length=30,
        choices=LOCATION_TYPE_CHOICES,
    )
    other_location_type = models.CharField(max_length=100, null=True, blank=True)
    code = models.CharField(max_length=50, null=True, blank=True)
    name = models.CharField(max_length=150)
    customer = models.ForeignKey(
        "masterdata.Customer",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="customer_id",
        related_name="locations",
    )
    branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="locations",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vendor_id",
        related_name="locations",
    )
    address = models.TextField(null=True, blank=True)
    city = models.ForeignKey(
        City,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="city_id",
        related_name="locations",
    )
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=LOCATION_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "locations"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(latitude__isnull=True)
                | (models.Q(latitude__gte=Decimal("-90")) & models.Q(latitude__lte=Decimal("90"))),
                name="chk_locations_latitude",
            ),
            models.CheckConstraint(
                condition=models.Q(longitude__isnull=True)
                | (models.Q(longitude__gte=Decimal("-180")) & models.Q(longitude__lte=Decimal("180"))),
                name="chk_locations_longitude",
            ),
        ]
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.location_type})"


class Route(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="routes",
    )
    route_code = models.CharField(max_length=50)
    name = models.CharField(max_length=150)
    origin_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        db_column="origin_location_id",
        related_name="origin_routes",
    )
    destination_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        db_column="destination_location_id",
        related_name="destination_routes",
    )
    standard_distance_km = models.DecimalField(
        max_digits=10,
        decimal_places=1,
        null=True,
        blank=True,
    )
    standard_duration_hours = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=ROUTE_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "routes"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "route_code"],
                name="uq_routes_company_code",
            ),
            models.CheckConstraint(
                condition=models.Q(standard_distance_km__isnull=True)
                | models.Q(standard_distance_km__gt=Decimal("0.0")),
                name="chk_routes_distance",
            ),
            models.CheckConstraint(
                condition=models.Q(standard_duration_hours__isnull=True)
                | models.Q(standard_duration_hours__gt=Decimal("0.0")),
                name="chk_routes_duration",
            ),
            models.CheckConstraint(
                condition=~models.Q(origin_location=models.F("destination_location")),
                name="chk_routes_diff_locations",
            ),
        ]
        ordering = ["route_code"]

    def __str__(self):
        return f"{self.route_code}: {self.name}"
