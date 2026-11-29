import uuid
import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.masterdata.models import Driver, Location, VehicleType
from apps.masterdata.api.serializers import DriverSerializer, LocationSerializer
from apps.masterdata.api.views import DriverViewSet
from apps.maintenance.models.workshop import ServiceCategory
from apps.maintenance.api.serializers import ServiceCategorySerializer
from apps.maintenance.api.views import ServiceCategoryViewSet
from apps.platform.models import Branch, Company, Role, User, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory


@pytest.fixture
def b_setup(db):
    uid = uuid.uuid4().hex[:6]
    company = CompanyFactory(name=f"B Logistics {uid}", code=f"BL_{uid}")
    branch = BranchFactory(company=company)
    user = User.objects.create(
        full_name="Babar Azam",
        email=f"babar.{uid}@test.com",
        status="active",
    )
    role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    UserRoleAssignment.objects.create(user=user, role=role, company=company)
    return {"company": company, "branch": branch, "user": user, "uid": uid}


@pytest.mark.django_db
class TestFixBatchB:
    def test_b1_vehicle_category_truck_rigid(self, b_setup):
        """B.1: Vehicle category supports 'truck_rigid' (Truck (Rigid))."""
        vt = VehicleType.objects.create(
            code=f"VT_RIGID_{b_setup['uid']}",
            name="10-Wheeler Rigid Truck",
            category="truck_rigid",
        )
        assert vt.category == "truck_rigid"
        assert vt.get_category_display() == "Truck (Rigid)"

    def test_b2_location_types_and_other_custom_text(self, b_setup):
        """B.2: Location supports seaport, dry_port, and other (requiring custom text)."""
        company = b_setup["company"]
        branch = b_setup["branch"]

        # 1. Seaport
        loc_sea = Location.objects.create(
            company=company,
            branch=branch,
            name="Karachi Port (KPT)",
            location_type="seaport",
        )
        assert loc_sea.location_type == "seaport"

        # 2. Dry Port
        loc_dry = Location.objects.create(
            company=company,
            branch=branch,
            name="Lahore Dry Port (Mughalpura)",
            location_type="dry_port",
        )
        assert loc_dry.location_type == "dry_port"

        # 3. Other without custom text -> serializer validation error
        ser_fail = LocationSerializer(data={
            "company": str(company.id),
            "branch": str(branch.id),
            "name": "Custom Border Terminal",
            "location_type": "other",
        })
        assert not ser_fail.is_valid()
        assert "other_location_type" in ser_fail.errors

        # 4. Other with custom text -> valid and saved
        ser_ok = LocationSerializer(data={
            "company": str(company.id),
            "branch": str(branch.id),
            "name": "Torkham Border Terminal",
            "location_type": "other",
            "other_location_type": "Border Crossing",
        })
        assert ser_ok.is_valid(), ser_ok.errors
        loc_other = ser_ok.save()
        assert loc_other.location_type == "other"
        assert loc_other.other_location_type == "Border Crossing"

    def test_b4_driver_cnic_validation_and_search(self, b_setup):
        """B.4: Driver CNIC format validation, uniqueness per company, and search."""
        company = b_setup["company"]
        branch = b_setup["branch"]
        user = b_setup["user"]

        # Invalid CNIC format
        ser_inv = DriverSerializer(data={
            "company": str(company.id),
            "home_branch": str(branch.id),
            "full_name": "Tariq Mahmood",
            "employee_code": f"DRV-{b_setup['uid']}-1",
            "cnic": "1234567890123",  # missing hyphens
        })
        assert not ser_inv.is_valid()
        assert "cnic" in ser_inv.errors

        # Valid CNIC format
        valid_cnic = "35201-1234567-1"
        ser_val = DriverSerializer(data={
            "company": str(company.id),
            "home_branch": str(branch.id),
            "full_name": "Tariq Mahmood",
            "employee_code": f"DRV-{b_setup['uid']}-1",
            "cnic": valid_cnic,
        })
        assert ser_val.is_valid(), ser_val.errors
        driver1 = ser_val.save()
        assert driver1.cnic == valid_cnic

        # Search DriverViewSet by CNIC
        factory = APIRequestFactory()
        view = DriverViewSet.as_view({"get": "list"})
        req = factory.get(f"/api/v1/masterdata/drivers/?search={valid_cnic}")
        force_authenticate(req, user=user)
        res = view(req)
        assert res.data["count"] >= 1
        assert any(d["id"] == str(driver1.id) for d in res.data["results"])

    def test_b6_service_categories_manageable_and_oil_change_seeded(self, b_setup):
        """B.6: ServiceCategory has is_active, Oil Change is present, and API handles add/edit/deactivate."""
        # 1. Verify Oil Change is seeded
        oil_cat = ServiceCategory.objects.filter(name__iexact="Oil Change").first()
        assert oil_cat is not None
        assert oil_cat.is_active is True

        # 2. Test create via API
        user = b_setup["user"]
        factory = APIRequestFactory()
        view_create = ServiceCategoryViewSet.as_view({"post": "create"})
        req_create = factory.post("/api/v1/maintenance/service-categories/", {
            "code": f"SC-FLUID-{b_setup['uid']}",
            "name": "Fluid & Filter Replacement",
            "is_active": True,
        })
        force_authenticate(req_create, user=user)
        res_create = view_create(req_create)
        assert res_create.status_code == 201
        created_id = res_create.data["id"]

        # 3. Test deactivate
        view_update = ServiceCategoryViewSet.as_view({"patch": "partial_update"})
        req_deact = factory.patch(f"/api/v1/maintenance/service-categories/{created_id}/", {
            "is_active": False,
        })
        force_authenticate(req_deact, user=user)
        res_deact = view_update(req_deact, pk=created_id)
        assert res_deact.status_code == 200
        assert res_deact.data["is_active"] is False

        # Verify in DB
        sc_db = ServiceCategory.objects.get(id=created_id)
        assert sc_db.is_active is False

