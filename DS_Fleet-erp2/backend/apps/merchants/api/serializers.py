from decimal import Decimal
from rest_framework import serializers
from apps.merchants.models import MerchantProfile
from apps.courier.models import Parcel


class MerchantProfileSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    origin_branch_name = serializers.CharField(source="default_origin_branch.name", read_only=True, default=None)

    class Meta:
        model = MerchantProfile
        fields = [
            "id",
            "brand_name",
            "customer",
            "customer_name",
            "api_key",
            "webhook_url",
            "default_origin_branch",
            "origin_branch_name",
            "bank_name",
            "bank_account_title",
            "bank_account_number",
            "bank_iban",
            "payout_frequency",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "api_key", "customer", "created_at"]


class StoreOrderCreateSerializer(serializers.Serializer):
    order_ref = serializers.CharField(max_length=100, required=False, allow_blank=True)
    consignee_name = serializers.CharField(max_length=150, required=True)
    consignee_phone = serializers.CharField(max_length=30, required=True)
    consignee_address = serializers.CharField(required=True)
    destination_city = serializers.CharField(max_length=100, required=True, help_text="City name or UUID")
    destination_zone = serializers.CharField(max_length=100, required=False, allow_blank=True)
    weight_kg = serializers.DecimalField(max_digits=8, decimal_places=3, default=Decimal("0.500"))
    length_cm = serializers.DecimalField(max_digits=6, decimal_places=1, default=Decimal("15.0"))
    width_cm = serializers.DecimalField(max_digits=6, decimal_places=1, default=Decimal("15.0"))
    height_cm = serializers.DecimalField(max_digits=6, decimal_places=1, default=Decimal("10.0"))
    cod_amount = serializers.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    special_instructions = serializers.CharField(required=False, allow_blank=True)


class BulkUploadResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    created_count = serializers.IntegerField()
    total_cod_amount = serializers.FloatField()
    tracking_numbers = serializers.ListField(child=serializers.CharField())
    errors = serializers.ListField(child=serializers.CharField())
