from decimal import Decimal
from rest_framework import serializers
from apps.masterdata.models import Route
from apps.operations.models import (
    ChargeSource,
    ChargeType,
    CommunicationChannel,
    CommunicationParty,
    Dispatch,
    DispatchStatus,
    ExceptionDetectedBy,
    ExceptionSourceModule,
    ExceptionStatus,
    ExceptionType,
    Job,
    JobCharge,
    JobCommunication,
    JobStatus,
    OperationException,
    ReadingSource,
    RRR,
    RRRLine,
    RRRPriority,
    RRRStatus,
    Trip,
    TripEvent,
    TripEventSource,
    TripEventType,
    TripReading,
    TripReadingType,
    TripStatus,
)


class RRRLineSerializer(serializers.ModelSerializer):
    vehicle_type_name = serializers.CharField(source="vehicle_type.name", read_only=True)

    class Meta:
        model = RRRLine
        fields = [
            "id",
            "rrr",
            "vehicle_type",
            "vehicle_type_name",
            "quantity",
            "driver_required",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class RRRSerializer(serializers.ModelSerializer):
    lines = RRRLineSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    pickup_location_name = serializers.CharField(source="pickup_location.name", read_only=True)
    destination_location_name = serializers.CharField(source="destination_location.name", read_only=True)

    class Meta:
        model = RRR
        fields = [
            "id",
            "company",
            "branch",
            "rrr_no",
            "request_date",
            "customer",
            "customer_name",
            "requesting_department",
            "pickup_location",
            "pickup_location_name",
            "destination_location",
            "destination_location_name",
            "route",
            "loading_information",
            "unloading_information",
            "required_at",
            "required_delivery_at",
            "priority",
            "special_instructions",
            "contract",
            "customer_reference",
            "status",
            "lines",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "rrr_no", "status", "created_at", "updated_at"]
        extra_kwargs = {
            "contract": {"required": False, "allow_null": True},
            "route": {"required": False, "allow_null": True},
            "requesting_department": {"required": False, "allow_null": True, "allow_blank": True},
            "loading_information": {"required": False, "allow_null": True, "allow_blank": True},
            "unloading_information": {"required": False, "allow_null": True, "allow_blank": True},
            "special_instructions": {"required": False, "allow_null": True, "allow_blank": True},
            "customer_reference": {"required": False, "allow_null": True, "allow_blank": True},
            "required_delivery_at": {"required": False, "allow_null": True},
        }

    def validate(self, attrs):
        pickup = attrs.get("pickup_location") or (self.instance.pickup_location if self.instance else None)
        destination = attrs.get("destination_location") or (self.instance.destination_location if self.instance else None)
        route = attrs.get("route") if "route" in attrs else (self.instance.route if self.instance else None)
        if route and pickup and destination:
            if route.origin_location_id != pickup.id or route.destination_location_id != destination.id:
                raise serializers.ValidationError({
                    "route": "Selected route does not match pickup and destination locations (direction matters)."
                })
        return attrs


class JobChargeSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobCharge
        fields = [
            "id",
            "job",
            "rate_card_line",
            "charge_type",
            "description",
            "quantity",
            "rate",
            "amount",
            "source",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "amount", "created_at", "updated_at"]
        extra_kwargs = {
            "rate_card_line": {"required": False, "allow_null": True},
            "description": {"required": False, "allow_null": True, "allow_blank": True},
        }


class JobCommunicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobCommunication
        fields = [
            "id",
            "job",
            "channel",
            "party",
            "summary",
            "occurred_at",
            "recorded_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class JobSerializer(serializers.ModelSerializer):
    rrr_no = serializers.CharField(source="rrr.rrr_no", read_only=True)
    charges = JobChargeSerializer(many=True, read_only=True)
    communications = JobCommunicationSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    pickup_location_name = serializers.CharField(source="pickup_location.name", read_only=True)
    delivery_location_name = serializers.CharField(source="delivery_location.name", read_only=True)
    total_charges = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "company",
            "branch",
            "job_no",
            "rrr",
            "rrr_no",
            "rrr_line",
            "customer",
            "customer_name",
            "contract",
            "route",
            "pickup_location",
            "pickup_location_name",
            "delivery_location",
            "delivery_location_name",
            "scheduled_pickup_at",
            "scheduled_delivery_at",
            "status",
            "charges",
            "communications",
            "total_charges",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "job_no", "status", "created_at", "updated_at"]
        extra_kwargs = {
            "contract": {"required": False, "allow_null": True},
            "route": {"required": False, "allow_null": True},
            "scheduled_pickup_at": {"required": False, "allow_null": True},
            "scheduled_delivery_at": {"required": False, "allow_null": True},
        }

    def get_total_charges(self, obj) -> str:
        total = sum(c.amount for c in obj.charges.all()) or Decimal("0.00")
        return str(total)


class DispatchSerializer(serializers.ModelSerializer):
    job_no = serializers.CharField(source="job.job_no", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    trailer_unit_no = serializers.CharField(source="trailer.unit_no", read_only=True)
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)

    class Meta:
        model = Dispatch
        fields = [
            "id",
            "job",
            "job_no",
            "vehicle",
            "vehicle_unit_no",
            "trailer",
            "trailer_unit_no",
            "driver",
            "driver_name",
            "planned_departure_at",
            "eta_at",
            "status",
            "authorized_by",
            "confirmed_at",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "authorized_by", "confirmed_at", "is_active", "created_at", "updated_at"]
        extra_kwargs = {
            "trailer": {"required": False, "allow_null": True},
            "driver": {"required": False, "allow_null": True},
            "eta_at": {"required": False, "allow_null": True},
        }


class TripReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = TripReading
        fields = [
            "id",
            "trip",
            "reading_type",
            "value",
            "source",
            "captured_at",
            "captured_by",
            "is_accepted",
            "override_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "is_accepted", "created_at", "updated_at"]
        extra_kwargs = {
            "override_reason": {"required": False, "allow_null": True, "allow_blank": True},
        }


class TripEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TripEvent
        fields = [
            "id",
            "trip",
            "event_type",
            "from_status",
            "to_status",
            "occurred_at",
            "source",
            "recorded_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {
            "from_status": {"required": False, "allow_null": True, "allow_blank": True},
            "to_status": {"required": False, "allow_null": True, "allow_blank": True},
        }


class TripSerializer(serializers.ModelSerializer):
    job_no = serializers.CharField(source="job.job_no", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)
    origin_city = serializers.CharField(source="start_location.city", read_only=True, default="")
    destination_city = serializers.CharField(source="end_location.city", read_only=True, default="")
    origin = serializers.CharField(source="start_location.name", read_only=True, default="")
    destination = serializers.CharField(source="end_location.name", read_only=True, default="")
    planned_departure_at = serializers.DateTimeField(source="dispatch.planned_departure_at", read_only=True, default=None)
    planned_delivery_at = serializers.DateTimeField(source="dispatch.eta_at", read_only=True, default=None)
    scheduled_pickup_at = serializers.DateTimeField(source="job.scheduled_pickup_at", read_only=True, default=None)
    scheduled_delivery_at = serializers.DateTimeField(source="job.scheduled_delivery_at", read_only=True, default=None)
    readings = TripReadingSerializer(many=True, read_only=True)
    events = TripEventSerializer(many=True, read_only=True)

    class Meta:
        model = Trip
        fields = [
            "id",
            "company",
            "branch",
            "trip_no",
            "job",
            "job_no",
            "dispatch",
            "vehicle",
            "vehicle_unit_no",
            "trailer",
            "driver",
            "driver_name",
            "route",
            "origin_city",
            "destination_city",
            "origin",
            "destination",
            "status",
            "start_at",
            "arrived_at",
            "delivered_at",
            "end_at",
            "planned_departure_at",
            "planned_delivery_at",
            "scheduled_pickup_at",
            "scheduled_delivery_at",
            "start_location",
            "end_location",
            "start_odometer_km",
            "end_odometer_km",
            "distance_km",
            "tracker_distance_km",
            "verified_by",
            "verified_at",
            "financially_closed_at",
            "notes",
            "readings",
            "events",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "trip_no",
            "vehicle_unit_no",
            "driver_name",
            "origin_city",
            "destination_city",
            "origin",
            "destination",
            "status",
            "distance_km",
            "verified_by",
            "verified_at",
            "financially_closed_at",
            "planned_departure_at",
            "planned_delivery_at",
            "scheduled_pickup_at",
            "scheduled_delivery_at",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "trailer": {"required": False, "allow_null": True},
            "driver": {"required": False, "allow_null": True},
            "route": {"required": False, "allow_null": True},
            "start_at": {"required": False, "allow_null": True},
            "arrived_at": {"required": False, "allow_null": True},
            "delivered_at": {"required": False, "allow_null": True},
            "end_at": {"required": False, "allow_null": True},
            "start_location": {"required": False, "allow_null": True},
            "end_location": {"required": False, "allow_null": True},
            "start_odometer_km": {"required": False, "allow_null": True},
            "end_odometer_km": {"required": False, "allow_null": True},
            "tracker_distance_km": {"required": False, "allow_null": True},
            "notes": {"required": False, "allow_null": True, "allow_blank": True},
        }


class OperationExceptionSerializer(serializers.ModelSerializer):
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True, allow_null=True)
    vehicle_plate = serializers.CharField(source="vehicle.registration_no", read_only=True, allow_null=True)
    driver_name = serializers.CharField(source="driver.full_name", read_only=True, allow_null=True)
    job_no = serializers.CharField(source="job.job_no", read_only=True, allow_null=True)
    trip_no = serializers.CharField(source="trip.trip_no", read_only=True, allow_null=True)
    source_entity_number = serializers.SerializerMethodField()
    source_entity_label = serializers.SerializerMethodField()

    class Meta:
        model = OperationException
        fields = [
            "id",
            "company",
            "branch",
            "exception_type",
            "source_module",
            "vehicle",
            "vehicle_unit_no",
            "vehicle_plate",
            "driver",
            "driver_name",
            "job",
            "job_no",
            "trip",
            "trip_no",
            "source_entity_type",
            "source_entity_label",
            "source_entity_id",
            "source_entity_number",
            "detected_by",
            "detected_at",
            "status",
            "resolved_by",
            "resolution_note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "resolved_by", "detected_at", "created_at", "updated_at"]
        extra_kwargs = {
            "branch": {"required": False, "allow_null": True},
            "vehicle": {"required": False, "allow_null": True},
            "driver": {"required": False, "allow_null": True},
            "job": {"required": False, "allow_null": True},
            "trip": {"required": False, "allow_null": True},
            "source_entity_type": {"required": False, "allow_null": True, "allow_blank": True},
            "source_entity_id": {"required": False, "allow_null": True},
            "resolution_note": {"required": False, "allow_null": True, "allow_blank": True},
        }

    def get_source_entity_number(self, obj):
        if not obj.source_entity_type or not obj.source_entity_id:
            return None
        from apps.platform.services.approval_service import get_document_display_info
        _, doc_no = get_document_display_info(obj.source_entity_type, obj.source_entity_id)
        return doc_no or str(obj.source_entity_id)[:8]

    def get_source_entity_label(self, obj):
        if not obj.source_entity_type:
            return None
        from apps.platform.services.approval_service import DOCUMENT_TYPE_LABELS
        return DOCUMENT_TYPE_LABELS.get(obj.source_entity_type, obj.source_entity_type.replace("_", " ").title())


# ====================================================================
# Action Request Serializers
# ====================================================================

class RRRLineInputSerializer(serializers.Serializer):
    vehicle_type_id = serializers.UUIDField(required=True)
    quantity = serializers.IntegerField(required=False, default=1, min_value=1)
    driver_required = serializers.BooleanField(required=False, default=True)


class CreateRRRSerializer(serializers.Serializer):
    company_id = serializers.UUIDField(required=True)
    branch_id = serializers.UUIDField(required=True)
    customer_id = serializers.UUIDField(required=True)
    pickup_location_id = serializers.UUIDField(required=True)
    destination_location_id = serializers.UUIDField(required=True)
    required_at = serializers.DateTimeField(required=True)
    required_delivery_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    route_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    priority = serializers.ChoiceField(choices=RRRPriority.choices, default=RRRPriority.NORMAL)
    special_instructions = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    contract_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    customer_reference = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    requesting_department = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    loading_information = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    unloading_information = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    lines = RRRLineInputSerializer(many=True, required=False, default=list)

    def validate(self, attrs):
        route_id = attrs.get("route_id")
        pickup_id = attrs.get("pickup_location_id")
        dest_id = attrs.get("destination_location_id")
        company_id = attrs.get("company_id")
        if route_id and pickup_id and dest_id:
            route = Route.objects.filter(id=route_id, company_id=company_id).first()
            if route and (str(route.origin_location_id) != str(pickup_id) or str(route.destination_location_id) != str(dest_id)):
                raise serializers.ValidationError({
                    "route_id": "Selected route does not match pickup and destination locations (direction matters)."
                })
        return attrs


class UpdateJobDetailsSerializer(serializers.Serializer):
    route_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    pickup_location_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    delivery_location_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    scheduled_pickup_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    scheduled_delivery_at = serializers.DateTimeField(required=False, allow_null=True, default=None)


class AddJobChargeSerializer(serializers.Serializer):
    charge_type = serializers.ChoiceField(choices=ChargeType.choices)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    rate = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.00"))
    description = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)


class RecordJobCommunicationSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=CommunicationChannel.choices)
    party = serializers.ChoiceField(choices=CommunicationParty.choices)
    summary = serializers.CharField(required=True)


class PlanDispatchSerializer(serializers.Serializer):
    job_id = serializers.UUIDField(required=True)
    vehicle_id = serializers.UUIDField(required=True)
    planned_departure_at = serializers.DateTimeField(required=True)
    trailer_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    driver_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    eta_at = serializers.DateTimeField(required=False, allow_null=True, default=None)


class CancelDispatchSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)


class TransitionTripStatusSerializer(serializers.Serializer):
    to_status = serializers.ChoiceField(choices=TripStatus.choices)
    occurred_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    note = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)


class RecordTripReadingSerializer(serializers.Serializer):
    reading_type = serializers.ChoiceField(choices=TripReadingType.choices)
    value = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.000"))
    source = serializers.ChoiceField(choices=ReadingSource.choices, default=ReadingSource.MANUAL)
    override_reason = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)


class ResolveExceptionSerializer(serializers.Serializer):
    resolution_note = serializers.CharField(required=True)
