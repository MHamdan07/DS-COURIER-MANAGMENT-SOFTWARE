from decimal import Decimal
from rest_framework import serializers
from apps.analytics.models import (
    KPIDefinition,
    KPIUnit,
    Target,
    TargetScopeType,
    TripMetrics,
    VehiclePeriodMetrics,
)
from apps.masterdata.models import Customer, Driver, Route, Vehicle
from apps.platform.models import Branch, Company, FinancialPeriod


class KPIDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = KPIDefinition
        fields = [
            "id",
            "code",
            "name",
            "unit",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class TargetSerializer(serializers.ModelSerializer):
    kpi_code = serializers.CharField(source="kpi_definition.code", read_only=True)
    kpi_name = serializers.CharField(source="kpi_definition.name", read_only=True)

    class Meta:
        model = Target
        fields = [
            "id",
            "company",
            "kpi_definition",
            "kpi_code",
            "kpi_name",
            "scope_type",
            "scope_id",
            "financial_period",
            "target_value",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        company = attrs.get("company") or getattr(self.instance, "company", None)
        period = attrs.get("financial_period") or getattr(self.instance, "financial_period", None)
        scope_type = attrs.get("scope_type") or getattr(self.instance, "scope_type", None)
        scope_id = attrs.get("scope_id") or getattr(self.instance, "scope_id", None)

        if company and period:
            if period.company_id != company.id:
                raise serializers.ValidationError(
                    {"financial_period": f"Financial period does not belong to company {company.id}."}
                )

        if company and scope_type and scope_id:
            if scope_type == TargetScopeType.COMPANY:
                if scope_id != company.id:
                    raise serializers.ValidationError(
                        {"scope_id": f"For company scope, scope_id ({scope_id}) must equal company id ({company.id})."}
                    )
                if not Company.objects.filter(id=scope_id).exists():
                    raise serializers.ValidationError({"scope_id": "Company does not exist."})

            elif scope_type == TargetScopeType.BRANCH:
                if not Branch.objects.filter(id=scope_id, company=company).exists():
                    raise serializers.ValidationError(
                        {"scope_id": f"Branch {scope_id} does not exist or does not belong to company {company.id}."}
                    )

            elif scope_type == TargetScopeType.VEHICLE:
                if not Vehicle.objects.filter(id=scope_id, company=company).exists():
                    raise serializers.ValidationError(
                        {"scope_id": f"Vehicle {scope_id} does not exist or does not belong to company {company.id}."}
                    )

            elif scope_type == TargetScopeType.ROUTE:
                if not Route.objects.filter(id=scope_id, company=company).exists():
                    raise serializers.ValidationError(
                        {"scope_id": f"Route {scope_id} does not exist or does not belong to company {company.id}."}
                    )

            elif scope_type == TargetScopeType.DRIVER:
                if not Driver.objects.filter(id=scope_id, company=company).exists():
                    raise serializers.ValidationError(
                        {"scope_id": f"Driver {scope_id} does not exist or does not belong to company {company.id}."}
                    )

            elif scope_type == TargetScopeType.CUSTOMER:
                if not Customer.objects.filter(id=scope_id, company=company).exists():
                    raise serializers.ValidationError(
                        {"scope_id": f"Customer {scope_id} does not exist or does not belong to company {company.id}."}
                    )

        return attrs


class VehiclePeriodMetricsSerializer(serializers.ModelSerializer):
    unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    registration_no = serializers.CharField(source="vehicle.registration_no", read_only=True)

    class Meta:
        model = VehiclePeriodMetrics
        fields = [
            "id",
            "company",
            "vehicle",
            "unit_no",
            "registration_no",
            "financial_period",
            "km_driven",
            "trip_count",
            "active_days",
            "trip_revenue",
            "contract_revenue",
            "rental_revenue",
            "additional_charges",
            "fuel_cost",
            "fuel_litres",
            "driver_cost",
            "maintenance_cost",
            "parts_cost",
            "tyre_cost",
            "repair_cost",
            "toll_cost",
            "other_operating_cost",
            "allocated_overheads",
            "refreshed_at",
        ]
        read_only_fields = fields


class TripMetricsSerializer(serializers.ModelSerializer):
    trip_no = serializers.CharField(source="trip.trip_no", read_only=True)

    class Meta:
        model = TripMetrics
        fields = [
            "id",
            "trip",
            "trip_no",
            "revenue",
            "fuel_cost",
            "expense_cost",
            "allocated_cost",
            "distance_km",
            "profit",
            "refreshed_at",
        ]
        read_only_fields = fields


class VehiclePnLRowSerializer(serializers.Serializer):
    vehicle_id = serializers.UUIDField()
    unit_no = serializers.CharField()
    registration_no = serializers.CharField()
    home_branch_id = serializers.UUIDField(allow_null=True)
    km_driven = serializers.DecimalField(max_digits=14, decimal_places=1)
    trip_count = serializers.IntegerField()
    active_days = serializers.IntegerField()
    trip_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    contract_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    rental_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    additional_charges = serializers.DecimalField(max_digits=18, decimal_places=2)
    total_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    fuel_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    fuel_litres = serializers.DecimalField(max_digits=14, decimal_places=3)
    driver_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    maintenance_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    parts_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    tyre_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    repair_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    toll_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    other_operating_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    allocated_overheads = serializers.DecimalField(max_digits=18, decimal_places=2)
    total_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    gross_margin = serializers.DecimalField(max_digits=18, decimal_places=2)
    gross_margin_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    revenue_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    cost_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    fuel_cost_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    maintenance_cost_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    utilization_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)


class KPISummarySerializer(serializers.Serializer):
    company_id = serializers.UUIDField()
    financial_period_id = serializers.UUIDField()
    branch_id = serializers.UUIDField(allow_null=True)
    km_driven = serializers.DecimalField(max_digits=14, decimal_places=1)
    trip_count = serializers.IntegerField()
    fuel_litres = serializers.DecimalField(max_digits=14, decimal_places=3)
    km_per_litre = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    trip_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    contract_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    rental_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    additional_charges = serializers.DecimalField(max_digits=18, decimal_places=2)
    total_revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    fuel_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    driver_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    maintenance_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    parts_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    tyre_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    repair_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    toll_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    other_operating_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    allocated_overheads = serializers.DecimalField(max_digits=18, decimal_places=2)
    total_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    gross_margin = serializers.DecimalField(max_digits=18, decimal_places=2)
    gross_margin_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    revenue_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    cost_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    fuel_cost_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    maintenance_cost_per_km = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    utilization_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    vehicle_count = serializers.IntegerField(required=False, allow_null=True)
    prime_mover_count = serializers.IntegerField(required=False, allow_null=True)
    trailer_count = serializers.IntegerField(required=False, allow_null=True)
    prime_utilization_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True, required=False)
    trailer_utilization_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True, required=False)
    profit_per_trip = serializers.DecimalField(max_digits=18, decimal_places=2, allow_null=True)
    on_time_delivery_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)


class ComparePeriodsResponseSerializer(serializers.Serializer):
    company_id = serializers.UUIDField()
    kpi_code = serializers.CharField()
    scope_type = serializers.CharField()
    scope_id = serializers.UUIDField(allow_null=True)
    period_a_id = serializers.UUIDField()
    value_a = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True)
    period_b_id = serializers.UUIDField()
    value_b = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True)
    change = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True)
    change_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)


class CompareEntitiesRowSerializer(serializers.Serializer):
    entity_id = serializers.UUIDField()
    entity_name = serializers.CharField()
    entity_code = serializers.CharField()
    metric_value = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True)
    rank = serializers.IntegerField()


class ActualVsTargetRowSerializer(serializers.Serializer):
    scope_type = serializers.CharField()
    scope_id = serializers.UUIDField()
    scope_name = serializers.CharField()
    kpi_code = serializers.CharField()
    target_value = serializers.DecimalField(max_digits=18, decimal_places=4)
    actual_value = serializers.DecimalField(max_digits=18, decimal_places=4)
    variance = serializers.DecimalField(max_digits=18, decimal_places=4)
    variance_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)


class ExecutiveDashboardSerializer(serializers.Serializer):
    company_id = serializers.UUIDField()
    financial_period_id = serializers.UUIDField()
    period_name = serializers.CharField()
    revenue = serializers.DecimalField(max_digits=18, decimal_places=2)
    trips = serializers.IntegerField()
    active_vehicles = serializers.IntegerField()
    active_trailers = serializers.IntegerField(required=False, allow_null=True)
    prime_mover_count = serializers.IntegerField(required=False, allow_null=True)
    trailer_count = serializers.IntegerField(required=False, allow_null=True)
    vehicle_utilization_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    trailer_utilization_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True, required=False)
    dispatch_performance_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    on_time_delivery_pct = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    fuel_consumption = serializers.DictField()
    maintenance_cost = serializers.DecimalField(max_digits=18, decimal_places=2)
    vehicle_pnl_totals = serializers.DictField()
    rrr_pipeline = serializers.DictField()
    open_exceptions = serializers.DictField()
    top_5_customers_by_profit = serializers.ListField(child=serializers.DictField())
    bottom_5_customers_by_profit = serializers.ListField(child=serializers.DictField())


class RefreshAnalyticsRequestSerializer(serializers.Serializer):
    company_id = serializers.UUIDField(required=False)
    financial_period_id = serializers.UUIDField(required=True)
