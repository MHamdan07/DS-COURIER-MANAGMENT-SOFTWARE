from decimal import Decimal
from rest_framework import serializers
from apps.maintenance.models import (
    DepreciationEntry,
    MaintenanceExternalService,
    MaintenanceJob,
    MaintenanceLabour,
    MaintenancePlan,
    MaintenanceSchedule,
    Part,
    PartCategory,
    PurchaseRequest,
    PurchaseRequestLine,
    Requisition,
    RequisitionLine,
    ServiceCategory,
    StockBalance,
    StockLocation,
    StockMovement,
    Tyre,
    TyreFitment,
    TyreRetread,
    VehicleAssetBook,
    Workshop,
    WorkshopCapability,
)


class ServiceCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceCategory
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class WorkshopCapabilitySerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkshopCapability
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class WorkshopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workshop
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class MaintenancePlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenancePlan
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class MaintenanceScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceSchedule
        fields = "__all__"
        read_only_fields = [
            "id",
            "last_done_date",
            "last_done_km",
            "next_due_date",
            "next_due_km",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class MaintenanceLabourSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceLabour
        fields = "__all__"
        read_only_fields = ["id", "amount", "created_at", "updated_at", "created_by", "updated_by"]


class MaintenanceExternalServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceExternalService
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class MaintenanceJobSerializer(serializers.ModelSerializer):
    labour_entries = MaintenanceLabourSerializer(many=True, read_only=True)
    external_services = MaintenanceExternalServiceSerializer(many=True, read_only=True)
    service_category_name = serializers.CharField(source="service_category.name", read_only=True)
    service_category_code = serializers.CharField(source="service_category.code", read_only=True)

    def validate_service_category(self, value):
        if value and not value.is_active:
            if self.instance and self.instance.service_category_id == value.id:
                return value
            raise serializers.ValidationError(f"Service category '{value.name}' is inactive.")
        return value

    class Meta:
        model = MaintenanceJob
        fields = "__all__"
        read_only_fields = [
            "id",
            "job_card_no",
            "total_cost",
            "labour_cost",
            "parts_cost",
            "external_services_cost",
            "status",
            "start_at",
            "end_at",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class PartCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PartCategory
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class PartSerializer(serializers.ModelSerializer):
    class Meta:
        model = Part
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class StockLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockLocation
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class StockBalanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockBalance
        fields = "__all__"
        read_only_fields = [
            "id",
            "quantity_on_hand",
            "average_unit_cost",
            "stock_value",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class RequisitionLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequisitionLine
        fields = "__all__"
        read_only_fields = ["id", "quantity_issued", "created_at", "updated_at", "created_by", "updated_by"]


class RequisitionSerializer(serializers.ModelSerializer):
    lines = RequisitionLineSerializer(many=True, read_only=True)

    class Meta:
        model = Requisition
        fields = "__all__"
        read_only_fields = [
            "id",
            "requisition_no",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class PurchaseRequestLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseRequestLine
        fields = "__all__"
        read_only_fields = ["id", "amount", "created_at", "updated_at", "created_by", "updated_by"]


class PurchaseRequestSerializer(serializers.ModelSerializer):
    lines = PurchaseRequestLineSerializer(many=True, read_only=True)

    class Meta:
        model = PurchaseRequest
        fields = "__all__"
        read_only_fields = [
            "id",
            "pr_no",
            "total_amount",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class StockMovementSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovement
        fields = "__all__"
        read_only_fields = [
            "id",
            "movement_no",
            "total_cost",
            "moved_at",
            "moved_by",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class TyreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tyre
        fields = "__all__"
        read_only_fields = [
            "id",
            "status",
            "current_vehicle",
            "current_position",
            "retread_count",
            "disposed_at",
            "disposal_value",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class TyreFitmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TyreFitment
        fields = "__all__"
        read_only_fields = [
            "id",
            "installed_at",
            "installed_km",
            "removed_at",
            "removed_km",
            "tread_depth_removal_mm",
            "removal_reason",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class TyreRetreadSerializer(serializers.ModelSerializer):
    class Meta:
        model = TyreRetread
        fields = "__all__"
        read_only_fields = [
            "id",
            "sent_at",
            "returned_at",
            "cost",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class VehicleAssetBookSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleAssetBook
        fields = "__all__"
        read_only_fields = [
            "id",
            "status",
            "replaced_by_vehicle",
            "replacement_date",
            "disposal_date",
            "disposal_value",
            "disposal_reason",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


class DepreciationEntrySerializer(serializers.ModelSerializer):
    financial_period_name = serializers.CharField(
        source="financial_period.name", read_only=True, default=""
    )

    class Meta:
        model = DepreciationEntry
        fields = "__all__"
        read_only_fields = [
            "id",
            "amount",
            "accumulated_amount",
            "book_value",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


# --- Action Serializers ---

class RequestMaintenanceSerializer(serializers.Serializer):
    vehicle_id = serializers.UUIDField()
    workshop_id = serializers.UUIDField()
    maintenance_type = serializers.ChoiceField(
        choices=["preventive", "corrective", "accident_repair", "breakdown_repair"]
    )
    problem = serializers.CharField()
    service_category_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_service_category_id(self, value):
        if value:
            from apps.maintenance.models.workshop import ServiceCategory
            cat = ServiceCategory.objects.filter(id=value).first()
            if cat and not cat.is_active:
                raise serializers.ValidationError(f"Service category '{cat.name}' is inactive.")
        return value
    schedule_id = serializers.UUIDField(required=False, allow_null=True)
    incident_id = serializers.UUIDField(required=False, allow_null=True)


class StartMaintenanceSerializer(serializers.Serializer):
    odometer_km = serializers.DecimalField(max_digits=12, decimal_places=1, required=False, allow_null=True)


class AddLabourSerializer(serializers.Serializer):
    description = serializers.CharField()
    hours = serializers.DecimalField(max_digits=8, decimal_places=2)
    rate = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True)


class AddExternalServiceSerializer(serializers.Serializer):
    vendor_id = serializers.UUIDField()
    description = serializers.CharField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    vendor_invoice_ref = serializers.CharField(required=False, allow_null=True)


class CompleteMaintenanceSerializer(serializers.Serializer):
    work_performed = serializers.CharField()
    odometer_km = serializers.DecimalField(max_digits=12, decimal_places=1, required=False, allow_null=True)
    warranty_until = serializers.DateField(required=False, allow_null=True)


class PostStockMovementSerializer(serializers.Serializer):
    part_id = serializers.UUIDField()
    stock_location_id = serializers.UUIDField()
    movement_type = serializers.ChoiceField(choices=["receipt", "issue", "return", "adjustment", "scrap"])
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)
    maintenance_job_id = serializers.UUIDField(required=False, allow_null=True)
    requisition_id = serializers.UUIDField(required=False, allow_null=True)
    purchase_request_id = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_null=True)
    vehicle_id = serializers.UUIDField(required=False, allow_null=True)


class RequisitionIssueLineInputSerializer(serializers.Serializer):
    requisition_line_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)


class IssueRequisitionSerializer(serializers.Serializer):
    lines = RequisitionIssueLineInputSerializer(many=True)


class PurchaseRequestReceiveLineInputSerializer(serializers.Serializer):
    purchase_request_line_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)


class ReceivePurchaseRequestSerializer(serializers.Serializer):
    stock_location_id = serializers.UUIDField()
    lines = PurchaseRequestReceiveLineInputSerializer(many=True)


class FitTyreSerializer(serializers.Serializer):
    tyre_id = serializers.UUIDField(required=False, allow_null=True)
    vehicle_id = serializers.UUIDField()
    position = serializers.CharField(max_length=50)
    installed_at = serializers.DateField()
    installed_km = serializers.DecimalField(max_digits=12, decimal_places=1)
    tread_mm = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, allow_null=True)


class RemoveTyreSerializer(serializers.Serializer):
    removed_at = serializers.DateField()
    removed_km = serializers.DecimalField(max_digits=12, decimal_places=1)
    tread_mm = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, allow_null=True)
    reason = serializers.CharField()
    next_status = serializers.ChoiceField(choices=["in_stock", "retreading", "scrapped"])
    vendor_id = serializers.UUIDField(required=False, allow_null=True)


class ReceiveRetreadSerializer(serializers.Serializer):
    returned_at = serializers.DateField()
    cost = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True)
    accepted = serializers.BooleanField()


class ScrapTyreSerializer(serializers.Serializer):
    disposed_at = serializers.DateField()
    disposal_value = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True)


class RecordVehicleReplacementSerializer(serializers.Serializer):
    replaced_by_vehicle_id = serializers.UUIDField()
    replacement_date = serializers.DateField()


class DisposeVehicleSerializer(serializers.Serializer):
    disposal_date = serializers.DateField()
    disposal_value = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True)
    disposal_reason = serializers.CharField()


class RunDepreciationSerializer(serializers.Serializer):
    financial_period_id = serializers.UUIDField()
