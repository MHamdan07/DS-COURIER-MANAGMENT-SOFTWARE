from rest_framework import serializers

from apps.tracking.models import (
    DeviceStatus,
    Geofence,
    GeofenceEvent,
    RouteCorridorPoint,
    TelemetryPoint,
)


class DeviceStatusSerializer(serializers.ModelSerializer):
    device_id = serializers.CharField(source="tracker_device.device_id", read_only=True)
    serial_number = serializers.CharField(source="tracker_device.serial_number", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    vehicle_plate = serializers.CharField(source="vehicle.plate_number", read_only=True)
    latitude = serializers.DecimalField(source="vehicle.last_latitude", max_digits=9, decimal_places=6, read_only=True, allow_null=True)
    longitude = serializers.DecimalField(source="vehicle.last_longitude", max_digits=9, decimal_places=6, read_only=True, allow_null=True)

    class Meta:
        model = DeviceStatus
        fields = [
            "id",
            "tracker_device",
            "device_id",
            "serial_number",
            "vehicle",
            "vehicle_unit_no",
            "vehicle_plate",
            "latitude",
            "longitude",
            "last_communication_at",
            "vehicle_status",
            "movement_status",
            "ignition_on",
            "engine_status",
            "speed_kmh",
            "device_health",
            "is_offline",
            "idle_since",
            "updated_at",
        ]
        read_only_fields = fields


class TelemetryPointSerializer(serializers.ModelSerializer):
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    device_id = serializers.CharField(source="tracker_device.device_id", read_only=True)

    class Meta:
        model = TelemetryPoint
        fields = [
            "id",
            "tracker_device",
            "device_id",
            "vehicle",
            "vehicle_unit_no",
            "trip",
            "recorded_at",
            "received_at",
            "latitude",
            "longitude",
            "speed_kmh",
            "ignition_on",
            "engine_status",
            "movement_status",
        ]
        read_only_fields = fields


class GeofenceSerializer(serializers.ModelSerializer):
    location_name = serializers.CharField(source="location.name", read_only=True)

    class Meta:
        model = Geofence
        fields = [
            "id",
            "company",
            "name",
            "location",
            "location_name",
            "shape_type",
            "center_latitude",
            "center_longitude",
            "radius_m",
            "polygon_coordinates",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        shape_type = attrs.get("shape_type", getattr(self.instance, "shape_type", None))
        if shape_type == "circle":
            center_lat = attrs.get(
                "center_latitude", getattr(self.instance, "center_latitude", None)
            )
            center_lon = attrs.get(
                "center_longitude", getattr(self.instance, "center_longitude", None)
            )
            radius = attrs.get("radius_m", getattr(self.instance, "radius_m", None))
            if center_lat is None or center_lon is None or radius is None:
                raise serializers.ValidationError(
                    "Circle geofence requires center_latitude, center_longitude, and radius_m."
                )
            if radius <= 0:
                raise serializers.ValidationError("radius_m must be greater than 0.")
        elif shape_type == "polygon":
            coords = attrs.get(
                "polygon_coordinates", getattr(self.instance, "polygon_coordinates", None)
            )
            if not coords or not isinstance(coords, list) or len(coords) < 3:
                raise serializers.ValidationError(
                    "Polygon geofence requires polygon_coordinates list of at least 3 points."
                )
        return attrs


class GeofenceEventSerializer(serializers.ModelSerializer):
    geofence_name = serializers.CharField(source="geofence.name", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    trip_no = serializers.CharField(source="trip.trip_no", read_only=True)

    class Meta:
        model = GeofenceEvent
        fields = [
            "id",
            "geofence",
            "geofence_name",
            "vehicle",
            "vehicle_unit_no",
            "trip",
            "trip_no",
            "event_type",
            "occurred_at",
            "latitude",
            "longitude",
            "created_at",
        ]
        read_only_fields = fields


class RouteCorridorPointSerializer(serializers.ModelSerializer):
    class Meta:
        model = RouteCorridorPoint
        fields = [
            "id",
            "route",
            "sequence_no",
            "latitude",
            "longitude",
            "corridor_width_m",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_corridor_width_m(self, value):
        if value <= 0:
            raise serializers.ValidationError("corridor_width_m must be positive.")
        return value

    def validate_sequence_no(self, value):
        if value < 1:
            raise serializers.ValidationError("sequence_no must be at least 1.")
        return value
