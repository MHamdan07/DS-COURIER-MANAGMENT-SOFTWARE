from datetime import timedelta
from decimal import Decimal
import pytest
from django.db import IntegrityError
from django.utils import timezone

from apps.masterdata.tests.factories import LocationFactory, VehicleFactory, DriverFactory
from apps.operations.models import (
    RRR,
    Job,
    JobCharge,
    Dispatch,
    Trip,
    TripReading,
    OperationException,
)
from apps.operations.tests.factories import (
    RRRFactory,
    RRRLineFactory,
    JobFactory,
    JobChargeFactory,
    DispatchFactory,
    TripFactory,
    TripReadingFactory,
    OperationExceptionFactory,
)


@pytest.mark.django_db
class TestRRRModel:
    def test_different_locations_constraint(self):
        loc = LocationFactory()
        with pytest.raises(IntegrityError):
            RRRFactory(pickup_location=loc, destination_location=loc)

    def test_delivery_at_before_required_at_constraint(self):
        now = timezone.now()
        with pytest.raises(IntegrityError):
            RRRFactory(
                required_at=now,
                required_delivery_at=now - timedelta(hours=1),
            )

    def test_unique_company_rrr_no(self):
        rrr1 = RRRFactory(rrr_no="DXB-RRR-0001")
        with pytest.raises(IntegrityError):
            RRRFactory(company=rrr1.company, rrr_no="DXB-RRR-0001")

    def test_line_quantity_positive(self):
        with pytest.raises(IntegrityError):
            RRRLineFactory(quantity=0)

    def test_soft_delete(self):
        rrr = RRRFactory()
        rrr.soft_delete()
        assert rrr.deleted_at is not None
        assert RRR.objects.filter(id=rrr.id).count() == 0
        assert RRR.all_objects.filter(id=rrr.id).count() == 1


@pytest.mark.django_db
class TestJobModel:
    def test_unique_company_job_no(self):
        job1 = JobFactory(job_no="DXB-JOB-0001")
        with pytest.raises(IntegrityError):
            JobFactory(company=job1.company, job_no="DXB-JOB-0001")

    def test_job_charge_auto_computes_amount(self):
        charge = JobChargeFactory(quantity=Decimal("3.00"), rate=Decimal("150.00"))
        assert charge.amount == Decimal("450.00")

    def test_soft_delete(self):
        job = JobFactory()
        job.soft_delete()
        assert job.deleted_at is not None
        assert Job.objects.filter(id=job.id).count() == 0
        assert Job.all_objects.filter(id=job.id).count() == 1


@pytest.mark.django_db
class TestDispatchModel:
    def test_eta_before_planned_departure_constraint(self):
        now = timezone.now()
        with pytest.raises(IntegrityError):
            DispatchFactory(
                planned_departure_at=now,
                eta_at=now - timedelta(minutes=10),
            )

    def test_unique_active_dispatch_per_job(self):
        job = JobFactory()
        DispatchFactory(job=job, is_active=True)
        with pytest.raises(IntegrityError):
            DispatchFactory(job=job, is_active=True)


@pytest.mark.django_db
class TestTripModel:
    def test_unique_company_trip_no(self):
        trip1 = TripFactory(trip_no="DXB-TRP-0001")
        with pytest.raises(IntegrityError):
            TripFactory(company=trip1.company, trip_no="DXB-TRP-0001")

    def test_odometer_constraint(self):
        with pytest.raises(IntegrityError):
            TripFactory(start_odometer_km=Decimal("5000.0"), end_odometer_km=Decimal("4999.0"))

    def test_unique_open_trip_per_vehicle(self):
        vehicle = VehicleFactory(vehicle_type__category="prime_mover")
        TripFactory(vehicle=vehicle, status="in_transit")
        with pytest.raises(IntegrityError):
            TripFactory(vehicle=vehicle, status="created")

    def test_unique_open_trip_per_driver(self):
        driver = DriverFactory()
        TripFactory(driver=driver, status="dispatched")
        with pytest.raises(IntegrityError):
            TripFactory(driver=driver, status="started")

    def test_unique_accepted_reading_per_trip_and_type(self):
        trip = TripFactory()
        TripReadingFactory(trip=trip, reading_type="start_odometer", is_accepted=True)
        with pytest.raises(IntegrityError):
            TripReadingFactory(trip=trip, reading_type="start_odometer", is_accepted=True)


@pytest.mark.django_db
class TestExceptionModel:
    def test_unique_open_exception_constraint(self):
        trip = TripFactory()
        OperationExceptionFactory(
            company=trip.company,
            trip=trip,
            exception_type="delay",
            status="open",
        )
        with pytest.raises(IntegrityError):
            OperationExceptionFactory(
                company=trip.company,
                trip=trip,
                exception_type="delay",
                status="open",
            )
