import math


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    """
    Haversine great-circle distance in kilometres between two lat/lon pairs.
    All arguments may be Decimal or float.
    """
    R = 6371.0
    lat1, lon1, lat2, lon2 = (float(v) for v in (lat1, lon1, lat2, lon2))
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.asin(math.sqrt(min(1.0, a)))


def point_in_polygon(lat: float, lon: float, coordinates: list) -> bool:
    """
    Ray-casting algorithm: determine if point (lat, lon) is inside the polygon
    described by ``coordinates``, a list of [lat, lon] pairs.
    """
    n = len(coordinates)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = float(coordinates[i][0]), float(coordinates[i][1])
        xj, yj = float(coordinates[j][0]), float(coordinates[j][1])
        # Does the ray from (lat, lon) going right cross this edge?
        if ((yi > lon) != (yj > lon)) and (lat < (xj - xi) * (lon - yi) / (yj - yi + 1e-15) + xi):
            inside = not inside
        j = i
    return inside


def point_to_segment_km(lat: float, lon: float, la: float, loa: float, lb: float, lob: float) -> float:
    """
    Approximate minimum distance (km) from point P to line segment A-B.
    Uses Haversine for the three pairwise distances; the segment-projection
    uses a simple parametric approach on the lat/lon plane which is accurate
    enough for corridor-width checks (sub-50 km segments).
    """
    # Squared lengths on a flat approximation
    dx = lb - la
    dy = lob - loa
    seg_sq = dx * dx + dy * dy
    if seg_sq < 1e-18:
        return haversine_km(lat, lon, la, loa)

    t = ((lat - la) * dx + (lon - loa) * dy) / seg_sq
    t = max(0.0, min(1.0, t))
    proj_lat = la + t * dx
    proj_lon = loa + t * dy
    return haversine_km(lat, lon, proj_lat, proj_lon)
