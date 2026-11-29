"""
Distance service: computes the haversine-summed tracker distance for a trip.
Called only from run_tracking_checks (rules 6 & 7) — NOT on every ingest point.
"""
from decimal import Decimal

from apps.tracking.models import TelemetryPoint
from apps.tracking.services._haversine import haversine_km


def compute_trip_tracker_distance(trip_id, since_dt=None) -> Decimal:
    """
    Sum haversine distances over all TelemetryPoints for the trip, ordered by
    recorded_at ASC. If since_dt is provided, filters for recorded_at >= since_dt.
    Returns the total in km rounded to 1 decimal place.
    Returns Decimal('0.0') if fewer than 2 points exist.
    """
    qs = TelemetryPoint.objects.filter(trip_id=trip_id)
    if since_dt is not None:
        qs = qs.filter(recorded_at__gte=since_dt)
    points = list(
        qs.order_by("recorded_at")
        .values_list("latitude", "longitude")
    )
    if len(points) < 2:
        return Decimal("0.0")

    total = 0.0
    for i in range(1, len(points)):
        lat1, lon1 = points[i - 1]
        lat2, lon2 = points[i]
        total += haversine_km(lat1, lon1, lat2, lon2)

    return Decimal(str(round(total, 1)))
