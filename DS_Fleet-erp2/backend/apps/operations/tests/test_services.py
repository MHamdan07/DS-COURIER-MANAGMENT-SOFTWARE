from datetime import timedelta
from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from core.exceptions import PermissionDeniedError
from apps.masterdata.models import Contract, RateCard, RateCardLine
from apps.masterdata.tests.factories import (
    ContractFactory,
    CustomerFactory,
    DriverFactory,
    LocationFactory,
    RateCardFactory,
    RateCardLineFactory,
    RouteFactory,
    VehicleFactory,
    VehicleTypeFactory,
)
from apps.operations.models import (
    RRR,
    Dispatch,
    DispatchStatus,
    ExceptionStatus,
    ExceptionType,
    Job,
    JobStatus,
    OperationException,
    RRRLine,
    RRRStatus,
    Trip,
    TripReading,
    TripReadingType,
    TripStatus,
)
from apps.operations.services import (
    add_job_charge,
    cancel_dispatch,
    cancel_rrr,
    confirm_dispatch,
    create_jobs_for_rrr,
    create_rrr,
    detect_delays,
    handle_dispatch_approval_decision,
    handle_job_approval_decision,
    handle_rrr_approval_decision,
    mark_job_ready,
    plan_dispatch,
    raise_exception,
    record_communication,
    record_trip_reading,
    resolve_exception,
    submit_rrr,
    transition_trip_status,
)
from apps.operations.tests.factories import (
    DispatchFactory,
    JobFactory,
    RRRFactory,
    RRRLineFactory,
    TripFactory,
    TripReadingFactory,
)
from apps.platform.models import ApprovalRequest, ApprovalRule, NumberSequence, Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory


def setup_test_sequences(company, branch):
    for doc_type, prefix in [("rrr", f"{branch.code}-RRR"), ("job", f"{branch.code}-JOB"), ("trip", f"{branch.code}-TRP")]:
        NumberSequence.objects.get_or_create(
            company=company,
            branch=branch,
            document_type=doc_type,
            fiscal_year=timezone.now().year,
            defaults={
                "prefix": prefix,
                "padding": 4,
                "reset_policy": "yearly",
                "next_number": 1,
            },
        )


@pytest.mark.django_db
class TestApprovalHandlers:
    def test_rrr_approved_creates_jobs(self):
        rrr = RRRFactory(status=RRRStatus.SUBMITTED)
        setup_test_sequences(rrr.company, rrr.branch)
        vt = VehicleTypeFactory(category="prime_mover")
        line = RRRLineFactory(rrr=rrr, vehicle_type=vt, quantity=2)
        approver = UserFactory()
        approver.is_superuser = True

        handle_rrr_approval_decision(rrr, "approved", approver)
        rrr.refresh_from_db()

        assert rrr.status == RRRStatus.JOB_CREATED
        assert Job.objects.filter(rrr=rrr).count() == 2

    def test_rrr_rejected_reverts_to_draft(self):
        rrr = RRRFactory(status=RRRStatus.SUBMITTED)
        approver = UserFactory()
        approver.is_superuser = True

        handle_rrr_approval_decision(rrr, "rejected", approver)
        rrr.refresh_from_db()
        assert rrr.status == RRRStatus.DRAFT

    def test_job_approved_becomes_ready(self):
        job = JobFactory(status=JobStatus.NEW)
        approver = UserFactory()
        approver.is_superuser = True

        handle_job_approval_decision(job, "approved", approver)
        job.refresh_from_db()
        assert job.status == JobStatus.READY

    def test_job_rejected_stays_new(self):
        job = JobFactory(status=JobStatus.NEW)
        approver = UserFactory()
        approver.is_superuser = True

        handle_job_approval_decision(job, "rejected", approver)
        job.refresh_from_db()
        assert job.status == JobStatus.NEW

    def test_dispatch_approved_becomes_authorized(self):
        dispatch = DispatchFactory(status=DispatchStatus.PLANNED)
        approver = UserFactory()
        approver.is_superuser = True

        handle_dispatch_approval_decision(dispatch, "approved", approver)
        dispatch.refresh_from_db()
        assert dispatch.status == DispatchStatus.AUTHORIZED
        assert dispatch.authorized_by == approver

    def test_dispatch_rejected_cancelled_and_releases_resources(self):
        job = JobFactory(status=JobStatus.ASSIGNED)
        vehicle = VehicleFactory(
            company=job.company,
            home_branch=job.branch,
            current_status="assigned",
            vehicle_type__category="prime_mover",
        )
        dispatch = DispatchFactory(
            job=job,
            vehicle=vehicle,
            status=DispatchStatus.PLANNED,
            is_active=True,
        )
        approver = UserFactory()
        approver.is_superuser = True

        handle_dispatch_approval_decision(dispatch, "rejected", approver)
        dispatch.refresh_from_db()
        job.refresh_from_db()
        vehicle.refresh_from_db()

        assert dispatch.status == DispatchStatus.CANCELLED
        assert not dispatch.is_active
        assert job.status == JobStatus.READY
        assert vehicle.current_status == "available"


@pytest.mark.django_db
class TestRRRService:
    def test_create_and_submit_rrr_auto_approval_creates_jobs(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)
        customer = CustomerFactory(company=company, owner_branch=branch)
        loc1 = LocationFactory(company=company, branch=branch)
        loc2 = LocationFactory(company=company, branch=branch)
        vt = VehicleTypeFactory(category="prime_mover")
        creator = UserFactory()
        creator.is_superuser = True

        rrr = create_rrr(
            company=company,
            branch=branch,
            customer=customer,
            pickup_location=loc1,
            destination_location=loc2,
            required_at=timezone.now() + timedelta(days=1),
            lines_data=[{"vehicle_type_id": str(vt.id), "quantity": 1}],
            user=creator,
        )
        assert rrr.status == RRRStatus.DRAFT
        assert rrr.lines.count() == 1

        # Submit without approval rules -> auto-approves and creates jobs
        submit_rrr(rrr, user=creator)
        rrr.refresh_from_db()
        assert rrr.status == RRRStatus.JOB_CREATED
        assert rrr.jobs.count() == 1

    def test_cancel_rrr_closes_pending_approval(self):
        rrr = RRRFactory(status=RRRStatus.SUBMITTED)
        user = UserFactory()
        user.is_superuser = True
        app_req = ApprovalRequest.objects.create(
            company=rrr.company,
            document_type="rrr",
            document_id=rrr.id,
            amount=Decimal("0.00"),
            requested_by=user,
            current_level=1,
            required_levels=1,
            status="pending",
        )

        cancel_rrr(rrr, user=user)
        rrr.refresh_from_db()
        app_req.refresh_from_db()

        assert rrr.status == RRRStatus.CANCELLED
        assert app_req.status == "rejected"


@pytest.mark.django_db
class TestJobService:
    def test_job_creation_with_rate_card_matches_route_and_vehicle_type(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)
        customer = CustomerFactory(company=company, owner_branch=branch)
        loc1 = LocationFactory(company=company, branch=branch)
        loc2 = LocationFactory(company=company, branch=branch)
        route = RouteFactory(company=company, origin_location=loc1, destination_location=loc2)
        contract = ContractFactory(company=company, customer=customer, status="active")
        vt = VehicleTypeFactory(category="prime_mover")

        rate_card = RateCardFactory(
            contract=contract,
            status="active",
            valid_from=timezone.now().date() - timedelta(days=10),
            valid_to=timezone.now().date() + timedelta(days=10),
        )
        rc_line = RateCardLineFactory(
            rate_card=rate_card,
            vehicle_type=vt,
            route=route,
            unit="per_trip",
            rate=Decimal("750.00"),
        )

        rrr = RRRFactory(
            company=company,
            branch=branch,
            customer=customer,
            pickup_location=loc1,
            destination_location=loc2,
            route=route,
            contract=contract,
            request_date=timezone.now().date(),
        )
        line = RRRLineFactory(rrr=rrr, vehicle_type=vt, quantity=1)

        jobs = create_jobs_for_rrr(rrr)
        assert len(jobs) == 1
        job = jobs[0]
        assert job.charges.count() == 1
        charge = job.charges.first()
        assert charge.rate == Decimal("750.00")
        assert charge.amount == Decimal("750.00")
        assert charge.rate_card_line == rc_line

    def test_job_creation_without_rate_card_raises_missing_rate_exception(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)
        rrr = RRRFactory(company=company, branch=branch, request_date=timezone.now().date())
        vt = VehicleTypeFactory(category="prime_mover")
        RRRLineFactory(rrr=rrr, vehicle_type=vt, quantity=1)

        jobs = create_jobs_for_rrr(rrr)
        assert len(jobs) == 1
        job = jobs[0]

        ex = OperationException.objects.filter(
            job=job,
            exception_type=ExceptionType.MISSING_RATE,
            status=ExceptionStatus.OPEN,
        ).first()
        assert ex is not None


@pytest.mark.django_db
class TestDispatchAndTripService:
    def test_plan_dispatch_and_confirm_creates_trip(self):
        job = JobFactory(status=JobStatus.READY)
        setup_test_sequences(job.company, job.branch)
        vehicle = VehicleFactory(
            company=job.company,
            home_branch=job.branch,
            vehicle_type__category="prime_mover",
            current_status="available",
        )
        driver = DriverFactory(
            company=job.company,
            home_branch=job.branch,
            status="active",
        )
        planner = UserFactory()
        planner.is_superuser = True

        # Plan dispatch (auto-authorized since no dispatch approval rule)
        dispatch = plan_dispatch(
            job=job,
            vehicle=vehicle,
            driver=driver,
            planned_departure_at=timezone.now(),
            user=planner,
        )
        assert dispatch.status == DispatchStatus.AUTHORIZED
        assert dispatch.authorized_by == planner

        # Confirm dispatch
        trip = confirm_dispatch(dispatch, user=planner)
        dispatch.refresh_from_db()
        job.refresh_from_db()
        vehicle.refresh_from_db()

        assert dispatch.status == DispatchStatus.CONFIRMED
        assert job.status == JobStatus.DISPATCHED
        assert vehicle.current_status == "on_trip"
        assert trip.status == TripStatus.DISPATCHED
        assert trip.events.count() == 2  # created + dispatched

    def test_replan_same_vehicle_and_driver_after_return_closed(self):
        job1 = JobFactory(status=JobStatus.READY)
        setup_test_sequences(job1.company, job1.branch)
        vehicle = VehicleFactory(
            company=job1.company,
            home_branch=job1.branch,
            vehicle_type__category="prime_mover",
            current_status="available",
        )
        driver = DriverFactory(
            company=job1.company,
            home_branch=job1.branch,
            status="active",
        )
        user = UserFactory()
        user.is_superuser = True

        # 1. Plan and confirm first dispatch
        dispatch1 = plan_dispatch(
            job=job1,
            vehicle=vehicle,
            driver=driver,
            planned_departure_at=timezone.now(),
            user=user,
        )
        trip = confirm_dispatch(dispatch1, user=user)

        # 2. Complete trip to return_closed
        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("1000.0"),
            source="manual",
            user=user,
        )
        trip = transition_trip_status(trip, TripStatus.STARTED, user=user)
        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.END_ODOMETER,
            value=Decimal("1200.0"),
            source="manual",
            user=user,
        )
        trip = transition_trip_status(trip, TripStatus.RETURN_CLOSED, user=user)
        assert trip.status == TripStatus.RETURN_CLOSED
        dispatch1.refresh_from_db()
        assert not dispatch1.is_active

        # 3. Plan second dispatch with the same vehicle and driver
        job2 = JobFactory(company=job1.company, branch=job1.branch, status=JobStatus.READY)
        dispatch2 = plan_dispatch(
            job=job2,
            vehicle=vehicle,
            driver=driver,
            planned_departure_at=timezone.now(),
            user=user,
        )
        assert dispatch2.is_active
        assert dispatch2.vehicle == vehicle
        assert dispatch2.driver == driver

    def test_trip_full_lifecycle(self):
        trip = TripFactory(status=TripStatus.DISPATCHED)
        setup_test_sequences(trip.company, trip.branch)
        user = UserFactory()
        user.is_superuser = True

        # 1. Start trip requires start odometer
        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("12000.0"),
            source="manual",
            user=user,
        )
        trip = transition_trip_status(trip, TripStatus.STARTED, user=user)
        assert trip.status == TripStatus.STARTED
        assert trip.start_odometer_km == Decimal("12000.0")

        # 2. In transit
        trip = transition_trip_status(trip, TripStatus.IN_TRANSIT, user=user)
        assert trip.status == TripStatus.IN_TRANSIT

        # 3. Arrived
        trip = transition_trip_status(trip, TripStatus.ARRIVED, user=user)
        assert trip.status == TripStatus.ARRIVED

        # 4. Delivered
        trip = transition_trip_status(trip, TripStatus.DELIVERED, user=user)
        assert trip.status == TripStatus.DELIVERED

        # 5. Return closed requires end odometer >= start odometer
        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.END_ODOMETER,
            value=Decimal("12350.0"),
            source="manual",
            user=user,
        )
        trip = transition_trip_status(trip, TripStatus.RETURN_CLOSED, user=user)
        assert trip.status == TripStatus.RETURN_CLOSED
        assert trip.end_odometer_km == Decimal("12350.0")
        assert trip.distance_km == Decimal("350.0")
        assert trip.end_location == trip.job.delivery_location
        assert trip.vehicle.current_status == "available"
        assert not trip.dispatch.is_active

        # 6. Verify requires trips:verify permission
        unprivileged_user = UserFactory()
        with pytest.raises(PermissionDeniedError):
            transition_trip_status(trip, TripStatus.VERIFIED, user=unprivileged_user)

        # Grant trips:verify to unprivileged_user role
        role, _ = Role.objects.get_or_create(code="verifier", defaults={"name": "Verifier"})
        UserRoleAssignment.objects.create(
            user=unprivileged_user,
            role=role,
            company=trip.company,
            branch=trip.branch,
            valid_from=timezone.now().date(),
        )
        perm = Permission.objects.get(code="trips:verify")
        RolePermission.objects.get_or_create(role=role, permission=perm)

        trip = transition_trip_status(trip, TripStatus.VERIFIED, user=unprivileged_user)
        assert trip.status == TripStatus.VERIFIED
        assert trip.verified_by == unprivileged_user

        # 7. Financially closed also requires trips:verify and invoiced job
        trip.job.status = JobStatus.INVOICED
        trip.job.save(update_fields=["status"])
        trip = transition_trip_status(trip, TripStatus.FINANCIALLY_CLOSED, user=unprivileged_user)
        assert trip.status == TripStatus.FINANCIALLY_CLOSED
        assert trip.financially_closed_at is not None

    def test_record_trip_reading_override_requires_permission_and_reason(self):
        trip = TripFactory()
        user = UserFactory()

        # Grant trips:write to user via role
        role, _ = Role.objects.get_or_create(code="dispatcher_test_role", defaults={"name": "Dispatcher Test Role"})
        UserRoleAssignment.objects.create(
            user=user,
            role=role,
            company=trip.company,
            branch=trip.branch,
            valid_from=timezone.now().date(),
        )
        write_perm = Permission.objects.get(code="trips:write")
        RolePermission.objects.get_or_create(role=role, permission=write_perm)

        # First accepted reading
        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("5000.0"),
            source="manual",
            user=user,
        )

        # Second reading without permission and reason fails
        with pytest.raises(PermissionDeniedError):
            record_trip_reading(
                trip=trip,
                reading_type=TripReadingType.START_ODOMETER,
                value=Decimal("5050.0"),
                source="manual",
                user=user,
            )

        # Grant trips:override
        override_perm = Permission.objects.get(code="trips:override")
        RolePermission.objects.get_or_create(role=role, permission=override_perm)

        # Without override_reason fails validation
        with pytest.raises(PermissionDeniedError):
            record_trip_reading(
                trip=trip,
                reading_type=TripReadingType.START_ODOMETER,
                value=Decimal("5050.0"),
                source="manual",
                user=user,
            )

        # With override_reason succeeds and supersedes previous
        reading = record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("5050.0"),
            source="manual",
            user=user,
            override_reason="Typo in initial reading",
        )
        assert reading.is_accepted
        assert TripReading.objects.filter(trip=trip, reading_type=TripReadingType.START_ODOMETER, is_accepted=True).count() == 1


@pytest.mark.django_db
class TestExceptionService:
    def test_idempotent_raise_exception(self):
        trip = TripFactory()
        ex1 = raise_exception(
            company=trip.company,
            exception_type=ExceptionType.KM_MISMATCH,
            trip=trip,
            branch=trip.branch,
        )
        ex2 = raise_exception(
            company=trip.company,
            exception_type=ExceptionType.KM_MISMATCH,
            trip=trip,
            branch=trip.branch,
        )
        assert ex1.id == ex2.id

    def test_resolve_exception(self):
        trip = TripFactory()
        user = UserFactory()
        user.is_superuser = True
        ex = raise_exception(
            company=trip.company,
            exception_type=ExceptionType.DELAY,
            trip=trip,
            branch=trip.branch,
        )
        resolved = resolve_exception(ex, user=user, resolution_note="Cleared by dispatcher")
        assert resolved.status == ExceptionStatus.RESOLVED
        assert resolved.resolved_by == user
        assert resolved.resolution_note == "Cleared by dispatcher"

    def test_detect_delays(self):
        now = timezone.now()
        dispatch = DispatchFactory(
            planned_departure_at=now - timedelta(hours=2),
            eta_at=now - timedelta(minutes=45),  # grace is 30 mins, so overdue by 15 mins
            status=DispatchStatus.CONFIRMED,
        )
        trip = TripFactory(
            job=dispatch.job,
            dispatch=dispatch,
            status=TripStatus.IN_TRANSIT,
        )
        detected_count = detect_delays()
        assert detected_count >= 1
        assert OperationException.objects.filter(
            trip=trip,
            exception_type=ExceptionType.DELAY,
            status=ExceptionStatus.OPEN,
        ).exists()
