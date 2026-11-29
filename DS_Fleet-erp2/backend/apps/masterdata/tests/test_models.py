import datetime
from decimal import Decimal
import pytest
from django.db import IntegrityError, transaction
from apps.masterdata.models import (
    City,
    Document,
    Driver,
    DriverLicense,
    Route,
    Vehicle,
    Vendor,
)
from apps.masterdata.tests.factories import (
    CityFactory,
    CompanyFactory,
    CustomerFactory,
    DocumentFactory,
    DocumentTypeFactory,
    DriverFactory,
    DriverLicenseFactory,
    LocationFactory,
    VehicleFactory,
    VehicleTypeFactory,
    VendorFactory,
)


@pytest.mark.django_db
def test_city_uniqueness():
    CityFactory(name="Lahore", province="Punjab", country="Pakistan")
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            City.objects.create(name="Lahore", province="Punjab", country="Pakistan")


@pytest.mark.django_db
def test_vendor_oracle_ref_partial_unique():
    company = CompanyFactory()
    VendorFactory(company=company, vendor_code="V01", oracle_vendor_ref="ORA_V01")

    # Duplicate oracle_vendor_ref in same company should fail
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Vendor.objects.create(
                company=company,
                vendor_code="V02",
                name="Vendor 2",
                vendor_type="parts",
                oracle_vendor_ref="ORA_V01",
            )

    # Multiple NULL oracle_vendor_ref should succeed
    v3 = Vendor.objects.create(
        company=company,
        vendor_code="V03",
        name="Vendor 3",
        vendor_type="parts",
        oracle_vendor_ref=None,
    )
    v4 = Vendor.objects.create(
        company=company,
        vendor_code="V04",
        name="Vendor 4",
        vendor_type="parts",
        oracle_vendor_ref=None,
    )
    assert v3.id is not None and v4.id is not None


@pytest.mark.django_db
def test_vehicle_constraints_and_soft_delete():
    company = CompanyFactory()
    vtype = VehicleTypeFactory()
    veh = VehicleFactory(company=company, vehicle_type=vtype, current_odometer_km=Decimal("5000.0"))

    # Negative odometer fails check constraint
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Vehicle.objects.create(
                company=company,
                home_branch=veh.home_branch,
                vehicle_type=vtype,
                unit_no="U_NEG",
                registration_no="REG_NEG",
                current_odometer_km=Decimal("-10.0"),
            )

    # Soft delete lifecycle
    assert veh in Vehicle.objects.all()
    veh.soft_delete()
    assert veh not in Vehicle.objects.all()
    assert veh in Vehicle.all_objects.all()
    veh.restore()
    assert veh in Vehicle.objects.all()


@pytest.mark.django_db
def test_driver_license_single_current():
    driver = DriverFactory()
    lic1 = DriverLicenseFactory(driver=driver, is_current=True, license_no="DXB_L1")

    # Creating another current license for same driver violates partial unique index
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            DriverLicense.objects.create(
                driver=driver,
                license_no="DXB_L2",
                issue_date=datetime.date(2026, 1, 1),
                expiry_date=datetime.date(2028, 1, 1),
                is_current=True,
            )


@pytest.mark.django_db
def test_document_dates_and_soft_delete():
    company = CompanyFactory()
    doc_type = DocumentTypeFactory()

    # expiry_date earlier than issue_date violates chk_documents_dates
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Document.objects.create(
                company=company,
                document_type=doc_type,
                entity_type="vehicle",
                entity_id=company.id,
                issue_date=datetime.date(2026, 5, 1),
                expiry_date=datetime.date(2026, 4, 1),
            )

    doc = DocumentFactory(company=company, document_type=doc_type)
    assert doc in Document.objects.all()
    doc.soft_delete()
    assert doc not in Document.objects.all()
    assert doc in Document.all_objects.all()


@pytest.mark.django_db
def test_route_distinct_locations_constraint():
    company = CompanyFactory()
    loc = LocationFactory(company=company)

    # origin == destination violates chk_routes_diff_locations
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Route.objects.create(
                company=company,
                route_code="RT_SAME",
                name="Same location route",
                origin_location=loc,
                destination_location=loc,
            )
