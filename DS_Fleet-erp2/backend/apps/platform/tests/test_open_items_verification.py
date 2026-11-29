import uuid
from decimal import Decimal
from unittest.mock import patch
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from django.utils import timezone
from apps.platform.models import User, Role, Permission, RolePermission, UserRoleAssignment, AuditLog
from apps.platform.tests.factories import UserFactory, CompanyFactory, BranchFactory
from apps.masterdata.tests.factories import CustomerFactory, VehicleFactory, VehicleTypeFactory
from apps.operations.models import Trip, TripReading, TripReadingType, TripStatus
from apps.billing.models import Invoice, InvoiceStatus
from apps.finance.models import ARBalance


@pytest.mark.django_db
class TestOpenItemsVerification:
    def setup_method(self):
        self.company = CompanyFactory()
        self.branch = BranchFactory(company=self.company)
        self.admin = UserFactory()
        self.super_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin", "is_system": True})
        UserRoleAssignment.objects.create(user=self.admin, role=self.super_role, company=self.company, branch=self.branch)
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    @patch("apps.platform.services.admin_user_service.requests.post")
    def test_item_55_invite_with_temp_password(self, mock_post):
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {"id": str(uuid.uuid4())}

        payload = {
            "email": "test_temp@example.com",
            "full_name": "Test Temp",
            "company": str(self.company.id),
            "temp_password": "TempPassword123!",
        }
        res = self.client.post("/api/v1/platform/users/invite/", data=payload)
        assert res.status_code == status.HTTP_201_CREATED
        created_user = User.objects.get(email="test_temp@example.com")
        assert created_user.status == "invited"

    @patch("apps.platform.services.admin_user_service.requests.post")
    def test_item_56_resend_invite_recovery_fallback(self, mock_post):
        target = UserFactory(email="invited_user@example.com", status="invited")
        # First call to /invite fails with 422 (link already used), second call to /recover succeeds
        mock_resp1 = type("Resp", (), {"status_code": 422, "text": "already registered"})()
        mock_resp2 = type("Resp", (), {"status_code": 200, "json": lambda: {"id": str(target.id)}})()
        mock_post.side_effect = [mock_resp1, mock_resp2]

        res = self.client.post(f"/api/v1/platform/users/{target.id}/resend-invite/")
        assert res.status_code == status.HTTP_200_OK
        assert "recovery" in res.json()["message"].lower()

    @patch("apps.platform.services.admin_user_service.delete_supabase_auth_user")
    def test_item_57_revoke_invite(self, mock_delete_auth):
        target = UserFactory(email="revoke_me@example.com", status="invited")
        res = self.client.post(f"/api/v1/platform/users/{target.id}/revoke-invite/")
        assert res.status_code == status.HTTP_200_OK
        target.refresh_from_db()
        assert target.status == "revoked"
        mock_delete_auth.assert_called_once_with(str(target.id))

    def test_item_74_correct_start_odometer_before_trip_start(self):
        from apps.operations.services.trip_service import record_trip_reading
        from apps.operations.tests.factories import TripFactory
        trip = TripFactory(
            company=self.company,
            branch=self.branch,
            status=TripStatus.DISPATCHED,
            start_odometer_km=Decimal("1100.0"),
        )
        trip.vehicle.current_odometer_km = Decimal("1000.0")
        trip.vehicle.save(update_fields=["current_odometer_km"])

        TripReading.objects.create(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("1100.0"),
            is_accepted=True,
        )

        reading = record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("1150.0"),
            override_reason="Typo correction before departing depot",
            user=self.admin,
        )
        assert reading.value == Decimal("1150.0")
        trip.refresh_from_db()
        assert trip.start_odometer_km == Decimal("1150.0")
        assert AuditLog.objects.filter(entity_id=trip.id, action="update").exists()

    def test_item_83_ar_balances_include_posted_unpaid_invoices_and_aging(self):
        from apps.billing.tests.factories import InvoiceFactory
        cust = CustomerFactory(company=self.company, name="Test Aging Customer", customer_code="CUST-AGING-01")
        inv = InvoiceFactory(
            company=self.company,
            branch=self.branch,
            customer=cust,
            invoice_no="HQ-INV-TEST-01",
            status=InvoiceStatus.POSTED,
            subtotal=Decimal("2500.00"),
            invoice_date=timezone.localdate() - timezone.timedelta(days=30),
            due_date=timezone.localdate() - timezone.timedelta(days=15),
        )

        res = self.client.get("/api/v1/finance/ar-balances/")
        assert res.status_code == status.HTTP_200_OK
        results = res.json().get("results", res.json())
        matching = [r for r in results if r["customer_code"] == "CUST-AGING-01"]
        assert len(matching) == 1
        record = matching[0]
        assert Decimal(record["balance_amount"]) == Decimal("2500.00")
        assert Decimal(record["aging_1_30"]) == Decimal("2500.00")
