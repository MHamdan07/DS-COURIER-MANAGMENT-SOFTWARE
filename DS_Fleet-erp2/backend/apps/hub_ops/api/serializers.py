from rest_framework import serializers
from apps.hub_ops.models import Bag, BagItem, Manifest, ManifestItem
from apps.courier.api.serializers import ParcelDetailSerializer as ParcelSerializer


class BagItemSerializer(serializers.ModelSerializer):
    parcel_details = ParcelSerializer(source="parcel", read_only=True)
    tracking_number = serializers.CharField(source="parcel.tracking_number", read_only=True)
    consignee_name = serializers.CharField(source="parcel.consignee_name", read_only=True)
    destination_city_name = serializers.CharField(source="parcel.destination_city.name", read_only=True)
    chargeable_weight_kg = serializers.DecimalField(source="parcel.chargeable_weight_kg", max_digits=8, decimal_places=3, read_only=True)
    cod_amount = serializers.DecimalField(source="parcel.cod_amount", max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = BagItem
        fields = [
            "id",
            "parcel",
            "tracking_number",
            "consignee_name",
            "destination_city_name",
            "chargeable_weight_kg",
            "cod_amount",
            "scanned_at",
            "is_received",
            "parcel_details",
        ]


class BagSerializer(serializers.ModelSerializer):
    origin_branch_name = serializers.CharField(source="origin_branch.name", read_only=True)
    destination_branch_name = serializers.CharField(source="destination_branch.name", read_only=True)
    items = BagItemSerializer(many=True, read_only=True)

    class Meta:
        model = Bag
        fields = [
            "id",
            "bag_number",
            "seal_number",
            "origin_branch",
            "origin_branch_name",
            "destination_branch",
            "destination_branch_name",
            "status",
            "total_parcels",
            "total_weight_kg",
            "sealed_at",
            "received_at",
            "debagged_at",
            "created_at",
            "items",
        ]
        read_only_fields = ["bag_number", "status", "total_parcels", "total_weight_kg", "sealed_at", "received_at", "debagged_at"]


class BagCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bag
        fields = ["destination_branch"]


class BagScanInputSerializer(serializers.Serializer):
    tracking_number = serializers.CharField(required=True, max_length=50)


class BagSealInputSerializer(serializers.Serializer):
    seal_number = serializers.CharField(required=True, max_length=50)


class DebagInputSerializer(serializers.Serializer):
    scanned_tracking_numbers = serializers.ListField(
        child=serializers.CharField(max_length=50),
        allow_empty=False,
    )


class ManifestItemSerializer(serializers.ModelSerializer):
    bag_number = serializers.CharField(source="bag.bag_number", read_only=True, default=None)
    bag_total_parcels = serializers.IntegerField(source="bag.total_parcels", read_only=True, default=None)
    bag_total_weight_kg = serializers.DecimalField(source="bag.total_weight_kg", max_digits=10, decimal_places=3, read_only=True, default=None)
    loose_parcel_cn = serializers.CharField(source="loose_parcel.tracking_number", read_only=True, default=None)

    class Meta:
        model = ManifestItem
        fields = [
            "id",
            "bag",
            "bag_number",
            "bag_total_parcels",
            "bag_total_weight_kg",
            "loose_parcel",
            "loose_parcel_cn",
            "scanned_at",
            "is_received",
            "discrepancy_note",
        ]


class ManifestSerializer(serializers.ModelSerializer):
    origin_branch_name = serializers.CharField(source="origin_branch.name", read_only=True)
    destination_branch_name = serializers.CharField(source="destination_branch.name", read_only=True)
    items = ManifestItemSerializer(many=True, read_only=True)

    class Meta:
        model = Manifest
        fields = [
            "id",
            "manifest_number",
            "origin_branch",
            "origin_branch_name",
            "destination_branch",
            "destination_branch_name",
            "vehicle_number",
            "driver_name",
            "driver_phone",
            "container_seal_number",
            "status",
            "total_bags",
            "total_parcels",
            "total_weight_kg",
            "dispatched_at",
            "received_at",
            "remarks",
            "created_at",
            "items",
        ]
        read_only_fields = [
            "manifest_number",
            "status",
            "total_bags",
            "total_parcels",
            "total_weight_kg",
            "dispatched_at",
            "received_at",
        ]


class CreateManifestInputSerializer(serializers.Serializer):
    destination_branch_id = serializers.CharField(required=True)
    vehicle_number = serializers.CharField(required=True, max_length=50)
    driver_name = serializers.CharField(required=True, max_length=100)
    driver_phone = serializers.CharField(required=True, max_length=30)
    container_seal_number = serializers.CharField(required=False, allow_blank=True, max_length=50)
    bag_ids = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    remarks = serializers.CharField(required=False, allow_blank=True)
