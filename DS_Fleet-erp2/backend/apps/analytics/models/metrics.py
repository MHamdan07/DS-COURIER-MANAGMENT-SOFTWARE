from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import BaseModel


class VehiclePeriodMetrics(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="vehicle_period_metrics",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="period_metrics",
    )
    financial_period = models.ForeignKey(
        "platform.FinancialPeriod",
        on_delete=models.RESTRICT,
        db_column="financial_period_id",
        related_name="vehicle_metrics",
    )
    km_driven = models.DecimalField(
        max_digits=14, decimal_places=1, default=Decimal("0.0")
    )
    trip_count = models.IntegerField(default=0)
    active_days = models.IntegerField(default=0)
    trip_revenue = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    contract_revenue = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    rental_revenue = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    additional_charges = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    fuel_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    fuel_litres = models.DecimalField(
        max_digits=14, decimal_places=3, default=Decimal("0.000")
    )
    driver_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    maintenance_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    parts_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    tyre_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    repair_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    toll_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    other_operating_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    allocated_overheads = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    refreshed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "vehicle_period_metrics"
        constraints = [
            models.UniqueConstraint(
                fields=["vehicle", "financial_period"],
                name="uq_vehicle_period_metrics",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_vpm_company_id"),
            models.Index(fields=["vehicle"], name="idx_vpm_vehicle_id"),
            models.Index(fields=["financial_period"], name="idx_vpm_period_id"),
            models.Index(fields=["refreshed_at"], name="idx_vpm_refreshed_at"),
        ]

    def __str__(self):
        return f"Metrics: {self.vehicle.unit_no} [{self.financial_period}]"


class TripMetrics(BaseModel):
    trip = models.OneToOneField(
        "operations.Trip",
        on_delete=models.RESTRICT,
        db_column="trip_id",
        related_name="metrics",
    )
    revenue = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    fuel_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    expense_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    allocated_cost = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    distance_km = models.DecimalField(
        max_digits=14, decimal_places=1, null=True, blank=True
    )
    profit = models.GeneratedField(
        expression=(
            models.F("revenue")
            - models.F("fuel_cost")
            - models.F("expense_cost")
            - models.F("allocated_cost")
        ),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    refreshed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "trip_metrics"
        indexes = [
            models.Index(fields=["trip"], name="idx_trip_metrics_trip_id"),
            models.Index(fields=["refreshed_at"], name="idx_trip_metrics_refreshed_at"),
        ]

    def __str__(self):
        return f"TripMetrics: {self.trip.trip_no} (Profit: {self.profit})"
