import datetime
from decimal import Decimal
import pytest
from rest_framework import status
from apps.platform.models import Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.tests.factories import (
    ContractFactory,
    DriverFactory,
    RateCardFactory,
    RateCardLineFactory,
    RouteFactory,
    VehicleFactory,
    VehicleTypeFactory,
    VendorFactory,
)


import uuid


def assign_permission_to_user(user, permission_code: str, company, branch=None):
    module, action = permission_code.split(":")
    perm, _ = Permission.objects.get_or_create(code=permission_code, defaults={"module": module, "action": action})
    code = f"r_{uuid.uuid4().hex[:10]}"
    role = Role.objects.create(code=code, name=f"Role {code}")
    RolePermission.objects.create(role=role, permission=perm)
    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )


@pytest.mark.django_db
def test_unauthenticated_masterdata_access(api_client):
    res = api_client.get("/api/v1/masterdata/vehicles/")
    assert res.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_vehicle_api_actions(api_client):
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "fleet:read", company)
    assign_permission_to_user(user, "fleet:write", company)

    pm_type = VehicleTypeFactory(category="prime_mover")
    tr_type = VehicleTypeFactory(category="trailer")
    pm = VehicleFactory(company=company, vehicle_type=pm_type, current_odometer_km=Decimal("1000.0"))
    tr = VehicleFactory(company=company, vehicle_type=tr_type)

    api_client.force_authenticate(user=user)

    # 1. List vehicles
    res = api_client.get("/api/v1/masterdata/vehicles/")
    assert res.status_code == status.HTTP_200_OK
    assert len(res.json()["results"]) >= 2

    # 2. Attach trailer action
    res_att = api_client.post(
        f"/api/v1/masterdata/vehicles/{pm.id}/attach-trailer/",
        {"trailer_id": str(tr.id), "change_type": "attach"},
        format="json",
    )
    assert res_att.status_code == status.HTTP_201_CREATED

    # 3. Update odometer action
    res_odo = api_client.post(
        f"/api/v1/masterdata/vehicles/{pm.id}/update-odometer/",
        {"new_odometer_km": "1250.0"},
        format="json",
    )
    assert res_odo.status_code == status.HTTP_200_OK
    assert res_odo.json()["current_odometer_km"] == "1250.0"


@pytest.mark.django_db
def test_driver_api_actions(api_client):
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "drivers:read", company)
    assign_permission_to_user(user, "drivers:write", company)

    driver = DriverFactory(company=company, status="active")
    vehicle = VehicleFactory(company=company)

    api_client.force_authenticate(user=user)

    # Assign action
    res_assign = api_client.post(
        f"/api/v1/masterdata/drivers/{driver.id}/assign/",
        {"vehicle_id": str(vehicle.id)},
        format="json",
    )
    assert res_assign.status_code == status.HTTP_201_CREATED

    # Add license action
    res_lic = api_client.post(
        f"/api/v1/masterdata/drivers/{driver.id}/add-license/",
        {
            "license_no": "DXB-LIC-9988",
            "license_class": "Heavy Truck",
            "expiry_date": "2028-12-31",
            "is_current": True,
        },
        format="json",
    )
    assert res_lic.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_rate_card_api_and_rate_lookup(api_client):
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "customers:read", company)
    assign_permission_to_user(user, "customers:write", company)

    contract = ContractFactory(company=company)
    vtype = VehicleTypeFactory()
    route = RouteFactory(company=company)

    card = RateCardFactory(contract=contract, valid_from=datetime.date(2026, 1, 1), status="draft")
    RateCardLineFactory(rate_card=card, vehicle_type=vtype, route=route, rate=Decimal("1500.00"))

    api_client.force_authenticate(user=user)

    # Activate rate card
    res_act = api_client.post(f"/api/v1/masterdata/rate-cards/{card.id}/activate/")
    assert res_act.status_code == status.HTTP_200_OK
    assert res_act.json()["status"] == "active"

    # Rate lookup action on contract
    res_lookup = api_client.post(
        f"/api/v1/masterdata/contracts/{contract.id}/rate-lookup/",
        {
            "charge_type": "freight",
            "vehicle_type_id": str(vtype.id),
            "route_id": str(route.id),
            "date": "2026-05-01",
        },
        format="json",
    )
    assert res_lookup.status_code == status.HTTP_200_OK
    assert res_lookup.json()["rate"] == "1500.00"


@pytest.mark.django_db
def test_masterdata_branch_scoping(api_client):
    company = CompanyFactory()
    branch_a = BranchFactory(company=company)
    branch_b = BranchFactory(company=company)

    veh_a = VehicleFactory(company=company, home_branch=branch_a)
    veh_b = VehicleFactory(company=company, home_branch=branch_b)

    user = UserFactory()
    # User only assigned to Branch A
    assign_permission_to_user(user, "fleet:read", company, branch=branch_a)

    api_client.force_authenticate(user=user)

    res = api_client.get("/api/v1/masterdata/vehicles/")
    assert res.status_code == status.HTTP_200_OK
    units = [item["unit_no"] for item in res.json()["results"]]
    assert veh_a.unit_no in units
    assert veh_b.unit_no not in units


@pytest.mark.django_db
def test_vendor_lookup_endpoint_and_permissions(api_client):
    company = CompanyFactory()
    fuel_vendor = VendorFactory(company=company, name="Adnoc Fuel Station", vendor_type="fuel", status="active")
    workshop_vendor = VendorFactory(company=company, name="Al Rostamani Workshop", vendor_type="workshop", status="active")
    inactive_vendor = VendorFactory(company=company, name="Inactive Vendor", vendor_type="other", status="inactive")

    # 1. Anonymous -> 401
    res_anon = api_client.get("/api/v1/masterdata/vendors/lookup/")
    assert res_anon.status_code == status.HTTP_401_UNAUTHORIZED

    # 2. Fleet Manager with fuel:create / maintenance:read / expenses:read -> can lookup vendors
    fleet_user = UserFactory()
    assign_permission_to_user(fleet_user, "fuel:create", company)
    assign_permission_to_user(fleet_user, "maintenance:read", company)
    api_client.force_authenticate(user=fleet_user)

    res_fleet = api_client.get("/api/v1/masterdata/vendors/lookup/")
    assert res_fleet.status_code == status.HTTP_200_OK
    data = res_fleet.json()
    assert len(data) == 2  # active only
    names = [v["name"] for v in data]
    assert "Adnoc Fuel Station" in names
    assert "Al Rostamani Workshop" in names
    assert "Inactive Vendor" not in names
    # Lightweight fields only: id, name, vendor_type, vendor_code
    assert set(data[0].keys()) == {"id", "name", "vendor_type", "vendor_code"}

    # Filter by vendor_type
    res_filtered = api_client.get("/api/v1/masterdata/vendors/lookup/?vendor_type=fuel")
    assert res_filtered.status_code == status.HTTP_200_OK
    assert len(res_filtered.json()) == 1
    assert res_filtered.json()[0]["name"] == "Adnoc Fuel Station"

    # Fleet Manager cannot access full vendors management endpoint (/vendors/) -> 403
    res_vendors_full = api_client.get("/api/v1/masterdata/vendors/")
    assert res_vendors_full.status_code == status.HTTP_403_FORBIDDEN

    # 3. Ops Manager (has expenses:write or fuel:read) -> gets 200 on lookup, but 403 on full /vendors/
    ops_user = UserFactory()
    assign_permission_to_user(ops_user, "expenses:write", company)
    api_client.force_authenticate(user=ops_user)

    res_ops_lookup = api_client.get("/api/v1/masterdata/vendors/lookup/")
    assert res_ops_lookup.status_code == status.HTTP_200_OK
    assert len(res_ops_lookup.json()) == 2

    res_ops_vendors = api_client.get("/api/v1/masterdata/vendors/")
    assert res_ops_vendors.status_code == status.HTTP_403_FORBIDDEN

    # 4. User with no relevant permissions -> 403 on lookup
    unauth_role_user = UserFactory()
    assign_permission_to_user(unauth_role_user, "trips:read", company)
    api_client.force_authenticate(user=unauth_role_user)

    res_forbidden_lookup = api_client.get("/api/v1/masterdata/vendors/lookup/")
    assert res_forbidden_lookup.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_drivers_permission_enforcement(api_client):
    company = CompanyFactory()
    driver = DriverFactory(company=company, status="active")

    # 1. Anonymous -> 401
    res_anon = api_client.get("/api/v1/masterdata/drivers/")
    assert res_anon.status_code == status.HTTP_401_UNAUTHORIZED

    # 2. User with no drivers:read -> 403 on list and detail
    unauth_user = UserFactory()
    assign_permission_to_user(unauth_user, "fleet:read", company)
    api_client.force_authenticate(user=unauth_user)

    res_list_forbidden = api_client.get("/api/v1/masterdata/drivers/")
    assert res_list_forbidden.status_code == status.HTTP_403_FORBIDDEN

    res_detail_forbidden = api_client.get(f"/api/v1/masterdata/drivers/{driver.id}/")
    assert res_detail_forbidden.status_code == status.HTTP_403_FORBIDDEN

    # 3. User with drivers:read but NOT drivers:write -> 200 on read, 403 on write
    read_only_user = UserFactory()
    assign_permission_to_user(read_only_user, "drivers:read", company)
    api_client.force_authenticate(user=read_only_user)

    res_read = api_client.get("/api/v1/masterdata/drivers/")
    assert res_read.status_code == status.HTTP_200_OK

    res_create_forbidden = api_client.post(
        "/api/v1/masterdata/drivers/",
        {"full_name": "New Driver", "employee_code": "DRV-999"},
        format="json",
    )
    assert res_create_forbidden.status_code == status.HTTP_403_FORBIDDEN

    res_update_forbidden = api_client.patch(
        f"/api/v1/masterdata/drivers/{driver.id}/",
        {"full_name": "Updated Name"},
        format="json",
    )
    assert res_update_forbidden.status_code == status.HTTP_403_FORBIDDEN

    # 4. User with drivers:write -> 200/201 on write actions
    branch = BranchFactory(company=company)
    write_user = UserFactory()
    assign_permission_to_user(write_user, "drivers:read", company)
    assign_permission_to_user(write_user, "drivers:write", company)
    api_client.force_authenticate(user=write_user)

    res_create = api_client.post(
        "/api/v1/masterdata/drivers/",
        {
            "full_name": "Valid Driver",
            "employee_code": "DRV-888",
            "company": str(company.id),
            "home_branch": str(branch.id),
        },
        format="json",
    )
    assert res_create.status_code == status.HTTP_201_CREATED

    res_update = api_client.patch(
        f"/api/v1/masterdata/drivers/{driver.id}/",
        {"full_name": "Updated Name By Write User"},
        format="json",
    )
    assert res_update.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_driver_lookup_endpoint_and_permissions(api_client):
    company = CompanyFactory()
    branch = BranchFactory(company=company, code="DXB")
    active_driver = DriverFactory(company=company, full_name="Active Driver", employee_code="DRV-001", status="active", home_branch=branch)
    inactive_driver = DriverFactory(company=company, full_name="Inactive Driver", employee_code="DRV-002", status="inactive")

    # 1. Anonymous -> 401
    res_anon = api_client.get("/api/v1/masterdata/drivers/lookup/")
    assert res_anon.status_code == status.HTTP_401_UNAUTHORIZED

    # 2. Dispatcher with dispatch:write (no drivers:read) -> can lookup drivers
    disp_user = UserFactory()
    assign_permission_to_user(disp_user, "dispatch:write", company)
    api_client.force_authenticate(user=disp_user)

    res_disp = api_client.get("/api/v1/masterdata/drivers/lookup/")
    assert res_disp.status_code == status.HTTP_200_OK
    data = res_disp.json()
    assert len(data) == 1
    assert data[0]["id"] == str(active_driver.id)
    assert data[0]["full_name"] == "Active Driver"
    assert data[0]["employee_code"] == "DRV-001"
    assert data[0]["home_branch_code"] == "DXB"
    # Ensure inactive drivers are excluded
    assert not any(d["id"] == str(inactive_driver.id) for d in data)

    # Dispatcher gets 403 on full /api/v1/masterdata/drivers/ management endpoint
    res_full_forbidden = api_client.get("/api/v1/masterdata/drivers/")
    assert res_full_forbidden.status_code == status.HTTP_403_FORBIDDEN

    # 3. User with no matching permissions -> 403 on lookup
    unauth_user = UserFactory()
    assign_permission_to_user(unauth_user, "customers:read", company)
    api_client.force_authenticate(user=unauth_user)

    res_unauth = api_client.get("/api/v1/masterdata/drivers/lookup/")
    assert res_unauth.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_drivers_permissions_in_registry():
    from apps.platform.permissions_registry import ALL_PERMISSIONS
    from apps.platform.models import RolePermission, Role

    # Check registry definition
    registry_codes = {item[0] for item in ALL_PERMISSIONS}
    assert "drivers:read" in registry_codes
    assert "drivers:write" in registry_codes

    read_item = next(item for item in ALL_PERMISSIONS if item[0] == "drivers:read")
    write_item = next(item for item in ALL_PERMISSIONS if item[0] == "drivers:write")
    assert read_item == ("drivers:read", "drivers", "read")
    assert write_item == ("drivers:write", "drivers", "write")

    # Check defaults in database
    expected_read_roles = [
        "super_admin",
        "management",
        "ops_manager",
        "dispatcher",
        "fleet_manager",
        "auditor",
        "workshop_manager",
    ]
    for role_code in expected_read_roles:
        role = Role.objects.filter(code=role_code).first()
        if role:
            assert RolePermission.objects.filter(role=role, permission__code="drivers:read").exists(), f"{role_code} missing drivers:read"

    expected_write_roles = ["super_admin", "ops_manager", "fleet_manager"]
    for role_code in expected_write_roles:
        role = Role.objects.filter(code=role_code).first()
        if role:
            assert RolePermission.objects.filter(role=role, permission__code="drivers:write").exists(), f"{role_code} missing drivers:write"

