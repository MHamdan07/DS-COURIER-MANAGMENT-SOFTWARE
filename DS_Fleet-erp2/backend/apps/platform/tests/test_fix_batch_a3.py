import os
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.masterdata.models import Driver, TrackerDevice, Vehicle, VehicleType
from apps.masterdata.tests.factories import VehicleFactory
from apps.operations.models import (
    ExceptionDetectedBy,
    ExceptionSourceModule,
    ExceptionStatus,
    ExceptionType,
    OperationException,
    Trip,
    TripStatus,
)
from apps.operations.models.requisition import RRR, RRRPriority, RRRStatus
from apps.operations.tests.factories import RRRFactory, TripFactory
from apps.platform.api.serializers import NotificationSerializer
from apps.platform.api.views import NotificationViewSet
from apps.operations.api.serializers import OperationExceptionSerializer
from apps.platform.models import ApprovalRequest, ApprovalRule, Branch, Company, Notification, Role, User, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory
from apps.platform.services.approval_service import (
    DOCUMENT_TYPE_LABELS,
    act_on_approval,
    get_document_display_info,
    submit_for_approval,
)
from apps.tracking.services.checks_service import run_tracking_checks
from apps.tracking.tasks import poll_tracker_telemetry_task, run_tracking_checks_task
from apps.finance.tasks import push_oracle_postings_task, reset_stuck_postings_task
from apps.costs.tasks import poll_fuel_readings_task
from apps.operations.tasks import detect_delays_task


@pytest.fixture
def a3_setup(db):
    uid = uuid.uuid4().hex[:6]
    company = CompanyFactory(name=f"A3 Logistics {uid}", code=f"A3L_{uid}")
    branch = BranchFactory(company=company)
    user = User.objects.create(
        full_name="Ali Khan",
        email=f"ali.{uid}@test.com",
        status="active",
    )
    role, _ = Role.objects.get_or_create(code="manager", defaults={"name": "Manager"})
    UserRoleAssignment.objects.create(user=user, role=role, company=company)
    return {"company": company, "branch": branch, "user": user, "uid": uid}


@pytest.mark.django_db
class TestFixBatchA3:
    def test_a3_1_mark_all_read_and_unread_filter(self, a3_setup):
        """A3.1: unread filter and mark-all-read clears unread count to 0."""
        user = a3_setup["user"]
        # Create 2 unread notifications and 1 read
        n1 = Notification.objects.create(user=user, title="Alert 1", message="Msg 1")
        n2 = Notification.objects.create(user=user, title="Alert 2", message="Msg 2")
        n3 = Notification.objects.create(user=user, title="Alert 3", message="Msg 3", read_at=timezone.now())

        factory = APIRequestFactory()
        view = NotificationViewSet.as_view({"get": "list"})

        # Without unread filter -> all 3
        req_all = factory.get("/api/v1/platform/notifications/")
        force_authenticate(req_all, user=user)
        res_all = view(req_all)
        assert res_all.data["count"] == 3

        # With unread=true -> only 2
        req_unread = factory.get("/api/v1/platform/notifications/?unread=true")
        force_authenticate(req_unread, user=user)
        res_unread = view(req_unread)
        assert res_unread.data["count"] == 2

        # Call mark-all-read
        view_mark_all = NotificationViewSet.as_view({"post": "mark_all_read"})
        req_mark = factory.post("/api/v1/platform/notifications/mark-all-read/")
        force_authenticate(req_mark, user=user)
        res_mark = view_mark_all(req_mark)
        assert res_mark.status_code == 200
        assert res_mark.data["unread_count"] == 0
        assert res_mark.data["marked_read"] == 2

        # Verify unread=true is now 0
        res_unread_after = view(req_unread)
        assert res_unread_after.data["count"] == 0

    def test_a3_2_notification_text_and_no_amount_for_rrr(self, a3_setup):
        """A3.2: RRR notifications display document number and actor name, no amount."""
        company = a3_setup["company"]
        branch = a3_setup["branch"]
        user = a3_setup["user"]

        approver = User.objects.create(
            full_name="Tariq Approver",
            email=f"tariq.{a3_setup['uid']}@test.com",
            status="active",
        )
        role, _ = Role.objects.get_or_create(code="approver", defaults={"name": "Approver"})
        UserRoleAssignment.objects.create(user=approver, role=role, company=company)

        # Setup approval rule
        rule = ApprovalRule.objects.create(
            company=company,
            document_type="rrr",
            level=1,
            min_amount=Decimal("0.0"),
            max_amount=None,
            approver_type="role",
            approver_role=role,
        )

        rrr = RRRFactory(
            company=company,
            branch=branch,
            rrr_no="HQ-RRR-0001",
            status=RRRStatus.DRAFT,
            created_by=user.id,
        )

        # Submit for approval
        req = submit_for_approval(
            company_id=company.id,
            branch_id=branch.id,
            document_type="rrr",
            document_id=rrr.id,
            amount=Decimal("0.0"),
            requested_by=user.id,
        )

        # Check submission notification sent to approver
        submit_notif = Notification.objects.filter(user=approver).order_by("-created_at").first()
        assert submit_notif is not None
        assert "RRR HQ-RRR-0001" in submit_notif.message
        assert "Ali Khan" in submit_notif.message
        assert "Amount" not in submit_notif.message

        # Approve the request
        act_on_approval(req.id, "approved", comment="Looks good", actor=approver)

        # Check approval notification sent to requester (Ali Khan)
        approved_notif = Notification.objects.filter(user=user).order_by("-created_at").first()
        assert approved_notif is not None
        assert "RRR HQ-RRR-0001 approved by Tariq Approver" in approved_notif.message
        assert "Amount" not in approved_notif.message

        # Verify Serializer returns human labels
        serializer = NotificationSerializer(approved_notif)
        assert serializer.data["entity_label"] == "RRR"
        assert serializer.data["entity_number"] == "HQ-RRR-0001"

    def test_a3_3_deferred_schedules_env_flags(self):
        """A3.3: Celery tasks respect TRACKING_ENABLED, ORACLE_PUSH_ENABLED, FUEL_SENSOR_ENABLED."""
        # 1. When disabled / unset
        with patch.dict(os.environ, {"TRACKING_ENABLED": "false", "ORACLE_PUSH_ENABLED": "false", "FUEL_SENSOR_ENABLED": "false"}):
            assert run_tracking_checks_task().get("skipped") is not None
            assert poll_tracker_telemetry_task().get("skipped") is not None
            assert push_oracle_postings_task().get("skipped") is not None
            assert poll_fuel_readings_task().get("skipped") is not None

        # 2. detect_delays and reset_stuck_postings stay active
        with patch.dict(os.environ, {"TRACKING_ENABLED": "false", "ORACLE_PUSH_ENABLED": "false", "FUEL_SENSOR_ENABLED": "false"}):
            assert isinstance(detect_delays_task(), int)
            assert isinstance(reset_stuck_postings_task(), int)

    def test_a3_4_tracking_checks_never_flags_vehicle_without_tracker(self, a3_setup):
        """A3.4: Never create no_movement (or any tracking) exception for a vehicle with no tracker assigned."""
        company = a3_setup["company"]
        branch = a3_setup["branch"]

        # Vehicle with NO tracker assigned
        vehicle = VehicleFactory(
            company=company,
            home_branch=branch,
            unit_no=f"TRK-NO-TRACK-{a3_setup['uid']}",
            registration_no="KHI-9999",
            tracker_device=None,
        )

        trip = TripFactory(
            company=company,
            branch=branch,
            vehicle=vehicle,
            trip_no=f"HQ-TRP-NOTRACK-{a3_setup['uid']}",
            status=TripStatus.RETURN_CLOSED,
            tracker_distance_km=Decimal("0.0"),  # 0 movement
        )

        # Run tracking checks
        counts = run_tracking_checks(company_id=company.id)
        assert counts["no_movement"] == 0

        # Verify no tracking exception was created for this vehicle
        assert not OperationException.objects.filter(
            vehicle=vehicle,
            source_module=ExceptionSourceModule.TRACKING,
        ).exists()

    def test_a3_5_exceptions_serializer_human_readable_references(self, a3_setup):
        """A3.5: OperationExceptionSerializer provides human-readable labels instead of UUIDs."""
        company = a3_setup["company"]
        branch = a3_setup["branch"]
        trip = TripFactory(company=company, branch=branch, trip_no="HQ-TRP-0001")
        vehicle = trip.vehicle
        driver = trip.driver

        ex = OperationException.objects.create(
            company=company,
            branch=branch,
            exception_type=ExceptionType.KM_MISMATCH,
            source_module=ExceptionSourceModule.TRACKING,
            vehicle=vehicle,
            driver=driver,
            trip=trip,
            source_entity_type="trip",
            source_entity_id=trip.id,
            detected_by=ExceptionDetectedBy.SYSTEM,
        )

        serializer = OperationExceptionSerializer(ex)
        data = serializer.data
        assert data["vehicle_unit_no"] == vehicle.unit_no
        assert data["vehicle_plate"] == vehicle.registration_no
        assert data["driver_name"] == driver.full_name
        assert data["trip_no"] == "HQ-TRP-0001"
        assert data["source_entity_number"] == "HQ-TRP-0001"
        assert data["source_entity_label"] == "Trip"
