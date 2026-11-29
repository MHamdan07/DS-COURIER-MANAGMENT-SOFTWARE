import datetime
from decimal import Decimal
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.masterdata.tests.factories import (
    BranchFactory,
    CompanyFactory,
    RouteFactory,
    TrackerDeviceFactory,
    VehicleFactory,
)
from apps.operations.tests.factories import TripFactory
from apps.platform.tests.factories import UserFactory
from apps.tracking.models import (
    DeviceStatus,
    Geofence,
    RouteCorridorPoint,
    TelemetryPoint,
)
from apps.tracking.tests.factories import (
    DeviceStatusFactory,
    GeofenceFactory,
    RouteCorridorPointFactory,
    TelemetryPointFactory,
)


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_user():
    user = UserFactory()
    user.is_superuser = True
    return user


@pytest.mark.django_db
class TestDeviceStatusAPI:
    def test_api_device_status_list_requires_auth(self, api_client):
        res = api_client.get("/api/v1/tracking/device-status/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

    def test_api_device_status_list_authenticated(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        device = TrackerDeviceFactory(company=company)
        vehicle = VehicleFactory(company=company, tracker_device=device)
        ds = DeviceStatus.objects.create(
            tracker_device=device,
            vehicle=vehicle,
            last_communication_at=timezone.now(),
            movement_status="moving",
        )
        res = api_client.get("/api/v1/tracking/device-status/")
        assert res.status_code == status.HTTP_200_OK
        assert len(res.data) >= 1

    def test_api_device_status_retrieve(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        device = TrackerDeviceFactory(company=company)
        vehicle = VehicleFactory(company=company, tracker_device=device)
        ds = DeviceStatus.objects.create(
            tracker_device=device,
            vehicle=vehicle,
            last_communication_at=timezone.now(),
            movement_status="moving",
        )
        res = api_client.get(f"/api/v1/tracking/device-status/{ds.id}/")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["id"] == str(ds.id)


@pytest.mark.django_db
class TestGeofenceAPI:
    def test_api_geofence_no_delete(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        gf = Geofence.objects.create(
            company=company,
            name="Protected Depot",
            shape_type="circle",
            center_latitude=Decimal("25.2000"),
            center_longitude=Decimal("55.2700"),
            radius_m=500,
        )
        # DELETE must return 405 Method Not Allowed
        res = api_client.delete(f"/api/v1/tracking/geofences/{gf.id}/")
        assert res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
        # Also check under /tracking/ prefix
        res2 = api_client.delete(f"/tracking/geofences/{gf.id}/")
        assert res2.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
        # Geofence still exists in DB
        assert Geofence.objects.filter(id=gf.id).exists()

    def test_api_geofence_create_and_validation(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()

        # Valid circle
        payload = {
            "company": str(company.id),
            "name": "Sharjah Warehouse",
            "shape_type": "circle",
            "center_latitude": 25.3500,
            "center_longitude": 55.4000,
            "radius_m": 750,
            "status": "active",
        }
        res = api_client.post("/api/v1/tracking/geofences/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED
        assert res.data["name"] == "Sharjah Warehouse"

        # Invalid circle (missing radius)
        invalid_payload = {
            "company": str(company.id),
            "name": "Invalid Circle",
            "shape_type": "circle",
            "center_latitude": 25.3500,
            "center_longitude": 55.4000,
        }
        res = api_client.post("/api/v1/tracking/geofences/", invalid_payload, format="json")
        assert res.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestRouteCorridorAPI:
    def test_api_route_corridor_full_crud(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        route = RouteFactory(company=company)

        # 1. Create
        create_payload = {
            "route": str(route.id),
            "sequence_no": 1,
            "latitude": 25.2048,
            "longitude": 55.2708,
            "corridor_width_m": 1200,
        }
        create_res = api_client.post(
            "/api/v1/tracking/route-corridor-points/", create_payload, format="json"
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        cp_id = create_res.data["id"]

        # 2. Patch
        patch_res = api_client.patch(
            f"/api/v1/tracking/route-corridor-points/{cp_id}/",
            {"corridor_width_m": 1500},
            format="json",
        )
        assert patch_res.status_code == status.HTTP_200_OK
        assert patch_res.data["corridor_width_m"] == 1500

        # 3. Delete (allowed for corridor points per backup)
        del_res = api_client.delete(f"/api/v1/tracking/route-corridor-points/{cp_id}/")
        assert del_res.status_code == status.HTTP_204_NO_CONTENT
        assert not RouteCorridorPoint.objects.filter(id=cp_id).exists()


@pytest.mark.django_db
class TestTelemetryAPI:
    def test_api_telemetry_requires_vehicle_or_trip(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        res = api_client.get("/api/v1/tracking/telemetry/")
        assert res.status_code == status.HTTP_400_BAD_REQUEST

    def test_api_telemetry_max_window(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        vehicle = VehicleFactory(company=company)

        t_start = timezone.now() - datetime.timedelta(days=40)
        t_end = timezone.now()

        from_str = t_start.strftime("%Y-%m-%dT%H:%M:%SZ")
        to_str = t_end.strftime("%Y-%m-%dT%H:%M:%SZ")

        res = api_client.get(
            f"/api/v1/tracking/telemetry/?vehicle_id={vehicle.id}&from_dt={from_str}&to_dt={to_str}"
        )
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "31 days" in str(res.data)

    def test_api_trip_replay(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        device = TrackerDeviceFactory(company=company)
        vehicle = VehicleFactory(company=company, home_branch=branch, tracker_device=device)
        trip = TripFactory(company=company, branch=branch, vehicle=vehicle)

        now = timezone.now()
        TelemetryPoint.objects.create(
            tracker_device=device,
            vehicle=vehicle,
            trip=trip,
            recorded_at=now - datetime.timedelta(minutes=10),
            latitude=Decimal("25.2000"),
            longitude=Decimal("55.2700"),
        )
        TelemetryPoint.objects.create(
            tracker_device=device,
            vehicle=vehicle,
            trip=trip,
            recorded_at=now,
            latitude=Decimal("25.2100"),
            longitude=Decimal("55.2800"),
        )

        res = api_client.get(f"/api/v1/tracking/trip-replay/{trip.id}/")
        assert res.status_code == status.HTTP_200_OK
        assert len(res.data) == 2
        assert float(res.data[0]["latitude"]) == pytest.approx(25.2000)
        assert float(res.data[1]["latitude"]) == pytest.approx(25.2100)
