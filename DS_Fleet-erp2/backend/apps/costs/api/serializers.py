from decimal import Decimal
from rest_framework import serializers
from apps.costs.models import (
    AllocationBasis,
    AllocationSourceType,
    CategoryStatus,
    CostAllocation,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    FuelSensorReading,
    FuelTransaction,
    Incentive,
    PolicyAppliesTo,
    PolicyLimitBasis,
)


class FuelTransactionSerializer(serializers.ModelSerializer):
    total_cost = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    posting_status = serializers.SerializerMethodField()
    posting_error = serializers.SerializerMethodField()
    posting_id = serializers.SerializerMethodField()
    control_flags = serializers.SerializerMethodField()
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True, default="")
    vendor_name = serializers.CharField(source="vendor.name", read_only=True, default="")
    station_name = serializers.CharField(source="fuel_station_location.name", read_only=True, default="")

    class Meta:
        model = FuelTransaction
        fields = [
            "id",
            "company",
            "branch",
            "fuel_no",
            "transacted_at",
            "vehicle",
            "vehicle_unit_no",
            "driver",
            "trip",
            "fuel_station_location",
            "station_name",
            "vendor",
            "vendor_name",
            "fuel_type",
            "odometer_km",
            "litres",
            "rate_per_litre",
            "total_cost",
            "receipt_document",
            "source",
            "status",
            "posting_status",
            "posting_error",
            "posting_id",
            "control_flags",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "fuel_no",
            "vehicle_unit_no",
            "station_name",
            "vendor_name",
            "total_cost",
            "status",
            "posting_status",
            "posting_error",
            "posting_id",
            "control_flags",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]

    def _get_posting(self, obj):
        if not hasattr(obj, "_cached_posting"):
            from apps.finance.models import FinancialPosting
            obj._cached_posting = FinancialPosting.objects.filter(
                source_type="fuel",
                source_id=obj.id,
            ).first()
        return obj._cached_posting

    def get_posting_status(self, obj):
        p = self._get_posting(obj)
        return p.status if p else None

    def get_posting_error(self, obj):
        p = self._get_posting(obj)
        return p.error_message if (p and p.status == "failed") else None

    def get_posting_id(self, obj):
        p = self._get_posting(obj)
        return str(p.id) if p else None

    def get_control_flags(self, obj) -> list[str]:
        flags = []
        from apps.operations.models import OperationException
        if OperationException.objects.filter(
            source_entity_type__in=["fuel", "fuel_transaction"],
            source_entity_id=obj.id,
            exception_type="no_approval_rule",
            status="open",
        ).exists():
            flags.append("Auto-approved — no approval rule configured")

        if OperationException.objects.filter(
            source_entity_type__in=["fuel", "fuel_transaction"],
            source_entity_id=obj.id,
            exception_type="fuel_duplicate",
            status="open",
        ).exists():
            from datetime import timedelta
            from django.db.models import Q
            dup_window = timedelta(minutes=10)
            earlier = (
                FuelTransaction.objects.filter(
                    vehicle_id=obj.vehicle_id,
                    litres=obj.litres,
                    transacted_at__gte=obj.transacted_at - dup_window,
                    transacted_at__lte=obj.transacted_at,
                )
                .exclude(id=obj.id)
                .exclude(status="rejected")
                .filter(
                    Q(transacted_at__lt=obj.transacted_at)
                    | Q(transacted_at=obj.transacted_at, created_at__lt=obj.created_at)
                )
                .order_by("-transacted_at", "-created_at")
                .first()
            )
            ref_str = earlier.fuel_no if earlier else "earlier entry"
            flags.append(f"Possible duplicate of {ref_str}")
        return flags


class FuelSensorReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = FuelSensorReading
        fields = [
            "id",
            "vehicle",
            "recorded_at",
            "reading_type",
            "fuel_level_litres",
            "quantity_litres",
            "latitude",
            "longitude",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class ExpenseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = [
            "id",
            "company",
            "code",
            "name",
            "requires_receipt",
            "is_approved_category",
            "pl_bucket",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class ExpensePolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpensePolicy
        fields = [
            "id",
            "company",
            "expense_category",
            "applies_to",
            "limit_amount",
            "limit_basis",
            "unusual_amount_threshold",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class DriverAdvanceSerializer(serializers.ModelSerializer):
    balance = serializers.SerializerMethodField()
    remaining_balance = serializers.SerializerMethodField()
    settled_amount = serializers.SerializerMethodField()

    class Meta:
        model = DriverAdvance
        fields = [
            "id",
            "company",
            "advance_no",
            "driver",
            "trip",
            "amount",
            "issued_at",
            "issued_by",
            "settled_amount",
            "balance",
            "remaining_balance",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "advance_no",
            "issued_at",
            "issued_by",
            "settled_amount",
            "balance",
            "remaining_balance",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]

    def get_settled_amount(self, obj):
        from decimal import Decimal
        from django.db.models import Sum
        agg = obj.expenses.filter(status__in=["approved", "reconciled"]).aggregate(total=Sum("amount"))
        settled = agg["total"] or Decimal("0.00")
        return str(settled)

    def get_balance(self, obj):
        from decimal import Decimal
        settled = Decimal(self.get_settled_amount(obj))
        return str(obj.amount - settled)

    def get_remaining_balance(self, obj):
        return self.get_balance(obj)


class ExpenseSerializer(serializers.ModelSerializer):
    is_date_outside_trip_window = serializers.BooleanField(read_only=True)
    control_flags = serializers.SerializerMethodField()
    posting_status = serializers.SerializerMethodField()
    posting_error = serializers.SerializerMethodField()
    posting_id = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="expense_category.name", read_only=True, default="")
    trip_no = serializers.CharField(source="trip.trip_no", read_only=True, default="")
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True, default="")
    vendor_name = serializers.CharField(source="vendor.name", read_only=True, default="")

    class Meta:
        model = Expense
        fields = [
            "id",
            "company",
            "branch",
            "expense_no",
            "expense_date",
            "expense_category",
            "category_name",
            "amount",
            "trip",
            "trip_no",
            "job",
            "driver",
            "vehicle",
            "vehicle_unit_no",
            "vendor",
            "vendor_name",
            "cost_centre",
            "driver_advance",
            "description",
            "receipt_no",
            "receipt_document",
            "status",
            "reconciled_at",
            "reconciled_by",
            "posting_status",
            "posting_error",
            "posting_id",
            "is_date_outside_trip_window",
            "control_flags",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "expense_no",
            "category_name",
            "trip_no",
            "vehicle_unit_no",
            "vendor_name",
            "status",
            "reconciled_at",
            "reconciled_by",
            "posting_status",
            "posting_error",
            "posting_id",
            "is_date_outside_trip_window",
            "control_flags",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]

    def _get_posting(self, obj):
        if not hasattr(obj, "_cached_posting"):
            from apps.finance.models import FinancialPosting
            obj._cached_posting = FinancialPosting.objects.filter(
                source_type="expense",
                source_id=obj.id,
            ).first()
        return obj._cached_posting

    def get_posting_status(self, obj):
        p = self._get_posting(obj)
        return p.status if p else None

    def get_posting_error(self, obj):
        p = self._get_posting(obj)
        return p.error_message if (p and p.status == "failed") else None

    def get_posting_id(self, obj):
        p = self._get_posting(obj)
        return str(p.id) if p else None

    def get_control_flags(self, obj) -> list[str]:
        flags = []
        if getattr(obj, "is_date_outside_trip_window", False):
            flags.append("date_outside_trip_window")
        from apps.operations.models import OperationException
        if OperationException.objects.filter(
            source_entity_type="expense",
            source_entity_id=obj.id,
            exception_type="no_approval_rule",
            status="open",
        ).exists():
            flags.append("Auto-approved — no approval rule configured")
        return flags


class IncentiveSerializer(serializers.ModelSerializer):
    class Meta:
        model = Incentive
        fields = [
            "id",
            "company",
            "driver",
            "trip",
            "incentive_date",
            "incentive_type",
            "amount",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class CostAllocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostAllocation
        fields = [
            "id",
            "company",
            "financial_period",
            "source_type",
            "source",
            "cost_centre",
            "vehicle",
            "amount",
            "basis",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class CostAllocationRequestSerializer(serializers.Serializer):
    company_id = serializers.UUIDField()
    financial_period_id = serializers.UUIDField()
    source_type = serializers.ChoiceField(choices=AllocationSourceType.choices)
    basis = serializers.ChoiceField(choices=AllocationBasis.choices)
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True)
    source_id = serializers.UUIDField(required=False, allow_null=True)
    cost_centre_id = serializers.UUIDField(required=False, allow_null=True)
