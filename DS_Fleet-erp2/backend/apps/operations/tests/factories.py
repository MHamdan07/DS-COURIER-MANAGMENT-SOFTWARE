from decimal import Decimal
import factory
from django.utils import timezone

from apps.masterdata.tests.factories import (
    CustomerFactory,
    DriverFactory,
    LocationFactory,
    RateCardLineFactory,
    RouteFactory,
    VehicleFactory,
    VehicleTypeFactory,
)
from apps.operations.models import (
    RRR,
    Dispatch,
    Job,
    JobCharge,
    JobCommunication,
    OperationException,
    RRRLine,
    Trip,
    TripEvent,
    TripReading,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory


class RRRFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RRR

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    rrr_no = factory.Sequence(lambda n: f"DXB-RRR-{n:04d}")
    request_date = factory.LazyFunction(lambda: timezone.now().date())
    customer = factory.LazyAttribute(lambda o: CustomerFactory(company=o.company, owner_branch=o.branch))
    pickup_location = factory.LazyAttribute(lambda o: LocationFactory(company=o.company, branch=o.branch))
    destination_location = factory.LazyAttribute(lambda o: LocationFactory(company=o.company, branch=o.branch))
    required_at = factory.LazyFunction(timezone.now)
    priority = "normal"
    status = "draft"


class RRRLineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RRRLine

    rrr = factory.SubFactory(RRRFactory)
    vehicle_type = factory.SubFactory(VehicleTypeFactory)
    quantity = 1
    driver_required = True


class JobFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Job

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    job_no = factory.Sequence(lambda n: f"DXB-JOB-{n:04d}")
    rrr = factory.SubFactory(RRRFactory)
    rrr_line = factory.LazyAttribute(lambda o: RRRLineFactory(rrr=o.rrr))
    customer = factory.LazyAttribute(lambda o: o.rrr.customer)
    pickup_location = factory.LazyAttribute(lambda o: o.rrr.pickup_location)
    delivery_location = factory.LazyAttribute(lambda o: o.rrr.destination_location)
    status = "new"


class JobChargeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = JobCharge

    job = factory.SubFactory(JobFactory)
    charge_type = "freight"
    quantity = Decimal("1.00")
    rate = Decimal("500.00")
    source = "rate_card"


class JobCommunicationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = JobCommunication

    job = factory.SubFactory(JobFactory)
    channel = "call"
    party = "customer"
    summary = "Confirmed scheduled pickup window."
    occurred_at = factory.LazyFunction(timezone.now)


class DispatchFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Dispatch

    job = factory.SubFactory(JobFactory)
    vehicle = factory.LazyAttribute(
        lambda o: VehicleFactory(
            company=o.job.company,
            home_branch=o.job.branch,
            vehicle_type__category="prime_mover",
        )
    )
    driver = factory.LazyAttribute(
        lambda o: DriverFactory(company=o.job.company, home_branch=o.job.branch)
    )
    planned_departure_at = factory.LazyFunction(timezone.now)
    status = "planned"
    is_active = True


class TripFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Trip

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    trip_no = factory.Sequence(lambda n: f"DXB-TRP-{n:04d}")
    job = factory.SubFactory(JobFactory)
    vehicle = factory.LazyAttribute(
        lambda o: VehicleFactory(
            company=o.company,
            home_branch=o.branch,
            vehicle_type__category="prime_mover",
        )
    )
    driver = factory.LazyAttribute(
        lambda o: DriverFactory(company=o.company, home_branch=o.branch)
    )
    dispatch = factory.LazyAttribute(
        lambda o: DispatchFactory(
            job=o.job,
            vehicle=o.vehicle,
            driver=o.driver,
            status="confirmed",
        )
    )
    start_location = factory.LazyAttribute(lambda o: o.job.pickup_location)
    start_odometer_km = Decimal("1000.0")
    status = "created"


class TripReadingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TripReading

    trip = factory.SubFactory(TripFactory)
    reading_type = "start_odometer"
    value = Decimal("1000.00")
    source = "manual"
    is_accepted = True


class TripEventFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TripEvent

    trip = factory.SubFactory(TripFactory)
    event_type = "status_change"
    occurred_at = factory.LazyFunction(timezone.now)


class OperationExceptionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OperationException

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    exception_type = "delay"
    source_module = "operations"
    trip = factory.LazyAttribute(lambda o: TripFactory(company=o.company, branch=o.branch))
    status = "open"
