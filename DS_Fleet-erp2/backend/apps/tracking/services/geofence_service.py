"""
Geofence checking service.

check_geofences(vehicle, point, trip):
  - Loads all active geofences for the company.
  - Determines enter/exit from each geofence based on the vehicle's last event.
  - Creates GeofenceEvent rows and (when trip is open) TripEvent rows.
  - Never changes trip or job status.
"""
from django.utils import timezone

from apps.tracking.models import Geofence, GeofenceEvent
from apps.tracking.services._haversine import haversine_km, point_in_polygon


def _is_inside(geofence: Geofence, lat: float, lon: float) -> bool:
    if geofence.shape_type == "circle":
        if (
            geofence.center_latitude is None
            or geofence.center_longitude is None
            or geofence.radius_m is None
        ):
            return False
        dist_km = haversine_km(
            lat, lon,
            float(geofence.center_latitude),
            float(geofence.center_longitude),
        )
        return dist_km <= geofence.radius_m / 1000.0
    elif geofence.shape_type == "polygon":
        coords = geofence.polygon_coordinates
        if not coords or len(coords) < 3:
            return False
        return point_in_polygon(lat, lon, coords)
    return False


def check_geofences(vehicle, point_lat: float, point_lon: float, recorded_at, trip=None):
    """
    For each active geofence in the vehicle's company, determine whether a
    new enter or exit event should be created.

    Args:
        vehicle: Vehicle instance (must have company_id).
        point_lat / point_lon: float coordinates of the new telemetry point.
        recorded_at: datetime of the telemetry point.
        trip: Trip instance or None.
    """
    geofences = Geofence.objects.filter(
        company_id=vehicle.company_id,
        status="active",
    )

    for gf in geofences:
        inside = _is_inside(gf, float(point_lat), float(point_lon))

        last_event = (
            GeofenceEvent.objects.filter(vehicle=vehicle, geofence=gf)
            .order_by("-occurred_at")
            .first()
        )

        if last_event is None:
            # No history → only create 'enter' if inside
            if inside:
                _create_event(gf, vehicle, trip, "enter", recorded_at, point_lat, point_lon)
        elif last_event.event_type == "exit" and inside:
            _create_event(gf, vehicle, trip, "enter", recorded_at, point_lat, point_lon)
        elif last_event.event_type == "enter" and not inside:
            _create_event(gf, vehicle, trip, "exit", recorded_at, point_lat, point_lon)
        # same state → no-op


def _create_event(geofence, vehicle, trip, event_type: str, occurred_at, lat, lon):
    gf_event = GeofenceEvent.objects.create(
        geofence=geofence,
        vehicle=vehicle,
        trip=trip,
        event_type=event_type,
        occurred_at=occurred_at,
        latitude=lat,
        longitude=lon,
    )

    # Create a TripEvent for the open trip (no notes column on trip_events)
    if trip is not None:
        from apps.operations.models import TripEvent, TripEventSource, TripEventType

        TripEvent.objects.create(
            trip=trip,
            event_type=TripEventType.GEOFENCE,
            from_status=trip.status,
            to_status=trip.status,
            occurred_at=occurred_at,
            source=TripEventSource.TRACKER,
        )

    return gf_event
