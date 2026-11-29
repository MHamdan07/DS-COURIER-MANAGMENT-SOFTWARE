from decimal import Decimal
from rest_framework import serializers
from apps.courier.models import Parcel, ParcelTrackingEvent, CourierTariff
from apps.masterdata.models import City, Customer
from apps.platform.models import Branch


class ParcelTrackingEventSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True, default=None)

    class Meta:
        model = ParcelTrackingEvent
        fields = [
            "id",
            "status",
            "location_name",
            "notes",
            "created_by_name",
            "created_at",
        ]


class ParcelDetailSerializer(serializers.ModelSerializer):
    origin_branch_name = serializers.CharField(source="origin_branch.name", read_only=True)
    destination_city_name = serializers.CharField(source="destination_city.name", read_only=True)
    shipper_name = serializers.CharField(source="shipper.name", read_only=True)
    tracking_events = ParcelTrackingEventSerializer(many=True, read_only=True)

    class Meta:
        model = Parcel
        fields = [
            "id",
            "tracking_number",
            "merchant_reference_no",
            "company",
            "origin_branch",
            "origin_branch_name",
            "destination_city",
            "destination_city_name",
            "destination_branch",
            "shipper",
            "shipper_name",
            "consignee_name",
            "consignee_phone",
            "consignee_alternate_phone",
            "consignee_address",
            "destination_zone",
            "parcel_type",
            "pieces",
            "actual_weight_kg",
            "length_cm",
            "width_cm",
            "height_cm",
            "volumetric_weight_kg",
            "chargeable_weight_kg",
            "cod_amount",
            "delivery_fee",
            "cod_fee",
            "total_charges",
            "status",
            "payment_status",
            "delivery_attempts",
            "special_instructions",
            "tracking_events",
            "created_at",
            "updated_at",
        ]


class ParcelBookingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Parcel
        fields = [
            "origin_branch",
            "destination_city",
            "shipper",
            "merchant_reference_no",
            "consignee_name",
            "consignee_phone",
            "consignee_alternate_phone",
            "consignee_address",
            "destination_zone",
            "parcel_type",
            "pieces",
            "actual_weight_kg",
            "length_cm",
            "width_cm",
            "height_cm",
            "cod_amount",
            "special_instructions",
        ]

    def validate_consignee_phone(self, value):
        cleaned = value.strip().replace("-", "").replace(" ", "")
        if len(cleaned) < 10:
            raise serializers.ValidationError("Phone number must have at least 10 digits.")
        return cleaned


class TariffQuoteRequestSerializer(serializers.Serializer):
    origin_city = serializers.UUIDField(required=True)
    destination_city = serializers.UUIDField(required=True)
    actual_weight_kg = serializers.DecimalField(max_digits=8, decimal_places=3, default=Decimal("0.500"))
    length_cm = serializers.DecimalField(max_digits=6, decimal_places=1, default=Decimal("15.0"))
    width_cm = serializers.DecimalField(max_digits=6, decimal_places=1, default=Decimal("15.0"))
    height_cm = serializers.DecimalField(max_digits=6, decimal_places=1, default=Decimal("10.0"))
    cod_amount = serializers.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))


class TariffQuoteResponseSerializer(serializers.Serializer):
    actual_weight_kg = serializers.FloatField()
    volumetric_weight_kg = serializers.FloatField()
    chargeable_weight_kg = serializers.FloatField()
    delivery_fee = serializers.FloatField()
    cod_fee = serializers.FloatField()
    total_charges = serializers.FloatField()
    tariff_name = serializers.CharField()
