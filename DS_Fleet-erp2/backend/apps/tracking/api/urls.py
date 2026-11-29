from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DeviceStatusViewSet,
    GeofenceEventViewSet,
    GeofenceViewSet,
    RouteCorridorPointViewSet,
    RouteHistoryView,
    TelemetryViewSet,
    TripReplayView,
)

router = DefaultRouter()
router.register(r"device-status", DeviceStatusViewSet, basename="device-status")
router.register(r"telemetry", TelemetryViewSet, basename="telemetry")
router.register(r"geofences", GeofenceViewSet, basename="geofence")
router.register(r"geofence-events", GeofenceEventViewSet, basename="geofence-event")
router.register(r"route-corridor-points", RouteCorridorPointViewSet, basename="route-corridor-point")

urlpatterns = [
    path("route-history/", RouteHistoryView.as_view(), name="route-history"),
    path("trip-replay/<uuid:trip_id>/", TripReplayView.as_view(), name="trip-replay"),
    path("", include(router.urls)),
]
