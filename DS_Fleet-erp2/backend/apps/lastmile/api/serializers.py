from rest_framework import serializers
from apps.lastmile.models import DeliveryRunsheet, NDRReason, RunsheetItem


class RunsheetItemSerializer(serializers.ModelSerializer):
    tracking_number = serializers.CharField(source="parcel.tracking_number", read_only=True)
    consignee_name = serializers.CharField(source="parcel.consignee_name", read_only=True)
    consignee_phone = serializers.CharField(source="parcel.consignee_phone", read_only=True)
    consignee_address = serializers.CharField(source="parcel.consignee_address", read_only=True)
    destination_city_name = serializers.CharField(source="parcel.destination_city.name", read_only=True)
    cod_amount = serializers.DecimalField(source="parcel.cod_amount", max_digits=12, decimal_places=2, read_only=True)
    parcel_status = serializers.CharField(source="parcel.status", read_only=True)
    delivery_attempts = serializers.IntegerField(source="parcel.delivery_attempts", read_only=True)
    special_instructions = serializers.CharField(source="parcel.special_instructions", read_only=True)

    class Meta:
        model = RunsheetItem
        fields = [
            "id",
            "parcel",
            "tracking_number",
            "consignee_name",
            "consignee_phone",
            "consignee_address",
            "destination_city_name",
            "cod_amount",
            "parcel_status",
            "delivery_attempts",
            "special_instructions",
            "delivered_at",
            "attempt_at",
            "cash_collected",
            "receiver_name",
            "receiver_signature",
            "delivery_photo",
            "delivery_latitude",
            "delivery_longitude",
            "ndr_reason",
            "ndr_notes",
        ]


class DeliveryRunsheetSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    rider_name = serializers.SerializerMethodField()
    items = RunsheetItemSerializer(many=True, read_only=True)

    class Meta:
        model = DeliveryRunsheet
        fields = [
            "id",
            "runsheet_no",
            "branch",
            "branch_name",
            "rider",
            "rider_name",
            "runsheet_date",
            "status",
            "total_assigned",
            "total_delivered",
            "total_failed",
            "total_expected_cash",
            "total_collected_cash",
            "dispatched_at",
            "reconciled_at",
            "created_at",
            "items",
        ]

    def get_rider_name(self, obj):
        return getattr(obj.rider, "full_name", None) or obj.rider.username


class CreateRunsheetInputSerializer(serializers.Serializer):
    rider_id = serializers.CharField(required=True)
    tracking_numbers = serializers.ListField(
        child=serializers.CharField(max_length=50),
        allow_empty=False,
    )


class MarkDeliveredInputSerializer(serializers.Serializer):
    cash_collected = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0)
    receiver_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    receiver_signature = serializers.CharField(required=False, allow_blank=True)
    delivery_photo = serializers.FileField(required=False, allow_null=True)
    latitude = serializers.DecimalField(max_digits=10, decimal_places=7, required=False, allow_null=True)
    longitude = serializers.DecimalField(max_digits=10, decimal_places=7, required=False, allow_null=True)


class MarkNDRInputSerializer(serializers.Serializer):
    ndr_reason = serializers.ChoiceField(choices=NDRReason.choices, required=True)
    ndr_notes = serializers.CharField(required=False, allow_blank=True)
    latitude = serializers.DecimalField(max_digits=10, decimal_places=7, required=False, allow_null=True)
    longitude = serializers.DecimalField(max_digits=10, decimal_places=7, required=False, allow_null=True)
