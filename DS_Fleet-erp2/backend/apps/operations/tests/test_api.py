from decimal import Decimal
from datetime import timedelta
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.masterdata.tests.factories import (
    BranchFactory,
    CompanyFactory,
    CustomerFactory,
    DriverFactory,
    LocationFactory,
    VehicleFactory,
    VehicleTypeFactory,
)
from apps.platform.models import NumberSequence, Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import UserFactory
from apps.operations.models import (
    Dispatch,
    DispatchStatus,
    ExceptionStatus,
    ExceptionType,
    Job,
    JobStatus,
    RRR,
    RRRLine,
    RRRStatus,
    Trip,
    TripReadingType,
    TripStatus,
)
from apps.operations.tests.factories import (
    DispatchFactory,
    JobFactory,
    OperationExceptionFactory,
    RRRFactory,
    RRRLineFactory,
    TripFactory,
)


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


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_user():
    user = UserFactory()
    user.is_superuser = True
    return user


@pytest.mark.django_db
class TestRRRAPI:
    def test_list_and_retrieve_rrr(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        rrr = RRRFactory()
        res = api_client.get("/api/v1/operations/rrrs/")
        assert res.status_code == status.HTTP_200_OK
        assert len(res.data) >= 1

        detail = api_client.get(f"/api/v1/operations/rrrs/{rrr.id}/")
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["id"] == str(rrr.id)

    def test_create_rrr(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)
        customer = CustomerFactory(company=company, owner_branch=branch)
        loc1 = LocationFactory(company=company, branch=branch)
        loc2 = LocationFactory(company=company, branch=branch)
        vt = VehicleTypeFactory(category="prime_mover")

        payload = {
            "company_id": str(company.id),
            "branch_id": str(branch.id),
            "customer_id": str(customer.id),
            "pickup_location_id": str(loc1.id),
            "destination_location_id": str(loc2.id),
            "required_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "priority": "urgent",
            "lines": [
                {
                    "vehicle_type_id": str(vt.id),
                    "quantity": 2,
                    "driver_required": True,
                }
            ],
        }
        res = api_client.post("/api/v1/operations/rrrs/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED
        assert res.data["status"] == "draft"
        assert res.data["priority"] == "urgent"
        assert len(res.data["lines"]) == 1

    def test_create_draft_rrr_all_optional_fields_empty(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)
        customer = CustomerFactory(company=company, owner_branch=branch)
        loc1 = LocationFactory(company=company, branch=branch)
        loc2 = LocationFactory(company=company, branch=branch)

        # 1. Payload with null selects and empty strings for optional text fields, and empty lines
        payload = {
            "company_id": str(company.id),
            "branch_id": str(branch.id),
            "customer_id": str(customer.id),
            "pickup_location_id": str(loc1.id),
            "destination_location_id": str(loc2.id),
            "required_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "required_delivery_at": None,
            "route_id": None,
            "contract_id": None,
            "customer_reference": "",
            "requesting_department": "",
            "loading_information": "",
            "unloading_information": "",
            "special_instructions": "",
            "lines": [],
        }
        res = api_client.post("/api/v1/operations/rrrs/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED
        assert res.data["status"] == "draft"
        assert res.data["contract"] is None
        assert res.data["route"] is None
        assert res.data["required_delivery_at"] is None
        assert len(res.data["lines"]) == 0

        # Verify DB object
        rrr_id = res.data["id"]
        rrr = RRR.objects.get(id=rrr_id)
        assert rrr.contract is None
        assert rrr.route is None
        assert rrr.required_delivery_at is None
        assert rrr.lines.count() == 0

        # 2. Also verify payload with null for all optional text fields
        payload_with_nulls = {
            "company_id": str(company.id),
            "branch_id": str(branch.id),
            "customer_id": str(customer.id),
            "pickup_location_id": str(loc1.id),
            "destination_location_id": str(loc2.id),
            "required_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "required_delivery_at": None,
            "route_id": None,
            "contract_id": None,
            "customer_reference": None,
            "requesting_department": None,
            "loading_information": None,
            "unloading_information": None,
            "special_instructions": None,
            "lines": [],
        }
        res2 = api_client.post("/api/v1/operations/rrrs/", payload_with_nulls, format="json")
        assert res2.status_code == status.HTTP_201_CREATED
        assert res2.data["status"] == "draft"
        assert res2.data["contract"] is None
        assert res2.data["route"] is None

        # 3. Verify PATCH with null and empty string on optional fields
        patch_res = api_client.patch(
            f"/api/v1/operations/rrrs/{rrr_id}/",
            {
                "contract": None,
                "route": None,
                "special_instructions": "",
                "requesting_department": None,
                "loading_information": "",
                "unloading_information": None,
            },
            format="json",
        )
        assert patch_res.status_code == status.HTTP_200_OK

    def test_no_delete_endpoint_for_rrr(self, api_client, auth_user):
        # Rule 3: RRR API has no DELETE endpoint
        api_client.force_authenticate(user=auth_user)
        rrr = RRRFactory(status=RRRStatus.DRAFT)
        res = api_client.delete(f"/api/v1/operations/rrrs/{rrr.id}/")
        assert res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_rrr_update_and_line_add_only_in_draft(self, api_client, auth_user):
        # Rule 3: Update and line add only in draft status
        api_client.force_authenticate(user=auth_user)
        rrr = RRRFactory(status=RRRStatus.DRAFT)
        vt = VehicleTypeFactory()

        # Update in draft succeeds
        patch_res = api_client.patch(
            f"/api/v1/operations/rrrs/{rrr.id}/",
            {"special_instructions": "Fragile items"},
            format="json",
        )
        assert patch_res.status_code == status.HTTP_200_OK
        assert patch_res.data["special_instructions"] == "Fragile items"

        # Add line in draft succeeds
        line_res = api_client.post(
            f"/api/v1/operations/rrrs/{rrr.id}/add-line/",
            {"vehicle_type_id": str(vt.id), "quantity": 1, "driver_required": True},
            format="json",
        )
        assert line_res.status_code == status.HTTP_201_CREATED

        # Transition to submitted -> update and line add must be rejected
        rrr.status = RRRStatus.SUBMITTED
        rrr.save()

        fail_patch = api_client.patch(
            f"/api/v1/operations/rrrs/{rrr.id}/",
            {"special_instructions": "Changed after submit"},
            format="json",
        )
        assert fail_patch.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY]

        fail_line = api_client.post(
            f"/api/v1/operations/rrrs/{rrr.id}/add-line/",
            {"vehicle_type_id": str(vt.id), "quantity": 1},
            format="json",
        )
        assert fail_line.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY]

    def test_submit_and_cancel_rrr_actions(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        rrr = RRRFactory(status=RRRStatus.DRAFT)
        setup_test_sequences(rrr.company, rrr.branch)
        RRRLineFactory(rrr=rrr)

        # Submit auto-approves when no rule exists -> job_created
        sub_res = api_client.post(f"/api/v1/operations/rrrs/{rrr.id}/submit/")
        assert sub_res.status_code == status.HTTP_200_OK
        assert sub_res.data["status"] == "job_created"

        # Create another draft to cancel
        rrr2 = RRRFactory(status=RRRStatus.DRAFT)
        cancel_res = api_client.post(f"/api/v1/operations/rrrs/{rrr2.id}/cancel/")
        assert cancel_res.status_code == status.HTTP_200_OK
        assert cancel_res.data["status"] == "cancelled"


@pytest.mark.django_db
class TestJobAPI:
    def test_job_actions(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        loc1 = LocationFactory(company=company, branch=branch)
        loc2 = LocationFactory(company=company, branch=branch)
        job = JobFactory(
            company=company,
            branch=branch,
            pickup_location=loc1,
            delivery_location=loc2,
            scheduled_pickup_at=timezone.now() + timedelta(hours=4),
            status=JobStatus.NEW,
        )

        # 1. Update job details with null optional fields
        update_res = api_client.post(
            f"/api/v1/operations/jobs/{job.id}/update-details/",
            {
                "route_id": None,
                "scheduled_pickup_at": None,
                "scheduled_delivery_at": None,
            },
            format="json",
        )
        assert update_res.status_code == status.HTTP_200_OK

        # 2. Add manual charge with optional description as null and empty string
        charge_res = api_client.post(
            f"/api/v1/operations/jobs/{job.id}/add-charge/",
            {
                "charge_type": "parking",
                "quantity": "2.00",
                "rate": "15.00",
                "description": None,
            },
            format="json",
        )
        assert charge_res.status_code == status.HTTP_201_CREATED
        assert Decimal(str(charge_res.data["amount"])) == Decimal("30.00")

        # 3. Record communication
        comm_res = api_client.post(
            f"/api/v1/operations/jobs/{job.id}/record-communication/",
            {
                "channel": "call",
                "party": "customer",
                "summary": "Confirmed cargo dimensions and loading dock arrival",
            },
            format="json",
        )
        assert comm_res.status_code == status.HTTP_201_CREATED
        assert comm_res.data["channel"] == "call"

        # 4. Mark job ready
        ready_res = api_client.post(f"/api/v1/operations/jobs/{job.id}/mark-ready/")
        assert ready_res.status_code == status.HTTP_200_OK
        assert ready_res.data["status"] == "ready"


@pytest.mark.django_db
class TestDispatchAndTripAPI:
    def test_dispatches_read_with_jobs_read_permission(self, api_client):
        # Rule 2: No dispatch:read, dispatches are read with jobs:read
        user = UserFactory()
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        role, _ = Role.objects.get_or_create(code="planner_role", defaults={"name": "Planner"})
        UserRoleAssignment.objects.create(
            user=user,
            role=role,
            company=company,
            branch=branch,
            valid_from=timezone.now().date(),
        )
        jobs_read_perm = Permission.objects.get(code="jobs:read")
        RolePermission.objects.get_or_create(role=role, permission=jobs_read_perm)

        api_client.force_authenticate(user=user)
        job = JobFactory(company=company, branch=branch)
        dispatch = DispatchFactory(job=job)

        res = api_client.get("/api/v1/operations/dispatches/")
        assert res.status_code == status.HTTP_200_OK
        assert len(res.data) >= 1

    def test_no_authorize_endpoint_on_dispatches(self, api_client, auth_user):
        # Rule 1: REMOVE manual POST /dispatches/{id}/authorize/ endpoint
        api_client.force_authenticate(user=auth_user)
        dispatch = DispatchFactory(status=DispatchStatus.PLANNED)
        res = api_client.post(f"/api/v1/operations/dispatches/{dispatch.id}/authorize/")
        assert res.status_code in [status.HTTP_404_NOT_FOUND, status.HTTP_405_METHOD_NOT_ALLOWED]

    def test_plan_confirm_and_cancel_dispatch(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        job = JobFactory(status=JobStatus.READY)
        setup_test_sequences(job.company, job.branch)
        vehicle = VehicleFactory(
            company=job.company,
            home_branch=job.branch,
            current_status="available",
            vehicle_type__category="prime_mover",
        )
        driver = DriverFactory(company=job.company, home_branch=job.branch, status="active")

        # Plan dispatch
        plan_res = api_client.post(
            "/api/v1/operations/dispatches/plan/",
            {
                "job_id": str(job.id),
                "vehicle_id": str(vehicle.id),
                "driver_id": str(driver.id),
                "trailer_id": None,
                "eta_at": None,
                "planned_departure_at": timezone.now().isoformat(),
            },
            format="json",
        )
        assert plan_res.status_code == status.HTTP_201_CREATED
        disp_id = plan_res.data["id"]
        assert plan_res.data["status"] == "authorized"  # auto-authorized since no dispatch rule

        # Confirm dispatch -> generates trip
        conf_res = api_client.post(f"/api/v1/operations/dispatches/{disp_id}/confirm/")
        assert conf_res.status_code == status.HTTP_201_CREATED
        trip_id = conf_res.data["id"]
        assert conf_res.data["status"] == "dispatched"

        # Check trip events endpoint
        events_res = api_client.get(f"/api/v1/operations/trips/{trip_id}/events/")
        assert events_res.status_code == status.HTTP_200_OK
        assert len(events_res.data) == 2  # created and dispatched

        # Record trip reading via API
        reading_res = api_client.post(
            f"/api/v1/operations/trips/{trip_id}/record-reading/",
            {
                "reading_type": TripReadingType.START_ODOMETER,
                "value": "15000.0",
                "source": "manual",
            },
            format="json",
        )
        assert reading_res.status_code == status.HTTP_201_CREATED
        assert Decimal(str(reading_res.data["value"])) == Decimal("15000.0")

        # Transition trip status to started
        trans_res = api_client.post(
            f"/api/v1/operations/trips/{trip_id}/transition-status/",
            {"to_status": TripStatus.STARTED},
            format="json",
        )
        assert trans_res.status_code == status.HTTP_200_OK
        assert trans_res.data["status"] == "started"

    def test_cancel_dispatch_only_from_planned_or_authorized(self, api_client, auth_user):
        # Rule 3: cancel_dispatch only from 'planned' or 'authorized'
        api_client.force_authenticate(user=auth_user)
        job = JobFactory(status=JobStatus.ASSIGNED)
        vehicle = VehicleFactory(company=job.company, home_branch=job.branch, current_status="assigned")
        dispatch = DispatchFactory(job=job, vehicle=vehicle, status=DispatchStatus.AUTHORIZED)

        # Cancel authorized dispatch
        res = api_client.post(
            f"/api/v1/operations/dispatches/{dispatch.id}/cancel/",
            {"reason": "Client cancelled shipment"},
            format="json",
        )
        assert res.status_code == status.HTTP_200_OK
        assert res.data["status"] == "cancelled"

        # Confirmed dispatch cannot be cancelled via cancel_dispatch
        dispatch_conf = DispatchFactory(status=DispatchStatus.CONFIRMED)
        res_fail = api_client.post(
            f"/api/v1/operations/dispatches/{dispatch_conf.id}/cancel/",
            {"reason": "Cannot cancel"},
            format="json",
        )
        assert res_fail.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY]


@pytest.mark.django_db
class TestOperationExceptionAPI:
    def test_list_and_resolve_exception(self, api_client, auth_user):
        api_client.force_authenticate(user=auth_user)
        trip = TripFactory()
        ex = OperationExceptionFactory(
            company=trip.company,
            branch=trip.branch,
            trip=trip,
            exception_type=ExceptionType.DELAY,
            status=ExceptionStatus.OPEN,
        )

        # List exceptions
        list_res = api_client.get("/api/v1/operations/exceptions/")
        assert list_res.status_code == status.HTTP_200_OK
        assert len(list_res.data) >= 1

        # Resolve exception
        res = api_client.post(
            f"/api/v1/operations/exceptions/{ex.id}/resolve/",
            {"resolution_note": "Odometer discrepancy verified with manual manifest"},
            format="json",
        )
        assert res.status_code == status.HTTP_200_OK
        assert res.data["status"] == "resolved"
        assert res.data["resolution_note"] == "Odometer discrepancy verified with manual manifest"


@pytest.mark.django_db
class TestJobBillingQueueAPI:
    def test_billing_work_queue_billable_jobs(self, api_client, auth_user):
        from apps.operations.tests.factories import JobFactory, JobChargeFactory
        from apps.billing.tests.factories import InvoiceFactory, InvoiceLineFactory
        from apps.billing.models import InvoiceStatus

        api_client.force_authenticate(user=auth_user)

        # 1. Job trip_closed with charges -> BILLABLE
        job_billable = JobFactory(status="trip_closed")
        JobChargeFactory(job=job_billable, amount=Decimal("1500.00"), rate=Decimal("1500.00"))

        # 2. Job trip_closed with NO charges -> NOT billable
        job_no_charges = JobFactory(status="trip_closed")

        # 3. Job dispatched (not trip_closed) with charges -> NOT billable
        job_dispatched = JobFactory(status="dispatched")
        JobChargeFactory(job=job_dispatched, amount=Decimal("1500.00"), rate=Decimal("1500.00"))

        # 4. Job trip_closed with charges, but ALREADY invoiced -> NOT billable
        job_invoiced = JobFactory(status="trip_closed")
        charge_invoiced = JobChargeFactory(job=job_invoiced, amount=Decimal("1200.00"), rate=Decimal("1200.00"))
        inv = InvoiceFactory(company=job_invoiced.company, customer=job_invoiced.customer, status=InvoiceStatus.APPROVED)
        InvoiceLineFactory(invoice=inv, job=job_invoiced, job_charge=charge_invoiced)

        # Query billing queue endpoint
        res = api_client.get("/api/v1/operations/jobs/?billable=true")
        assert res.status_code == status.HTTP_200_OK

        results = res.json()["results"] if isinstance(res.json(), dict) and "results" in res.json() else res.json()
        job_ids = [j["id"] for j in results]

        assert str(job_billable.id) in job_ids
        assert str(job_no_charges.id) not in job_ids
        assert str(job_dispatched.id) not in job_ids
        assert str(job_invoiced.id) not in job_ids
