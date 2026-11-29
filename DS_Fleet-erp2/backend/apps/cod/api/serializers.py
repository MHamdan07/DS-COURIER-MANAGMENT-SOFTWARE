from rest_framework import serializers
from apps.cod.models import MerchantPayout, MerchantPayoutItem, RiderCashSettlement


class RiderCashSettlementSerializer(serializers.ModelSerializer):
    runsheet_no = serializers.CharField(source="runsheet.runsheet_no", read_only=True)
    rider_name = serializers.SerializerMethodField()
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = RiderCashSettlement
        fields = [
            "id",
            "runsheet",
            "runsheet_no",
            "rider_name",
            "branch_name",
            "expected_cash",
            "received_cash",
            "shortage_amount",
            "settled_at",
            "notes",
        ]

    def get_rider_name(self, obj):
        rider = obj.runsheet.rider
        return getattr(rider, "full_name", None) or rider.username


class SettleRunsheetInputSerializer(serializers.Serializer):
    runsheet_id = serializers.CharField(required=True)
    physical_cash_received = serializers.DecimalField(max_digits=12, decimal_places=2, required=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class MerchantPayoutItemSerializer(serializers.ModelSerializer):
    tracking_number = serializers.CharField(source="parcel.tracking_number", read_only=True)

    class Meta:
        model = MerchantPayoutItem
        fields = [
            "id",
            "tracking_number",
            "cod_amount",
            "freight_charge",
            "cod_fee",
            "return_charge",
            "net_amount",
        ]


class MerchantPayoutSerializer(serializers.ModelSerializer):
    merchant_name = serializers.CharField(source="merchant.name", read_only=True)
    items = MerchantPayoutItemSerializer(many=True, read_only=True)

    class Meta:
        model = MerchantPayout
        fields = [
            "id",
            "payout_no",
            "merchant",
            "merchant_name",
            "gross_cod_amount",
            "total_freight_charges",
            "total_cod_fees",
            "total_return_charges",
            "net_payable_amount",
            "parcel_count",
            "status",
            "bank_reference",
            "paid_at",
            "financial_posting_id",
            "created_at",
            "items",
        ]


class GeneratePayoutInputSerializer(serializers.Serializer):
    merchant_id = serializers.CharField(required=True)
    bank_reference = serializers.CharField(required=False, allow_blank=True, max_length=100)
