from django.db import models
from core.models import BaseModel
from apps.platform.models import FinancialPeriod
from apps.masterdata.models import Vehicle, Vendor
from .tyre import Tyre


class DepreciationMethod(models.TextChoices):
    STRAIGHT_LINE = "straight_line", "Straight Line"


class VehicleAssetStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    REPLACED = "replaced", "Replaced"
    DISPOSED = "disposed", "Disposed"


class AssetType(models.TextChoices):
    VEHICLE = "vehicle", "Vehicle"
    TYRE = "tyre", "Tyre"


class VehicleAssetBook(BaseModel):
    vehicle = models.OneToOneField(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="asset_book",
    )
    acquisition_date = models.DateField()
    acquisition_cost = models.DecimalField(max_digits=18, decimal_places=2)
    acquisition_vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="acquisition_vendor_id",
        related_name="vehicle_acquisitions",
    )
    depreciation_method = models.CharField(
        max_length=50,
        choices=DepreciationMethod.choices,
        default=DepreciationMethod.STRAIGHT_LINE,
    )
    useful_life_months = models.IntegerField()
    residual_value = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
    )
    replaced_by_vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="replaced_by_vehicle_id",
        related_name="replacement_for_assets",
    )
    replacement_date = models.DateField(null=True, blank=True)
    disposal_date = models.DateField(null=True, blank=True)
    disposal_value = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    disposal_reason = models.TextField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=VehicleAssetStatus.choices,
        default=VehicleAssetStatus.ACTIVE,
    )

    class Meta:
        db_table = "vehicle_asset_book"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(acquisition_cost__gte=0),
                name="chk_vehicle_asset_book_acq_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(useful_life_months__gt=0),
                name="chk_vehicle_asset_book_useful_life",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(residual_value__gte=0)
                    & models.Q(residual_value__lte=models.F("acquisition_cost"))
                ),
                name="chk_vehicle_asset_book_residual",
            ),
            models.CheckConstraint(
                condition=models.Q(disposal_value__isnull=True) | models.Q(disposal_value__gte=0),
                name="chk_vehicle_asset_book_disp_val",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(replaced_by_vehicle__isnull=True)
                    | ~models.Q(replaced_by_vehicle=models.F("vehicle"))
                ),
                name="chk_vehicle_asset_book_replacement",
            ),
        ]

    def __str__(self):
        return f"Asset Book for {self.vehicle.unit_no} ({self.status})"


class DepreciationEntry(BaseModel):
    asset_type = models.CharField(
        max_length=20,
        choices=AssetType.choices,
    )
    vehicle_asset_book = models.ForeignKey(
        VehicleAssetBook,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_asset_book_id",
        related_name="depreciation_entries",
    )
    tyre = models.ForeignKey(
        Tyre,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="tyre_id",
        related_name="depreciation_entries",
    )
    financial_period = models.ForeignKey(
        FinancialPeriod,
        on_delete=models.RESTRICT,
        db_column="financial_period_id",
        related_name="depreciation_entries",
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    accumulated_amount = models.DecimalField(max_digits=18, decimal_places=2)
    book_value = models.DecimalField(max_digits=18, decimal_places=2)

    class Meta:
        db_table = "depreciation_entries"
        verbose_name_plural = "Depreciation entries"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="chk_depreciation_entries_amount",
            ),
            models.CheckConstraint(
                condition=models.Q(accumulated_amount__gte=0),
                name="chk_depreciation_entries_accum",
            ),
            models.CheckConstraint(
                condition=models.Q(book_value__gte=0),
                name="chk_depreciation_entries_book_val",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(asset_type="vehicle") & models.Q(vehicle_asset_book__isnull=False) & models.Q(tyre__isnull=True))
                    | (models.Q(asset_type="tyre") & models.Q(tyre__isnull=False) & models.Q(vehicle_asset_book__isnull=True))
                ),
                name="chk_depreciation_target",
            ),
            models.UniqueConstraint(
                fields=["vehicle_asset_book", "financial_period"],
                condition=models.Q(vehicle_asset_book__isnull=False),
                name="uq_depreciation_entries_vehicle",
            ),
            models.UniqueConstraint(
                fields=["tyre", "financial_period"],
                condition=models.Q(tyre__isnull=False),
                name="uq_depreciation_entries_tyre",
            ),
        ]

    def __str__(self):
        target = self.vehicle_asset_book.vehicle.unit_no if self.vehicle_asset_book else (self.tyre.serial_no if self.tyre else "?")
        return f"Depreciation {self.amount} for {self.asset_type} {target} in {self.financial_period.name}"
