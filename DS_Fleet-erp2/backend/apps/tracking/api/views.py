import datetime
import uuid
from django.db.models import Q
from django.utils import timezone
from rest_framework import exceptions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from core.scoping import scope_queryset
from apps.tracking.models import (
    DeviceStatus,
    Geofence,
    GeofenceEvent,
    RouteCorridorPoint,
    TelemetryPoint,
)
from apps.tracking.permissions import (
    TrackingPermission,
    TrackingReadPermission,
    TrackingWritePermission,
)
from .serializers import (
    DeviceStatusSerializer,
    GeofenceEventSerializer,
    GeofenceSerializer,
    RouteCorridorPointSerializer,
    TelemetryPointSerializer,
)


class DeviceStatusViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Fleet map: list all device statuses with optional filtering by branch, offline status, or vehicle.
    """
    serializer_class = DeviceStatusSerializer
    permission_classes = [TrackingReadPermission]

    def get_queryset(self):
        qs = DeviceStatus.objects.select_related(
            "tracker_device", "tracker_device__company", "vehicle", "vehicle__home_branch"
        ).order_by("-updated_at")
        qs = scope_queryset(
            qs,
            self.request.user,
            company_field="tracker_device__company_id",
            branch_field="vehicle__home_branch_id",
        )

        is_offline = self.request.query_params.get("is_offline")
        if is_offline is not None:
            if is_offline.lower() in ["true", "1"]:
                qs = qs.filter(is_offline=True)
            elif is_offline.lower() in ["false", "0"]:
                qs = qs.filter(is_offline=False)

        vehicle_id = self.request.query_params.get("vehicle_id")
        if vehicle_id:
            qs = qs.filter(vehicle_id=vehicle_id)

        branch_id = self.request.query_params.get("branch_id")
        if branch_id:
            qs = qs.filter(vehicle__home_branch_id=branch_id)

        return qs

    def get_object(self):
        # Allow lookup by pk (DeviceStatus id) OR tracker_device_id
        lookup = self.kwargs.get(self.lookup_field)
        qs = self.get_queryset()
        try:
            return qs.get(Q(id=lookup) | Q(tracker_device_id=lookup))
        except (DeviceStatus.DoesNotExist, ValueError):
            raise exceptions.NotFound("Device status not found.")


class TelemetryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    List telemetry points. Requires either vehicle_id or trip_id query parameter.
    Enforces a maximum date window of 31 days.
    """
    serializer_class = TelemetryPointSerializer
    permission_classes = [TrackingReadPermission]

    def get_queryset(self):
        vehicle_id = self.request.query_params.get("vehicle_id")
        trip_id = self.request.query_params.get("trip_id")

        if not vehicle_id and not trip_id:
            raise exceptions.ValidationError(
                {"detail": "vehicle_id or trip_id query parameter is required."}
            )

        qs = TelemetryPoint.objects.select_related(
            "tracker_device", "vehicle", "trip"
        ).order_by("recorded_at")

        qs = scope_queryset(
            qs,
            self.request.user,
            company_field="tracker_device__company_id",
            branch_field="vehicle__home_branch_id",
        )

        if vehicle_id:
            qs = qs.filter(vehicle_id=vehicle_id)
        if trip_id:
            qs = qs.filter(trip_id=trip_id)

        from_dt_str = self.request.query_params.get("from_dt")
        to_dt_str = self.request.query_params.get("to_dt")

        from_dt = None
        to_dt = None

        if from_dt_str:
            try:
                from_dt = datetime.datetime.fromisoformat(from_dt_str.replace(" ", "+"))
                if not from_dt.tzinfo:
                    from_dt = from_dt.replace(tzinfo=timezone.utc)
                qs = qs.filter(recorded_at__gte=from_dt)
            except ValueError:
                raise exceptions.ValidationError({"from_dt": "Invalid ISO datetime format."})

        if to_dt_str:
            try:
                to_dt = datetime.datetime.fromisoformat(to_dt_str.replace(" ", "+"))
                if not to_dt.tzinfo:
                    to_dt = to_dt.replace(tzinfo=timezone.utc)
                qs = qs.filter(recorded_at__lte=to_dt)
            except ValueError:
                raise exceptions.ValidationError({"to_dt": "Invalid ISO datetime format."})

        if from_dt and to_dt:
            if (to_dt - from_dt).total_seconds() > 31 * 86400:
                raise exceptions.ValidationError(
                    {"detail": "Maximum date range is 31 days."}
                )

        return qs


class RouteHistoryView(APIView):
    """
    Alias of telemetry list filtered by vehicle + date range.
    """
    permission_classes = [TrackingReadPermission]

    def get(self, request):
        vehicle_id = request.query_params.get("vehicle_id")
        if not vehicle_id:
            return Response(
                {"detail": "vehicle_id query parameter is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        qs = TelemetryPoint.objects.filter(vehicle_id=vehicle_id).order_by("recorded_at")
        qs = scope_queryset(
            qs,
            request.user,
            company_field="tracker_device__company_id",
            branch_field="vehicle__home_branch_id",
        )

        from_dt_str = request.query_params.get("from_dt")
        to_dt_str = request.query_params.get("to_dt")

        from_dt = None
        to_dt = None

        if from_dt_str:
            try:
                from_dt = datetime.datetime.fromisoformat(from_dt_str.replace(" ", "+"))
                if not from_dt.tzinfo:
                    from_dt = from_dt.replace(tzinfo=timezone.utc)
                qs = qs.filter(recorded_at__gte=from_dt)
            except ValueError:
                return Response(
                    {"from_dt": "Invalid ISO datetime format."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if to_dt_str:
            try:
                to_dt = datetime.datetime.fromisoformat(to_dt_str.replace(" ", "+"))
                if not to_dt.tzinfo:
                    to_dt = to_dt.replace(tzinfo=timezone.utc)
                qs = qs.filter(recorded_at__lte=to_dt)
            except ValueError:
                return Response(
                    {"to_dt": "Invalid ISO datetime format."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if from_dt and to_dt:
            if (to_dt - from_dt).total_seconds() > 31 * 86400:
                return Response(
                    {"detail": "Maximum date range is 31 days."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = TelemetryPointSerializer(qs[:1000], many=True)
        return Response(serializer.data)


class TripReplayView(APIView):
    """
    All telemetry points for a given trip, ordered by recorded_at ASC.
    """
    permission_classes = [TrackingReadPermission]

    def get(self, request, trip_id):
        qs = TelemetryPoint.objects.filter(trip_id=trip_id).order_by("recorded_at")
        qs = scope_queryset(
            qs,
            request.user,
            company_field="tracker_device__company_id",
            branch_field="vehicle__home_branch_id",
        )
        serializer = TelemetryPointSerializer(qs, many=True)
        return Response(serializer.data)


class GeofenceViewSet(viewsets.ModelViewSet):
    """
    Geofence management.
    Supports GET, POST, PATCH, PUT.
    Explicitly disallows DELETE (returns 405 Method Not Allowed).
    """
    serializer_class = GeofenceSerializer
    permission_classes = [TrackingPermission]

    def get_queryset(self):
        qs = Geofence.objects.select_related("company", "location").order_by("name")
        qs = scope_queryset(qs, self.request.user, company_field="company_id")

        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)

        location_id = self.request.query_params.get("location_id")
        if location_id:
            qs = qs.filter(location_id=location_id)

        company_id = self.request.query_params.get("company_id")
        if company_id:
            qs = qs.filter(company_id=company_id)

        return qs

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "Method \"DELETE\" not allowed on geofences."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class GeofenceEventViewSet(viewsets.ReadOnlyModelViewSet):
    """
    List geofence enter/exit events.
    """
    serializer_class = GeofenceEventSerializer
    permission_classes = [TrackingReadPermission]

    def get_queryset(self):
        qs = GeofenceEvent.objects.select_related(
            "geofence", "vehicle", "trip"
        ).order_by("-occurred_at")

        qs = scope_queryset(
            qs,
            self.request.user,
            company_field="geofence__company_id",
            branch_field="vehicle__home_branch_id",
        )

        vehicle_id = self.request.query_params.get("vehicle_id")
        if vehicle_id:
            qs = qs.filter(vehicle_id=vehicle_id)

        geofence_id = self.request.query_params.get("geofence_id")
        if geofence_id:
            qs = qs.filter(geofence_id=geofence_id)

        trip_id = self.request.query_params.get("trip_id")
        if trip_id:
            qs = qs.filter(trip_id=trip_id)

        return qs


class RouteCorridorPointViewSet(viewsets.ModelViewSet):
    """
    Route corridor points CRUD. DELETE is allowed per backup specifications.
    """
    serializer_class = RouteCorridorPointSerializer
    permission_classes = [TrackingPermission]

    def get_queryset(self):
        qs = RouteCorridorPoint.objects.select_related("route").order_by("sequence_no")
        qs = scope_queryset(qs, self.request.user, company_field="route__company_id")

        route_id = self.request.query_params.get("route_id")
        if route_id:
            qs = qs.filter(route_id=route_id)

        return qs
