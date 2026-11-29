from django.db import models
from core.models import BaseModel
from apps.platform.models import Company
from apps.masterdata.models import Vehicle, Vendor
from .inventory import Part


class TyreStatus(models.TextChoices):
    IN_STOCK = "in_stock", "In Stock"
    FITTED = "fitted", "Fitted"
    RETREADING = "retreading", "Retreading"
    SCRAPPED = "scrapped", "Scrapped"


class TyreRetreadStatus(models.TextChoices):
    SENT = "sent", "Sent"
    RETURNED = "returned", "Returned"
    REJECTED = "rejected", "Rejected"


class Tyre(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="tyres",
    )
    serial_no = models.CharField(max_length=100)
    brand = models.CharField(max_length=100)
    size = models.CharField(max_length=100)
    part = models.ForeignKey(
        Part,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="part_id",
        related_name="tyres",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vendor_id",
        related_name="tyres",
    )
    purchase_date = models.DateField(null=True, blank=True)
    purchase_cost = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=TyreStatus.choices,
        default=TyreStatus.IN_STOCK,
    )
    current_vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="current_vehicle_id",
        related_name="tyres",
    )
    current_position = models.CharField(max_length=50, null=True, blank=True)
    retread_count = models.IntegerField(default=0)
    disposed_at = models.DateField(null=True, blank=True)
    disposal_value = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "tyres"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "serial_no"],
                name="uq_tyres_company_serial",
            ),
            models.CheckConstraint(
                condition=models.Q(purchase_cost__isnull=True) | models.Q(purchase_cost__gte=0),
                name="chk_tyres_purchase_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(retread_count__gte=0),
                name="chk_tyres_retread_count",
            ),
            models.CheckConstraint(
                condition=models.Q(disposal_value__isnull=True) | models.Q(disposal_value__gte=0),
                name="chk_tyres_disposal_value",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(status="fitted") & models.Q(current_vehicle__isnull=False) & models.Q(current_position__isnull=False))
                    | (~models.Q(status="fitted") & models.Q(current_vehicle__isnull=True) & models.Q(current_position__isnull=True))
                ),
                name="chk_tyres_fitted",
            ),
        ]

    def __str__(self):
        return f"{self.serial_no} ({self.brand} {self.size}) - {self.status}"


class TyreFitment(BaseModel):
    tyre = models.ForeignKey(
        Tyre,
        on_delete=models.RESTRICT,
        db_column="tyre_id",
        related_name="fitments",
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="tyre_fitments",
    )
    position = models.CharField(max_length=50)
    installed_at = models.DateField()
    installed_km = models.DecimalField(max_digits=12, decimal_places=1)
    removed_at = models.DateField(null=True, blank=True)
    removed_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    tread_depth_install_mm = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    tread_depth_removal_mm = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    removal_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "tyre_fitments"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(installed_km__gte=0),
                name="chk_tyre_fitments_installed_km",
            ),
            models.CheckConstraint(
                condition=models.Q(removed_km__isnull=True) | models.Q(removed_km__gte=models.F("installed_km")),
                name="chk_tyre_fitments_km",
            ),
            models.CheckConstraint(
                condition=models.Q(removed_at__isnull=True) | models.Q(removed_at__gte=models.F("installed_at")),
                name="chk_tyre_fitments_dates",
            ),
            models.UniqueConstraint(
                fields=["tyre"],
                condition=models.Q(removed_at__isnull=True),
                name="uq_tyre_fitments_open_tyre",
            ),
            models.UniqueConstraint(
                fields=["vehicle", "position"],
                condition=models.Q(removed_at__isnull=True),
                name="uq_tyre_fitments_open_position",
            ),
        ]

    def __str__(self):
        return f"{self.tyre.serial_no} on {self.vehicle.unit_no} @ {self.position}"


class TyreRetread(BaseModel):
    tyre = models.ForeignKey(
        Tyre,
        on_delete=models.RESTRICT,
        db_column="tyre_id",
        related_name="retreads",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        db_column="vendor_id",
        related_name="tyre_retreads",
    )
    sent_at = models.DateField()
    returned_at = models.DateField(null=True, blank=True)
    cost = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=TyreRetreadStatus.choices,
        default=TyreRetreadStatus.SENT,
    )

    class Meta:
        db_table = "tyre_retreads"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cost__isnull=True) | models.Q(cost__gte=0),
                name="chk_tyre_retreads_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(returned_at__isnull=True) | models.Q(returned_at__gte=models.F("sent_at")),
                name="chk_tyre_retreads_dates",
            ),
            models.UniqueConstraint(
                fields=["tyre"],
                condition=models.Q(status="sent"),
                name="uq_tyre_retreads_open",
            ),
        ]

    def __str__(self):
        return f"{self.tyre.serial_no} - Retread ({self.status})"
