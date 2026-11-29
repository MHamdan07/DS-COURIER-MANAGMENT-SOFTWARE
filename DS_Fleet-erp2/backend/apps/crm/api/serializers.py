import uuid
from decimal import Decimal
from rest_framework import serializers

from apps.crm.models import (
    Lead,
    LeadStageHistory,
    Activity,
    LeadStage,
    LostReason,
)
from apps.platform.models import User, Branch, Company
from apps.masterdata.models import Customer, VehicleType


class LeadStageHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = LeadStageHistory
        fields = [
            "id",
            "from_stage",
            "to_stage",
            "changed_by",
            "changed_by_name",
            "notes",
            "lost_reason",
            "created_at",
        ]

    def get_changed_by_name(self, obj):
        if obj.changed_by:
            return obj.changed_by.full_name or obj.changed_by.email
        return None


class ActivityListSerializer(serializers.ModelSerializer):
    lead_no = serializers.CharField(source="lead.lead_no", read_only=True)
    lead_name = serializers.CharField(source="lead.company_name", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_code = serializers.CharField(source="customer.customer_code", read_only=True)
    assigned_to_name = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = [
            "id",
            "lead",
            "lead_no",
            "lead_name",
            "customer",
            "customer_code",
            "customer_name",
            "activity_type",
            "subject",
            "due_at",
            "assigned_to",
            "assigned_to_name",
            "notes",
            "status",
            "is_overdue",
            "completed_at",
            "created_at",
            "updated_at",
        ]

    def get_assigned_to_name(self, obj):
        if obj.assigned_to:
            return obj.assigned_to.full_name or obj.assigned_to.email
        return None

    def get_is_overdue(self, obj):
        if obj.status == "open" and obj.due_at:
            from django.utils import timezone
            import datetime
            due = obj.due_at
            if isinstance(due, str):
                try:
                    due = datetime.datetime.fromisoformat(due)
                except ValueError:
                    return False
            if timezone.is_naive(due):
                due = timezone.make_aware(due)
            return due < timezone.now()
        return False


class LeadListSerializer(serializers.ModelSerializer):
    owner_name = serializers.SerializerMethodField()
    customer_code = serializers.CharField(source="customer.customer_code", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    # Read-only aliases for client compatibility
    estimated_monthly_trips = serializers.IntegerField(source="est_monthly_trips", read_only=True)
    estimated_deal_value = serializers.DecimalField(source="est_monthly_value", max_digits=14, decimal_places=2, read_only=True)
    contact_name = serializers.CharField(source="contact_person", read_only=True)

    class Meta:
        model = Lead
        fields = [
            "id",
            "lead_no",
            "company_name",
            "contact_person",
            "contact_name",
            "phone",
            "email",
            "industry",
            "source",
            "temperature",
            "stage",
            "est_monthly_trips",
            "estimated_monthly_trips",
            "est_monthly_value",
            "estimated_deal_value",
            "owner",
            "owner_name",
            "branch",
            "branch_name",
            "customer",
            "customer_code",
            "customer_name",
            "converted_at",
            "created_at",
            "updated_at",
        ]

    def get_owner_name(self, obj):
        if obj.owner:
            return obj.owner.full_name or obj.owner.email
        return None


class LeadDetailSerializer(serializers.ModelSerializer):
    owner_name = serializers.SerializerMethodField()
    customer_code = serializers.CharField(source="customer.customer_code", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    vehicle_type_name = serializers.CharField(source="vehicle_type.name", read_only=True)
    stage_history = LeadStageHistorySerializer(many=True, read_only=True)
    activities = ActivityListSerializer(many=True, read_only=True)
    # Read-only aliases for client compatibility
    estimated_monthly_trips = serializers.IntegerField(source="est_monthly_trips", read_only=True)
    estimated_deal_value = serializers.DecimalField(source="est_monthly_value", max_digits=14, decimal_places=2, read_only=True)
    contact_name = serializers.CharField(source="contact_person", read_only=True)
    lanes = serializers.CharField(source="expected_lanes", read_only=True)

    class Meta:
        model = Lead
        fields = [
            "id",
            "lead_no",
            "company_name",
            "contact_person",
            "contact_name",
            "phone",
            "email",
            "industry",
            "service_interest",
            "expected_lanes",
            "lanes",
            "vehicle_type",
            "vehicle_type_name",
            "est_monthly_trips",
            "estimated_monthly_trips",
            "est_monthly_value",
            "estimated_deal_value",
            "source",
            "temperature",
            "stage",
            "lost_reason",
            "lost_reason_details",
            "owner",
            "owner_name",
            "branch",
            "branch_name",
            "notes",
            "customer",
            "customer_code",
            "customer_name",
            "converted_at",
            "stage_history",
            "activities",
            "created_at",
            "updated_at",
        ]

    def get_owner_name(self, obj):
        if obj.owner:
            return obj.owner.full_name or obj.owner.email
        return None


class LeadCreateUpdateSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=255, required=False)
    contact_person = serializers.CharField(max_length=255, required=False)
    contact_name = serializers.CharField(max_length=255, required=False)
    phone = serializers.CharField(max_length=50, required=False, allow_blank=True, allow_null=True)
    email = serializers.EmailField(max_length=255, required=False, allow_blank=True, allow_null=True)
    industry = serializers.CharField(max_length=100, required=False, default="Other")
    service_interest = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    expected_lanes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    lanes = serializers.JSONField(required=False)
    vehicle_type_id = serializers.UUIDField(required=False, allow_null=True)
    vehicle_type = serializers.UUIDField(required=False, allow_null=True)
    est_monthly_trips = serializers.IntegerField(required=False, allow_null=True)
    estimated_monthly_trips = serializers.IntegerField(required=False, allow_null=True)
    est_monthly_value = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, allow_null=True)
    estimated_deal_value = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, allow_null=True)
    source = serializers.CharField(max_length=100, required=False, default="Other")
    temperature = serializers.CharField(max_length=20, required=False, default="Warm")
    branch_id = serializers.UUIDField(required=False, allow_null=True)
    branch = serializers.UUIDField(required=False, allow_null=True)
    owner_id = serializers.UUIDField(required=False, allow_null=True)
    owner = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        # Support aliases
        if "contact_name" in attrs:
            if "contact_person" not in attrs or attrs.get("contact_person") is None:
                attrs["contact_person"] = attrs.pop("contact_name")
            else:
                attrs.pop("contact_name")

        if "vehicle_type" in attrs:
            if "vehicle_type_id" not in attrs or attrs.get("vehicle_type_id") is None:
                attrs["vehicle_type_id"] = attrs.pop("vehicle_type")
            else:
                attrs.pop("vehicle_type")

        if "branch" in attrs:
            if "branch_id" not in attrs or attrs.get("branch_id") is None:
                attrs["branch_id"] = attrs.pop("branch")
            else:
                attrs.pop("branch")

        if "owner" in attrs:
            if "owner_id" not in attrs or attrs.get("owner_id") is None:
                attrs["owner_id"] = attrs.pop("owner")
            else:
                attrs.pop("owner")

        if "estimated_monthly_trips" in attrs:
            if "est_monthly_trips" not in attrs or attrs.get("est_monthly_trips") is None:
                attrs["est_monthly_trips"] = attrs.pop("estimated_monthly_trips")
            else:
                attrs.pop("estimated_monthly_trips")

        if "estimated_deal_value" in attrs:
            if "est_monthly_value" not in attrs or attrs.get("est_monthly_value") is None:
                attrs["est_monthly_value"] = attrs.pop("estimated_deal_value")
            else:
                attrs.pop("estimated_deal_value")

        if "lanes" in attrs:
            val = attrs.pop("lanes")
            if not attrs.get("expected_lanes") and val:
                if isinstance(val, list):
                    lane_strs = []
                    for item in val:
                        if isinstance(item, dict):
                            lane_strs.append(f"{item.get('origin', '')} -> {item.get('destination', '')}".strip(" ->"))
                        elif isinstance(item, str):
                            lane_strs.append(item)
                    attrs["expected_lanes"] = ", ".join(lane_strs)
                elif isinstance(val, str):
                    attrs["expected_lanes"] = val

        if not self.partial:
            if not attrs.get("company_name"):
                raise serializers.ValidationError({"company_name": "Company name is required."})
            if not attrs.get("contact_person"):
                raise serializers.ValidationError({"contact_person": "Contact person is required."})
            phone = attrs.get("phone")
            email = attrs.get("email")
            if not phone and not email:
                raise serializers.ValidationError("At least one contact method (phone or email) is required.")
        return attrs


class LeadStageChangeSerializer(serializers.Serializer):
    stage = serializers.CharField(required=False, allow_blank=True)
    to_stage = serializers.CharField(required=False, allow_blank=True)
    lost_reason = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    lost_reason_details = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        target = attrs.get("stage") or attrs.get("to_stage")
        if not target:
            raise serializers.ValidationError({"stage": "Target stage is required."})
        valid_stages = [s.value for s in LeadStage]
        if target not in valid_stages:
            raise serializers.ValidationError({"stage": f"Invalid stage '{target}'. Must be one of {valid_stages}."})
        attrs["stage"] = target
        attrs["to_stage"] = target

        if target == LeadStage.LOST.value and not attrs.get("lost_reason"):
            raise serializers.ValidationError({"lost_reason": "A lost reason is mandatory when moving a lead to Lost."})
        return attrs


class LeadLinkCustomerSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField(required=True)
