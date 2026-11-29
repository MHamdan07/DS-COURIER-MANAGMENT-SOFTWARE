import datetime
from decimal import Decimal
import uuid
import factory
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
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


class VehicleTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VehicleType

    code = factory.Sequence(lambda n: f"VT_{uuid.uuid4().hex[:6]}_{n}")
    name = factory.Sequence(lambda n: f"Vehicle Type {n}")
    category = "prime_mover"


class CityFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = City

    name = factory.Sequence(lambda n: f"City_{n}")
    province = "Punjab"
    country = "Pakistan"


class VendorFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Vendor

    company = factory.SubFactory(CompanyFactory)
    vendor_code = factory.Sequence(lambda n: f"VEND_{n}")
    name = factory.Sequence(lambda n: f"Vendor {n}")
    vendor_type = "workshop"
    status = "active"


class DocumentTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DocumentType

    code = factory.Sequence(lambda n: f"DOCTYPE_{n}")
    name = factory.Sequence(lambda n: f"Document Type {n}")
    applies_to = "vehicle"
    requires_expiry = True
    alert_days_before = 30


class DocumentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Document

    company = factory.SubFactory(CompanyFactory)
    document_type = factory.SubFactory(DocumentTypeFactory)
    entity_type = "vehicle"
    entity_id = factory.Faker("uuid4")
    document_no = factory.Sequence(lambda n: f"DOC_{n}")
    issue_date = factory.LazyFunction(lambda: datetime.date(2026, 1, 1))
    expiry_date = factory.LazyFunction(lambda: datetime.date(2027, 1, 1))
    status = "valid"


class TrackerDeviceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TrackerDevice

    company = factory.SubFactory(CompanyFactory)
    device_id = factory.Sequence(lambda n: f"TRK_{n}")
    provider = "Teltonika"
    status = "active"


class VehicleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Vehicle

    company = factory.SubFactory(CompanyFactory)
    home_branch = factory.SubFactory(BranchFactory, company=factory.SelfAttribute("..company"))
    vehicle_type = factory.SubFactory(VehicleTypeFactory)
    unit_no = factory.Sequence(lambda n: f"U_{n:04d}")
    registration_no = factory.Sequence(lambda n: f"DXB_{n:04d}")
    year = 2024
    current_odometer_km = Decimal("1000.0")
    current_status = "available"
    ownership_status = "owned"


class VehicleAttachmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VehicleAttachment

    prime_mover = factory.SubFactory(VehicleFactory, vehicle_type__category="prime_mover")
    trailer = factory.SubFactory(
        VehicleFactory,
        company=factory.SelfAttribute("..prime_mover.company"),
        home_branch=factory.SelfAttribute("..prime_mover.home_branch"),
        vehicle_type__category="trailer",
    )
    attached_at = factory.LazyFunction(datetime.datetime.now)
    change_type = "attach"


class DriverFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Driver

    company = factory.SubFactory(CompanyFactory)
    home_branch = factory.SubFactory(BranchFactory, company=factory.SelfAttribute("..company"))
    employee_code = factory.Sequence(lambda n: f"DRV_{n:04d}")
    full_name = factory.Sequence(lambda n: f"Driver {n}")
    status = "active"


class DriverLicenseFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DriverLicense

    driver = factory.SubFactory(DriverFactory)
    license_no = factory.Sequence(lambda n: f"LIC_{n:06d}")
    license_class = "Category 6 (Heavy Truck)"
    issue_date = factory.LazyFunction(lambda: datetime.date(2025, 1, 1))
    expiry_date = factory.LazyFunction(lambda: datetime.date(2027, 1, 1))
    is_current = True


class DriverAssignmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DriverAssignment

    driver = factory.SubFactory(DriverFactory)
    vehicle = factory.SubFactory(VehicleFactory, company=factory.SelfAttribute("..driver.company"))
    assigned_from = factory.LazyFunction(datetime.datetime.now)


class CustomerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Customer

    company = factory.SubFactory(CompanyFactory)
    customer_code = factory.Sequence(lambda n: f"CUST_{n:04d}")
    name = factory.Sequence(lambda n: f"Customer {n}")
    tax_registration_no = factory.Sequence(lambda n: f"100{n:012d}")
    status = "active"


class CustomerContactFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CustomerContact

    customer = factory.SubFactory(CustomerFactory)
    name = factory.Sequence(lambda n: f"Contact {n}")
    contact_role = "operations"


class LocationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Location

    company = factory.SubFactory(CompanyFactory)
    location_type = "depot"
    name = factory.Sequence(lambda n: f"Location {n}")
    status = "active"


class RouteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Route

    company = factory.SubFactory(CompanyFactory)
    route_code = factory.Sequence(lambda n: f"RT_{n:03d}")
    name = factory.Sequence(lambda n: f"Route {n}")
    origin_location = factory.SubFactory(LocationFactory, company=factory.SelfAttribute("..company"))
    destination_location = factory.SubFactory(LocationFactory, company=factory.SelfAttribute("..company"))
    standard_distance_km = Decimal("120.0")
    standard_duration_hours = Decimal("2.5")
    status = "active"


class ContractFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Contract

    company = factory.SubFactory(CompanyFactory)
    customer = factory.SubFactory(CustomerFactory, company=factory.SelfAttribute("..company"))
    contract_no = factory.Sequence(lambda n: f"CNT_{n:04d}")
    contract_type = "per_trip"
    start_date = factory.LazyFunction(lambda: datetime.date(2026, 1, 1))
    status = "active"


class RateCardFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RateCard

    contract = factory.SubFactory(ContractFactory)
    valid_from = factory.LazyFunction(lambda: datetime.date(2026, 1, 1))
    status = "draft"


class RateCardLineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RateCardLine

    rate_card = factory.SubFactory(RateCardFactory)
    charge_type = "freight"
    vehicle_type = factory.SubFactory(VehicleTypeFactory)
    unit = "per_trip"
    rate = Decimal("850.00")


class IncidentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Incident

    company = factory.SubFactory(CompanyFactory)
    incident_type = "incident"
    occurred_at = factory.LazyFunction(datetime.datetime.now)
    description = "Minor scrape during yard maneuvering"
