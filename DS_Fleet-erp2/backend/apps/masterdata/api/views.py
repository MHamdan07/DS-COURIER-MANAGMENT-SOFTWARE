import uuid
from django.db import models
from django.utils import timezone
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from core.scoping import scope_queryset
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
)
from apps.masterdata.permissions import (
    CustomersPermission,
    DocumentsPermission,
    DriverPermission,
    FleetPermission,
    LocationsPermission,
    VendorsPermission,
)
from apps.masterdata.services.contract_rate_service import (
    activate_rate_card,
    get_applicable_rate,
)
from apps.masterdata.services.driver_service import (
    add_driver_license,
    assign_driver,
    unassign_driver,
)
from apps.masterdata.services.vehicle_service import (
    attach_trailer,
    detach_trailer,
    update_vehicle_odometer,
    update_vehicle_status,
)
from .serializers import (
    ActivateRateCardSerializer,
    AddDriverLicenseActionSerializer,
    AssignDriverActionSerializer,
    AttachTrailerActionSerializer,
    CitySerializer,
    ContractSerializer,
    CustomerContactSerializer,
    CustomerSerializer,
    DetachTrailerActionSerializer,
    DocumentSerializer,
    DocumentTypeSerializer,
    DriverAssignmentSerializer,
    DriverLicenseSerializer,
    DriverLookupSerializer,
    DriverSerializer,
    IncidentSerializer,
    LocationSerializer,
    RateCardLineSerializer,
    RateCardSerializer,
    RateLookupActionSerializer,
    RouteSerializer,
    TrackerDeviceSerializer,
    UnassignDriverActionSerializer,
    UpdateOdometerActionSerializer,
    UpdateVehicleStatusActionSerializer,
    VehicleAttachmentSerializer,
    VehicleSerializer,
    VehicleTypeSerializer,
    VendorSerializer,
    VendorLookupSerializer,
)


class VehicleTypeViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleTypeSerializer
    permission_classes = [FleetPermission]
    queryset = VehicleType.objects.all().order_by("code")

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [FleetPermission()]


class CityViewSet(viewsets.ModelViewSet):
    serializer_class = CitySerializer
    permission_classes = [LocationsPermission]
    queryset = City.objects.all().order_by("name")

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [LocationsPermission()]


class DocumentTypeViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentTypeSerializer
    permission_classes = [DocumentsPermission]
    queryset = DocumentType.objects.all().order_by("code")


class VendorViewSet(viewsets.ModelViewSet):
    serializer_class = VendorSerializer
    permission_classes = [VendorsPermission]

    def get_queryset(self):
        return scope_queryset(Vendor.objects.all().order_by("name"), self.request.user)

    @action(detail=False, methods=["get"], url_path="lookup", permission_classes=[IsAuthenticated])
    def lookup(self, request):
        """
        Lightweight read-only vendor lookup returning id, name, vendor_type, and vendor_code.
        Allowed for users with:
          - vendors:read (standard vendor permission)
          - fuel:create or fuel:read (fuel logging)
          - maintenance:read or maintenance:write (maintenance jobs)
          - expenses:read or expenses:write (expense filing)
        Blocks ops_manager or other roles lacking any of these permissions.
        """
        user = request.user
        branch_id = getattr(request, "branch_id", None)
        allowed_perms = [
            "vendors:read",
            "fuel:read",
            "fuel:create",
            "maintenance:read",
            "maintenance:write",
            "expenses:read",
            "expenses:write",
        ]
        has_access = (
            getattr(user, "is_superuser", False)
            or getattr(user, "role", "") == "super_admin"
            or any(can(user, p, branch_id=branch_id) for p in allowed_perms)
        )
        if not has_access:
            raise PermissionDeniedError("Requires vendor lookup or module permission (fuel, maintenance, expenses).")

        qs = scope_queryset(Vendor.objects.filter(status="active").order_by("name"), user)
        vendor_type = request.query_params.get("vendor_type")
        if vendor_type:
            qs = qs.filter(vendor_type=vendor_type)
        serializer = VendorLookupSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class TrackerDeviceViewSet(viewsets.ModelViewSet):
    serializer_class = TrackerDeviceSerializer
    permission_classes = [FleetPermission]

    def get_queryset(self):
        return scope_queryset(
            TrackerDevice.objects.all().order_by("device_id"),
            self.request.user,
        )


class VehicleViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleSerializer
    permission_classes = [FleetPermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["unit_no", "registration_no", "manufacturer", "model"]

    def get_queryset(self):
        return scope_queryset(
            Vehicle.objects.all().order_by("unit_no"),
            self.request.user,
            branch_field="home_branch_id",
        )

    @action(detail=True, methods=["post"], url_path="attach-trailer")
    def attach_trailer_action(self, request, pk=None):
        serializer = AttachTrailerActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        attachment = attach_trailer(
            prime_mover_id=uuid.UUID(str(pk)),
            trailer_id=data["trailer_id"],
            attached_at=data.get("attached_at"),
            change_type=data.get("change_type", "attach"),
            reason=data.get("reason"),
            user=request.user,
        )
        return Response(VehicleAttachmentSerializer(attachment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="detach-trailer")
    def detach_trailer_action(self, request, pk=None):
        serializer = DetachTrailerActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attachment = VehicleAttachment.objects.filter(
            prime_mover_id=pk,
            detached_at__isnull=True,
        ).first()
        if not attachment:
            return Response(
                {"error": {"message": "No active trailer attached to this vehicle."}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        detached = detach_trailer(
            attachment_id=attachment.id,
            detached_at=serializer.validated_data.get("detached_at"),
            user=request.user,
        )
        return Response(VehicleAttachmentSerializer(detached).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="update-odometer")
    def update_odometer_action(self, request, pk=None):
        if not (getattr(request.user, "is_superuser", False) or can(request.user, "vehicles:update_odometer") or can(request.user, "fleet:write")):
            raise PermissionDeniedError("Permission 'vehicles:update_odometer' required to update odometer.")
        serializer = UpdateOdometerActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        veh = update_vehicle_odometer(
            vehicle_id=uuid.UUID(str(pk)),
            new_odometer_km=serializer.validated_data["new_odometer_km"],
            user=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response(VehicleSerializer(veh).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="update-status")
    def update_status_action(self, request, pk=None):
        serializer = UpdateVehicleStatusActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        veh = update_vehicle_status(
            vehicle_id=uuid.UUID(str(pk)),
            new_status=serializer.validated_data["new_status"],
            user=request.user,
        )
        return Response(VehicleSerializer(veh).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="odometer-history")
    def odometer_history_action(self, request, pk=None):
        vehicle = self.get_object()
        history = []

        from apps.platform.models import AuditLog
        logs = AuditLog.objects.filter(
            entity_type="VehicleOdometer",
            entity_id=str(vehicle.id),
        ).select_related("user").order_by("-created_at")
        for log in logs:
            reading = float(log.new_values.get("odometer_km", 0)) if log.new_values else 0.0
            history.append({
                "date": log.created_at.isoformat(),
                "odometer_km": reading,
                "reading_km": reading,
                "source": "Manual update",
                "user": (log.user.full_name or log.user.email) if log.user else "System",
                "notes": log.new_values.get("reason", "") if log.new_values else "",
            })

        from apps.operations.models.trip import Trip, TripReading
        # Include granular TripReadings first
        trip_readings = TripReading.objects.filter(trip__vehicle=vehicle).select_related("trip", "captured_by")
        handled_trip_starts = set()
        handled_trip_ends = set()
        for tr in trip_readings:
            reading_val = float(tr.value)
            is_start = tr.reading_type == "start_odometer"
            if is_start:
                handled_trip_starts.add(tr.trip_id)
            else:
                handled_trip_ends.add(tr.trip_id)
            history.append({
                "date": tr.captured_at.isoformat(),
                "odometer_km": reading_val,
                "reading_km": reading_val,
                "source": f"Trip {tr.trip.trip_no} ({'Start' if is_start else 'End'})",
                "user": (tr.captured_by.full_name or tr.captured_by.email) if tr.captured_by else "System",
                "notes": f"Trip reading ({tr.source})",
            })

        # Also fallback to Trip model start/end odometer if not already recorded via TripReading
        trips = Trip.objects.filter(vehicle=vehicle).select_related("driver", "start_location", "end_location")
        for trip in trips:
            if trip.start_odometer_km is not None and trip.id not in handled_trip_starts:
                dt = (trip.start_at or trip.created_at).isoformat()
                val = float(trip.start_odometer_km)
                origin_name = trip.start_location.name if trip.start_location else ""
                history.append({
                    "date": dt,
                    "odometer_km": val,
                    "reading_km": val,
                    "source": f"Trip {trip.trip_no} (Start)",
                    "user": trip.driver.full_name if trip.driver else "System",
                    "notes": f"Trip start - {origin_name}".strip(" -"),
                })
            if trip.end_odometer_km is not None and trip.id not in handled_trip_ends:
                dt = (trip.end_at or trip.updated_at).isoformat()
                val = float(trip.end_odometer_km)
                dest_name = trip.end_location.name if trip.end_location else ""
                history.append({
                    "date": dt,
                    "odometer_km": val,
                    "reading_km": val,
                    "source": f"Trip {trip.trip_no} (End)",
                    "user": trip.driver.full_name if trip.driver else "System",
                    "notes": f"Trip end - dest: {dest_name}".strip(" -"),
                })

        import datetime
        from apps.maintenance.models.tyre import TyreFitment
        fitments = TyreFitment.objects.filter(vehicle=vehicle).select_related("tyre")
        for fit in fitments:
            user_name = "Workshop"
            fit_audit = AuditLog.objects.filter(entity_type__icontains="tyre", entity_id=str(fit.id)).select_related("user").first()
            if fit_audit and fit_audit.user:
                user_name = fit_audit.user.full_name or fit_audit.user.email
            dt = fit.created_at.isoformat() if hasattr(fit, "created_at") and fit.created_at else (
                datetime.datetime.combine(fit.installed_at, datetime.time.min).replace(tzinfo=datetime.timezone.utc).isoformat()
            )
            val = float(fit.installed_km)
            history.append({
                "date": dt,
                "odometer_km": val,
                "reading_km": val,
                "source": f"Tyre Fitment ({fit.tyre.serial_no} @ {fit.position})",
                "user": user_name,
                "notes": f"Tread depth: {fit.tread_depth_install_mm}mm" if fit.tread_depth_install_mm else "Fitment reading",
            })

        history.sort(key=lambda x: str(x["date"]), reverse=True)
        return Response(history, status=status.HTTP_200_OK)


class VehicleAttachmentViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleAttachmentSerializer
    permission_classes = [FleetPermission]

    def get_queryset(self):
        return scope_queryset(
            VehicleAttachment.objects.all().order_by("-attached_at"),
            self.request.user,
            branch_field="prime_mover__home_branch_id",
            company_field="prime_mover__company_id",
        )


class DriverViewSet(viewsets.ModelViewSet):
    serializer_class = DriverSerializer
    permission_classes = [DriverPermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["full_name", "employee_code", "phone", "cnic"]

    def get_queryset(self):
        return scope_queryset(
            Driver.objects.all().order_by("full_name"),
            self.request.user,
            branch_field="home_branch_id",
        )

    def filter_queryset(self, queryset):
        search_term = self.request.query_params.get("search", "").strip()
        if search_term:
            import re
            from django.db.models import Q

            digits = re.sub(r"\D", "", search_term)
            if len(digits) >= 5 and "-" not in search_term:
                if len(digits) <= 5:
                    pattern = digits
                elif len(digits) <= 12:
                    pattern = f"{digits[:5]}-{digits[5:]}"
                else:
                    pattern = f"{digits[:5]}-{digits[5:12]}-{digits[12:]}"
                return queryset.filter(
                    Q(full_name__icontains=search_term)
                    | Q(employee_code__icontains=search_term)
                    | Q(phone__icontains=search_term)
                    | Q(cnic__icontains=search_term)
                    | Q(cnic__icontains=pattern)
                )
        return super().filter_queryset(queryset)

    @action(detail=False, methods=["get"], url_path="lookup", permission_classes=[IsAuthenticated])
    def lookup(self, request):
        """
        Lightweight read-only driver lookup returning id, full_name, employee_code, status, home_branch_code.
        Allowed for users with:
          - drivers:read
          - dispatch:write (dispatcher planning dispatch)
          - trips:read or trips:write (trip sheets)
          - expenses:read or expenses:write (driver expense forms)
          - fuel:read or fuel:create (fuel logging)
        """
        user = request.user
        branch_id = getattr(request, "branch_id", None)
        allowed_perms = [
            "drivers:read",
            "dispatch:write",
            "trips:read",
            "trips:write",
            "expenses:read",
            "expenses:write",
            "fuel:read",
            "fuel:create",
        ]
        has_access = (
            getattr(user, "is_superuser", False)
            or getattr(user, "role", "") == "super_admin"
            or any(can(user, p, branch_id=branch_id) for p in allowed_perms)
        )
        if not has_access:
            raise PermissionDeniedError("Requires drivers lookup or module permission (drivers, dispatch, trips, expenses, fuel).")

        qs = scope_queryset(
            Driver.objects.filter(status="active").order_by("full_name"),
            user,
            branch_field="home_branch_id",
        )
        serializer = DriverLookupSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="assign")
    def assign_action(self, request, pk=None):
        serializer = AssignDriverActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        assignment = assign_driver(
            driver_id=uuid.UUID(str(pk)),
            vehicle_id=data["vehicle_id"],
            assigned_from=data.get("assigned_from"),
            user=request.user,
        )
        return Response(DriverAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="unassign")
    def unassign_action(self, request, pk=None):
        serializer = UnassignDriverActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assignment = DriverAssignment.objects.filter(
            driver_id=pk,
            assigned_to__isnull=True,
        ).first()
        if not assignment:
            return Response(
                {"error": {"message": "Driver does not have an active assignment."}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        closed = unassign_driver(
            assignment_id=assignment.id,
            assigned_to=serializer.validated_data.get("assigned_to"),
            user=request.user,
        )
        return Response(DriverAssignmentSerializer(closed).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="add-license")
    def add_license_action(self, request, pk=None):
        serializer = AddDriverLicenseActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        lic = add_driver_license(
            driver_id=uuid.UUID(str(pk)),
            license_no=data["license_no"],
            license_class=data.get("license_class"),
            issue_date=data.get("issue_date"),
            expiry_date=data["expiry_date"],
            document_id=data.get("document_id"),
            is_current=data.get("is_current", True),
            user=request.user,
        )
        return Response(DriverLicenseSerializer(lic).data, status=status.HTTP_201_CREATED)


class DriverLicenseViewSet(viewsets.ModelViewSet):
    serializer_class = DriverLicenseSerializer
    permission_classes = [DriverPermission]

    def get_queryset(self):
        return scope_queryset(
            DriverLicense.objects.all().order_by("-is_current", "-expiry_date"),
            self.request.user,
            branch_field="driver__home_branch_id",
            company_field="driver__company_id",
        )


class DriverAssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = DriverAssignmentSerializer
    permission_classes = [DriverPermission]

    def get_queryset(self):
        return scope_queryset(
            DriverAssignment.objects.all().order_by("-assigned_from"),
            self.request.user,
            branch_field="driver__home_branch_id",
            company_field="driver__company_id",
        )


class CustomerViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerSerializer
    permission_classes = [CustomersPermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "customer_code", "tax_registration_no"]

    def get_queryset(self):
        return scope_queryset(
            Customer.objects.all().order_by("name"),
            self.request.user,
            branch_field="owner_branch_id",
        )

    def perform_create(self, serializer):
        user = self.request.user
        branch_id = getattr(self.request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "customers:create", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'customers:create' or 'customers:write' permission.")
        serializer.save()


class CustomerContactViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerContactSerializer
    permission_classes = [CustomersPermission]

    def get_queryset(self):
        qs = scope_queryset(
            CustomerContact.objects.all().order_by("name"),
            self.request.user,
            branch_field="customer__owner_branch_id",
            company_field="customer__company_id",
        )
        customer = self.request.query_params.get("customer") or self.request.query_params.get("customer_id")
        if customer:
            qs = qs.filter(customer_id=customer)
        return qs


class LocationViewSet(viewsets.ModelViewSet):
    serializer_class = LocationSerializer
    permission_classes = [LocationsPermission]

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [LocationsPermission()]

    def get_queryset(self):
        return scope_queryset(
            Location.objects.all().order_by("name"),
            self.request.user,
            branch_field="branch_id",
        )


class RouteViewSet(viewsets.ModelViewSet):
    serializer_class = RouteSerializer
    permission_classes = [LocationsPermission]

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [IsAuthenticated()]
        return [LocationsPermission()]

    def get_queryset(self):
        return scope_queryset(
            Route.objects.all().order_by("route_code"),
            self.request.user,
        )


class ContractViewSet(viewsets.ModelViewSet):
    serializer_class = ContractSerializer
    permission_classes = [CustomersPermission]

    def get_queryset(self):
        qs = scope_queryset(
            Contract.objects.all().order_by("-start_date"),
            self.request.user,
            branch_field="customer__owner_branch_id",
        )
        customer = self.request.query_params.get("customer") or self.request.query_params.get("customer_id")
        if customer:
            qs = qs.filter(customer_id=customer)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        branch_id = getattr(self.request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "contracts:create", branch_id=branch_id) or can(user, "contracts:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'contracts:create' or 'contracts:write' permission.")
        serializer.save()

    @action(detail=True, methods=["post"], url_path="rate-lookup")
    def rate_lookup_action(self, request, pk=None):
        serializer = RateLookupActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        rate = get_applicable_rate(
            contract_id=uuid.UUID(str(pk)),
            charge_type=data["charge_type"],
            vehicle_type_id=data["vehicle_type_id"],
            route_id=data.get("route_id"),
            date=data.get("date"),
        )
        return Response(
            {"rate": str(rate) if rate is not None else None},
            status=status.HTTP_200_OK,
        )


class RateCardViewSet(viewsets.ModelViewSet):
    serializer_class = RateCardSerializer
    permission_classes = [CustomersPermission]

    def get_queryset(self):
        qs = scope_queryset(
            RateCard.objects.all().order_by("-valid_from"),
            self.request.user,
            branch_field="contract__customer__owner_branch_id",
            company_field="contract__company_id",
        )
        contract = self.request.query_params.get("contract") or self.request.query_params.get("contract_id")
        if contract:
            qs = qs.filter(contract_id=contract)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        branch_id = getattr(self.request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "ratecards:create", branch_id=branch_id) or can(user, "rates:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'ratecards:create' or 'rates:write' permission.")
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status == "active":
            raise BusinessRuleViolation("Cannot delete an active rate card.")
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="activate")
    def activate_action(self, request, pk=None):
        user = request.user
        branch_id = getattr(request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "ratecards:activate", branch_id=branch_id) or can(user, "rates:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'ratecards:activate' permission.")
        card = activate_rate_card(rate_card_id=uuid.UUID(str(pk)), user=request.user)
        return Response(RateCardSerializer(card).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="new-version")
    def new_version_action(self, request, pk=None):
        """
        Creates a new draft version of an active rate card (#19).
        Clones all tariff lines from the active version.
        """
        user = request.user
        branch_id = getattr(request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "ratecards:create", branch_id=branch_id) or can(user, "rates:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'ratecards:create' or 'rates:write' permission.")
        card = self.get_object()
        import datetime
        req_data = getattr(request, "data", None) or getattr(request, "POST", {})
        valid_from_str = req_data.get("valid_from") if hasattr(req_data, "get") else None
        if valid_from_str:
            valid_from = datetime.date.fromisoformat(valid_from_str)
        else:
            today = timezone.now().date()
            valid_from = max(today, card.valid_from + datetime.timedelta(days=1))

        while RateCard.objects.filter(contract_id=card.contract_id, valid_from=valid_from).exists():
            valid_from += datetime.timedelta(days=1)

        from apps.masterdata.services.contract_rate_service import create_rate_card_version
        new_card = create_rate_card_version(
            contract_id=card.contract_id,
            valid_from=valid_from,
            user=user,
        )
        return Response(RateCardSerializer(new_card).data, status=status.HTTP_201_CREATED)


class RateCardLineViewSet(viewsets.ModelViewSet):
    serializer_class = RateCardLineSerializer
    permission_classes = [CustomersPermission]

    def get_queryset(self):
        qs = scope_queryset(
            RateCardLine.objects.all().order_by("id"),
            self.request.user,
            branch_field="rate_card__contract__customer__owner_branch_id",
            company_field="rate_card__contract__company_id",
        )
        rate_card = self.request.query_params.get("rate_card") or self.request.query_params.get("rate_card_id")
        if rate_card:
            qs = qs.filter(rate_card_id=rate_card)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        branch_id = getattr(self.request, "branch_id", None)
        rate_card = serializer.validated_data.get("rate_card")
        if rate_card and rate_card.status == "active":
            raise PermissionDeniedError("Active rate cards are read-only. Create a new version to modify tariffs.")
        if not (getattr(user, "is_superuser", False) or can(user, "ratecards:create", branch_id=branch_id) or can(user, "rates:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'ratecards:create' or 'rates:write' permission.")
        serializer.save()

    def perform_update(self, serializer):
        instance = self.get_object()
        rate_card = instance.rate_card
        if rate_card.status == "active":
            raise PermissionDeniedError("Active rate cards are read-only. Create a new version to modify tariffs.")
        user = self.request.user
        branch_id = getattr(self.request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "ratecards:create", branch_id=branch_id) or can(user, "rates:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'ratecards:create' or 'rates:write' permission.")
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        rate_card = instance.rate_card
        if rate_card.status == "active":
            raise PermissionDeniedError("Active rate cards are read-only. Create a new version to modify tariffs.")
        user = request.user
        branch_id = getattr(request, "branch_id", None)
        if not (getattr(user, "is_superuser", False) or can(user, "ratecards:create", branch_id=branch_id) or can(user, "rates:write", branch_id=branch_id) or can(user, "customers:write", branch_id=branch_id)):
            raise PermissionDeniedError("Requires 'ratecards:create' or 'rates:write' permission.")
        try:
            return super().destroy(request, *args, **kwargs)
        except (models.ProtectedError, models.RestrictedError):
            job_charges_count = instance.job_charges.count() if hasattr(instance, "job_charges") else 0
            invoice_lines_count = instance.invoice_lines.count() if hasattr(instance, "invoice_lines") else 0
            reasons = []
            if job_charges_count > 0:
                reasons.append(f"{job_charges_count} job charge(s)")
            if invoice_lines_count > 0:
                reasons.append(f"{invoice_lines_count} invoice line(s)")
            if reasons:
                msg = f"Cannot delete rate line because it is already used by {' and '.join(reasons)}."
            else:
                msg = "Cannot delete rate line because it is referenced by other records."
            raise BusinessRuleViolation(msg)


class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer
    permission_classes = [DocumentsPermission]

    def get_queryset(self):
        return scope_queryset(
            Document.objects.all().order_by("-created_at"),
            self.request.user,
        )


class IncidentViewSet(viewsets.ModelViewSet):
    serializer_class = IncidentSerializer
    permission_classes = [FleetPermission]

    def get_queryset(self):
        return scope_queryset(
            Incident.objects.all().order_by("-occurred_at"),
            self.request.user,
        )
