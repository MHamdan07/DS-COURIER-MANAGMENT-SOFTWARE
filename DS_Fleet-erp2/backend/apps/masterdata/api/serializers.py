from decimal import Decimal
from django.db import transaction
from rest_framework import serializers
from apps.masterdata.models import (
    City,
    Contract,
    Customer,
    CustomerContact,
    Document,
    DocumentType,
    Driver,
    DriverAssignment,
    DriverLicense,
    Incident,
    Location,
    RateCard,
    RateCardLine,
    Route,
    TrackerDevice,
    Vehicle,
    VehicleAttachment,
    VehicleType,
    Vendor,
    ATTACHMENT_CHANGE_TYPE_CHOICES,
    VEHICLE_STATUS_CHOICES,
)


class VehicleTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleType
        fields = ["id", "code", "name", "category", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class CitySerializer(serializers.ModelSerializer):
    class Meta:
        model = City
        fields = ["id", "name", "province", "country", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class VendorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vendor
        fields = [
            "id",
            "company",
            "vendor_code",
            "name",
            "vendor_type",
            "phone",
            "oracle_vendor_ref",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class VendorLookupSerializer(serializers.ModelSerializer):
    """Lightweight serializer for operational dropdown lookups (fuel, maintenance, expenses)."""
    class Meta:
        model = Vendor
        fields = ["id", "name", "vendor_type", "vendor_code"]
        read_only_fields = ["id", "name", "vendor_type", "vendor_code"]


class DocumentTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentType
        fields = [
            "id",
            "code",
            "name",
            "applies_to",
            "requires_expiry",
            "alert_days_before",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DocumentSerializer(serializers.ModelSerializer):
    document_type_code = serializers.CharField(source="document_type.code", read_only=True)
    document_type_name = serializers.CharField(source="document_type.name", read_only=True)

    class Meta:
        model = Document
        fields = [
            "id",
            "company",
            "document_type",
            "document_type_code",
            "document_type_name",
            "entity_type",
            "entity_id",
            "document_no",
            "issue_date",
            "expiry_date",
            "file_url",
            "file_name",
            "status",
            "uploaded_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_at", "updated_at"]


class TrackerDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = TrackerDevice
        fields = [
            "id",
            "company",
            "device_id",
            "provider",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class VehicleSerializer(serializers.ModelSerializer):
    vehicle_type_code = serializers.CharField(source="vehicle_type.code", read_only=True)
    vehicle_type_name = serializers.CharField(source="vehicle_type.name", read_only=True)
    vehicle_type_category = serializers.CharField(source="vehicle_type.category", read_only=True)
    home_branch_code = serializers.CharField(source="home_branch.code", read_only=True)
    latest_odometer_km = serializers.DecimalField(source="current_odometer_km", max_digits=12, decimal_places=1, read_only=True)

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "company",
            "home_branch",
            "home_branch_code",
            "vehicle_type",
            "vehicle_type_code",
            "vehicle_type_name",
            "vehicle_type_category",
            "unit_no",
            "registration_no",
            "manufacturer",
            "model",
            "year",
            "capacity",
            "engine_no",
            "fuel_type",
            "ownership_status",
            "owner_vendor",
            "monthly_rent",
            "tracker_device",
            "current_odometer_km",
            "latest_odometer_km",
            "current_status",
            "last_latitude",
            "last_longitude",
            "last_location_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "current_odometer_km", "latest_odometer_km"]


class VehicleAttachmentSerializer(serializers.ModelSerializer):
    prime_mover_unit_no = serializers.CharField(source="prime_mover.unit_no", read_only=True)
    trailer_unit_no = serializers.CharField(source="trailer.unit_no", read_only=True)
    trailer_type_name = serializers.CharField(source="trailer.vehicle_type.name", read_only=True)

    class Meta:
        model = VehicleAttachment
        fields = [
            "id",
            "prime_mover",
            "prime_mover_unit_no",
            "trailer",
            "trailer_unit_no",
            "trailer_type_name",
            "attached_at",
            "detached_at",
            "change_type",
            "reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DriverSerializer(serializers.ModelSerializer):
    home_branch_code = serializers.CharField(source="home_branch.code", read_only=True)

    class Meta:
        model = Driver
        fields = [
            "id",
            "company",
            "home_branch",
            "home_branch_code",
            "user",
            "employee_code",
            "full_name",
            "cnic",
            "phone",
            "address",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_validators(self):
        validators = super().get_validators()
        return [
            v for v in validators
            if not (getattr(v, "fields", None) and set(v.fields) == {"company", "cnic"})
        ]

    def validate_cnic(self, value):
        if value:
            import re
            val = value.strip()
            if not re.match(r"^\d{5}-\d{7}-\d{1}$", val):
                raise serializers.ValidationError("CNIC must follow the format 12345-1234567-1.")
            return val
        return value

    def validate(self, attrs):
        cnic = attrs.get("cnic")
        company = attrs.get("company") or (self.instance.company if self.instance else None)
        if cnic and company:
            qs = Driver.objects.filter(company=company, cnic=cnic)
            if self.instance:
                qs = qs.exclude(id=self.instance.id)
            if qs.exists():
                raise serializers.ValidationError({"cnic": "A driver with this CNIC already exists in this company."})
        return super().validate(attrs)


class DriverLookupSerializer(serializers.ModelSerializer):
    """Lightweight serializer for operational dropdown lookups (dispatch, trip, fuel, expense)."""
    home_branch_code = serializers.CharField(source="home_branch.code", read_only=True)

    class Meta:
        model = Driver
        fields = [
            "id",
            "full_name",
            "employee_code",
            "status",
            "home_branch",
            "home_branch_code",
        ]


class DriverLicenseSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)

    class Meta:
        model = DriverLicense
        fields = [
            "id",
            "driver",
            "driver_name",
            "license_no",
            "license_class",
            "issue_date",
            "expiry_date",
            "is_current",
            "document",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DriverAssignmentSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)

    class Meta:
        model = DriverAssignment
        fields = [
            "id",
            "driver",
            "driver_name",
            "vehicle",
            "vehicle_unit_no",
            "assigned_from",
            "assigned_to",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class CustomerContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerContact
        fields = [
            "id",
            "customer",
            "name",
            "contact_role",
            "phone",
            "email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class CustomerSerializer(serializers.ModelSerializer):
    contacts = CustomerContactSerializer(many=True, read_only=True)
    currency_code = serializers.CharField(source="currency.code", read_only=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "company",
            "owner_branch",
            "customer_code",
            "name",
            "tax_registration_no",
            "ntn",
            "strn",
            "cnic",
            "credit_limit",
            "payment_terms_days",
            "currency",
            "currency_code",
            "billing_cycle",
            "default_tax_code",
            "oracle_customer_ref",
            "status",
            "contacts",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "currency_code"]

    def validate_ntn(self, value):
        from core.validators import validate_ntn
        return validate_ntn(value)

    def validate_strn(self, value):
        from core.validators import validate_strn
        return validate_strn(value)

    def get_validators(self):
        validators = super().get_validators()
        return [
            v for v in validators
            if not (getattr(v, "fields", None) and set(v.fields) == {"company", "cnic"})
        ]

    def validate_cnic(self, value):
        from core.validators import validate_cnic
        return validate_cnic(value)

    def validate(self, attrs):
        if not attrs.get("currency") and not getattr(self.instance, "currency", None):
            from apps.platform.models import Currency
            pkr, _ = Currency.objects.get_or_create(
                code="PKR",
                defaults={"name": "Pakistani Rupee", "decimal_places": 2},
            )
            attrs["currency"] = pkr

        # P3: restrict finance fields to customers:finance_fields
        finance_fields = [
            "credit_limit",
            "tax_registration_no",
            "ntn",
            "strn",
            "cnic",
            "default_tax_code",
            "payment_terms_days",
        ]
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        has_finance_perm = False
        if user and user.is_authenticated:
            from core.permissions import can, is_super_admin_user
            has_finance_perm = is_super_admin_user(user) or can(user, "customers:finance_fields")

        if self.instance:
            if not has_finance_perm:
                for f in finance_fields:
                    if f in attrs and attrs[f] != getattr(self.instance, f):
                        raise serializers.ValidationError(
                            {f: "Editing this finance field requires 'customers:finance_fields' permission."}
                        )
        else:
            # Creating new customer
            if not has_finance_perm:
                for f in finance_fields:
                    if f in attrs and attrs[f] not in (None, "", 0):
                        raise serializers.ValidationError(
                            {f: "Setting this finance field requires 'customers:finance_fields' permission."}
                        )
                # When created without finance permission, status is set to pending_finance_review
                attrs["status"] = "pending_finance_review"

        return super().validate(attrs)


class LocationSerializer(serializers.ModelSerializer):
    city_name = serializers.CharField(source="city.name", read_only=True)

    class Meta:
        model = Location
        fields = [
            "id",
            "company",
            "code",
            "location_type",
            "other_location_type",
            "name",
            "customer",
            "branch",
            "vendor",
            "address",
            "city",
            "city_name",
            "latitude",
            "longitude",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        loc_type = attrs.get("location_type") or (self.instance.location_type if self.instance else None)
        other_type = attrs.get("other_location_type") or (self.instance.other_location_type if self.instance else None)
        if loc_type == "other" and not (other_type and other_type.strip()):
            raise serializers.ValidationError({"other_location_type": "Custom text is required when location type is 'Other'."})
        return super().validate(attrs)


class RouteSerializer(serializers.ModelSerializer):
    origin_name = serializers.CharField(source="origin_location.name", read_only=True)
    destination_name = serializers.CharField(source="destination_location.name", read_only=True)

    class Meta:
        model = Route
        fields = [
            "id",
            "company",
            "route_code",
            "name",
            "origin_location",
            "origin_name",
            "destination_location",
            "destination_name",
            "standard_distance_km",
            "standard_duration_hours",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class RateCardLineSerializer(serializers.ModelSerializer):
    vehicle_type_code = serializers.CharField(source="vehicle_type.code", read_only=True)
    vehicle_type_name = serializers.CharField(source="vehicle_type.name", read_only=True)
    route_code = serializers.CharField(source="route.route_code", read_only=True)

    class Meta:
        model = RateCardLine
        fields = [
            "id",
            "rate_card",
            "charge_type",
            "route",
            "route_code",
            "vehicle_type",
            "vehicle_type_code",
            "vehicle_type_name",
            "unit",
            "rate",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class RateCardSerializer(serializers.ModelSerializer):
    lines = RateCardLineSerializer(many=True, read_only=True)

    class Meta:
        model = RateCard
        fields = [
            "id",
            "contract",
            "valid_from",
            "valid_to",
            "status",
            "lines",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_at", "updated_at"]

    def validate(self, attrs):
        contract = attrs.get("contract") or (self.instance.contract if self.instance else None)
        valid_from = attrs.get("valid_from") or (self.instance.valid_from if self.instance else None)
        valid_to = attrs.get("valid_to") if "valid_to" in attrs else (self.instance.valid_to if self.instance else None)

        if valid_to and valid_from and valid_to < valid_from:
            raise serializers.ValidationError({"valid_to": "Valid to date cannot precede valid from date."})

        if contract and valid_from:
            qs = RateCard.objects.filter(contract=contract, valid_from=valid_from)
            if self.instance:
                qs = qs.exclude(id=self.instance.id)
            if qs.exists():
                raise serializers.ValidationError(
                    {"valid_from": "A rate card version with this effective date already exists for this contract."}
                )
        return attrs

    def create(self, validated_data):
        contract = validated_data["contract"]
        valid_from = validated_data["valid_from"]
        with transaction.atomic():
            rate_card = super().create(validated_data)

            # Copy lines only from the previous version of the SAME contract
            previous_card = (
                RateCard.objects.filter(contract=contract, valid_from__lt=valid_from)
                .exclude(id=rate_card.id)
                .order_by("-valid_from", "-created_at")
                .first()
            )
            if not previous_card:
                previous_card = (
                    RateCard.objects.filter(contract=contract, status="active")
                    .exclude(id=rate_card.id)
                    .order_by("-valid_from", "-created_at")
                    .first()
                )

            if previous_card:
                lines_to_create = [
                    RateCardLine(
                        rate_card=rate_card,
                        charge_type=line.charge_type,
                        route=line.route,
                        vehicle_type=line.vehicle_type,
                        unit=line.unit,
                        rate=line.rate,
                    )
                    for line in previous_card.lines.all()
                ]
                if lines_to_create:
                    RateCardLine.objects.bulk_create(lines_to_create)

            return rate_card


class ContractSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    contract_type_display = serializers.CharField(source="get_contract_type_display", read_only=True)
    rate_cards = RateCardSerializer(many=True, read_only=True)

    class Meta:
        model = Contract
        fields = [
            "id",
            "company",
            "customer",
            "customer_name",
            "contract_no",
            "contract_type",
            "contract_type_display",
            "start_date",
            "end_date",
            "status",
            "document",
            "rate_cards",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class IncidentSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(source="driver.full_name", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)

    class Meta:
        model = Incident
        fields = [
            "id",
            "company",
            "incident_type",
            "occurred_at",
            "driver",
            "driver_name",
            "vehicle",
            "vehicle_unit_no",
            "trip",
            "location",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


# Action Serializers

class AttachTrailerActionSerializer(serializers.Serializer):
    trailer_id = serializers.UUIDField(required=True)
    attached_at = serializers.DateTimeField(required=False, default=None)
    change_type = serializers.ChoiceField(choices=ATTACHMENT_CHANGE_TYPE_CHOICES, default="attach")
    reason = serializers.CharField(required=False, allow_null=True, default=None)


class DetachTrailerActionSerializer(serializers.Serializer):
    detached_at = serializers.DateTimeField(required=False, default=None)


class UpdateOdometerActionSerializer(serializers.Serializer):
    new_odometer_km = serializers.DecimalField(max_digits=12, decimal_places=1, required=True)
    reason = serializers.CharField(required=False, default="Manual odometer adjustment", allow_blank=True)


class UpdateVehicleStatusActionSerializer(serializers.Serializer):
    new_status = serializers.ChoiceField(choices=VEHICLE_STATUS_CHOICES, required=True)


class AssignDriverActionSerializer(serializers.Serializer):
    vehicle_id = serializers.UUIDField(required=True)
    assigned_from = serializers.DateTimeField(required=False, default=None)


class UnassignDriverActionSerializer(serializers.Serializer):
    assigned_to = serializers.DateTimeField(required=False, default=None)


class AddDriverLicenseActionSerializer(serializers.Serializer):
    license_no = serializers.CharField(max_length=50, required=True)
    license_class = serializers.CharField(max_length=50, required=False, allow_null=True, default=None)
    issue_date = serializers.DateField(required=False, allow_null=True, default=None)
    expiry_date = serializers.DateField(required=True)
    document_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    is_current = serializers.BooleanField(default=True)


class ActivateRateCardSerializer(serializers.Serializer):
    pass


class RateLookupActionSerializer(serializers.Serializer):
    charge_type = serializers.CharField(max_length=20, required=True)
    vehicle_type_id = serializers.UUIDField(required=True)
    route_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    date = serializers.DateField(required=False, default=None)
