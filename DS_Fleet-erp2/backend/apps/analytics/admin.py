from django.contrib import admin
from .models import KPIDefinition, Target, TripMetrics, VehiclePeriodMetrics


@admin.register(KPIDefinition)
class KPIDefinitionAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "unit", "created_at"]
    search_fields = ["code", "name", "description"]
    list_filter = ["unit"]


@admin.register(Target)
class TargetAdmin(admin.ModelAdmin):
    list_display = [
        "kpi_definition",
        "scope_type",
        "scope_id",
        "company",
        "financial_period",
        "target_value",
    ]
    list_filter = ["scope_type", "company", "financial_period"]
    search_fields = ["kpi_definition__code", "scope_id"]


@admin.register(VehiclePeriodMetrics)
class VehiclePeriodMetricsAdmin(admin.ModelAdmin):
    list_display = [
        "vehicle",
        "financial_period",
        "company",
        "km_driven",
        "trip_count",
        "active_days",
        "trip_revenue",
        "refreshed_at",
    ]
    list_filter = ["company", "financial_period"]
    search_fields = ["vehicle__unit_no", "vehicle__registration_no"]


@admin.register(TripMetrics)
class TripMetricsAdmin(admin.ModelAdmin):
    list_display = [
        "trip",
        "revenue",
        "fuel_cost",
        "expense_cost",
        "allocated_cost",
        "profit",
        "refreshed_at",
    ]
    search_fields = ["trip__trip_no"]
