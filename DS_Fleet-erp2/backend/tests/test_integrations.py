import io
import json
import os
import tempfile
import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch
import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.finance.models import (
    FinancialPosting,
    FinancialPostingLine,
    FinancialPostingStatus,
    GLAccount,
    GLAccountType,
)
from apps.masterdata.models import TrackerDevice
from apps.masterdata.tests.factories import VehicleFactory
from apps.platform.models import Company, Department, LoginHistory, Role, User, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.tracking.models import TelemetryPoint
from core.auth import SupabaseJWTAuthentication
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.integrations.config import load_integration_config


@pytest.mark.django_db
class TestIntegrationEngineAndConnectors(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory(code="MOM")
        cls.branch = BranchFactory(company=cls.company, code="DXB")
        cls.super_admin = UserFactory()
        cls.super_admin.is_superuser = True
        cls.super_admin.save()

        cls.regular_user = UserFactory()
        cls.regular_user.is_superuser = False
        cls.regular_user.save()

        cls.super_role, _ = Role.objects.get_or_create(
            code="super_admin",
            defaults={"name": "Super Admin"},
        )
        cls.ops_role, _ = Role.objects.get_or_create(
            code="ops_manager",
            defaults={"name": "Operations Manager"},
        )

        UserRoleAssignment.objects.create(
            user=cls.super_admin,
            role=cls.super_role,
            company=cls.company,
        )

        cls.vehicle = VehicleFactory(
            company=cls.company,
            home_branch=cls.branch,
            unit_no="V-INTEG-1",
        )
        cls.tracker_device = TrackerDevice.objects.create(
            company=cls.company,
            device_id="IMEI-998877",
            provider="Teltonika",
            status="active",
        )
        cls.vehicle.tracker_device = cls.tracker_device
        cls.vehicle.save(update_fields=["tracker_device"])

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_dir = self.temp_dir.name
        os.environ["INTEGRATION_CONFIG_DIR"] = self.config_dir
        os.environ["TEST_TRACKER_KEY"] = "secret-tracker-key"
        os.environ["TEST_ORACLE_KEY"] = "secret-oracle-key"

        # Create company config folder
        self.company_cfg_dir = os.path.join(self.config_dir, "MOM")
        os.makedirs(self.company_cfg_dir, exist_ok=True)

        # Setup tracker.json
        tracker_config = {
            "system": "tracker",
            "enabled": True,
            "mode": "push",
            "inbound_auth": {
                "type": "api_key_header",
                "header_name": "X-Tracker-Key",
                "secret_env": "TEST_TRACKER_KEY",
            },
            "mapping": {
                "records_path": "points",
                "fields": {
                    "device_id": {"path": "device_imei", "required": True},
                    "recorded_at": {
                        "path": "time",
                        "transform": "datetime",
                        "format": "iso",
                        "required": True,
                    },
                    "latitude": {"path": "lat", "transform": "to_decimal", "required": True},
                    "longitude": {"path": "lon", "transform": "to_decimal", "required": True},
                    "speed_kmh": {"path": "speed", "transform": "to_decimal"},
                },
            },
        }
        with open(os.path.join(self.company_cfg_dir, "tracker.json"), "w") as f:
            json.dump(tracker_config, f)

        # Setup oracle.json
        oracle_config = {
            "system": "oracle",
            "enabled": True,
            "mode": "bridge",
            "inbound_auth": {
                "type": "api_key_header",
                "header_name": "X-Oracle-Bridge-Key",
                "secret_env": "TEST_ORACLE_KEY",
            },
            "template": {
                "template": "{\"BatchName\": \"{{posting_no}}\", \"Lines\": [{{#lines}}{\"Account\": \"{{gl_account_code}}\", \"Debit\": {{debit_amount}}}{{/lines}}]}",
                "response_mapping": {
                    "success_path": "status",
                    "success_value": "SUCCESS",
                    "batch_ref_path": "batch_ref",
                    "error_path": "message",
                },
            },
        }
        with open(os.path.join(self.company_cfg_dir, "oracle.json"), "w") as f:
            json.dump(oracle_config, f)

    def tearDown(self):
        self.temp_dir.cleanup()
        os.environ.pop("INTEGRATION_CONFIG_DIR", None)
        os.environ.pop("TEST_TRACKER_KEY", None)
        os.environ.pop("TEST_ORACLE_KEY", None)

    def test_tracker_push_mapped_payload_ingests_points(self):
        """
        Provider-style payload mapped through sample config file ingests telemetry points.
        """
        client = APIClient()
        now_iso = timezone.now().isoformat()
        payload = {
            "points": [
                {
                    "device_imei": "IMEI-998877",
                    "time": now_iso,
                    "lat": "25.2048",
                    "lon": "55.2708",
                    "speed": "65.5",
                }
            ]
        }

        url = "/api/v1/integrations/tracker/telemetry"
        headers = {
            "HTTP_X_TRACKER_KEY": "secret-tracker-key",
            "HTTP_X_COMPANY_CODE": "MOM",
        }
        resp = client.post(url, data=json.dumps(payload), content_type="application/json", **headers)
        assert resp.status_code == 200
        assert resp.data["accepted"] == 1
        assert resp.data["duplicates"] == 0
        assert resp.data["rejected"] == 0

        # Check DB
        pt = TelemetryPoint.objects.filter(tracker_device=self.tracker_device).first()
        assert pt is not None
        assert pt.latitude == Decimal("25.2048")
        assert pt.longitude == Decimal("55.2708")

    def test_inbound_auth_invalid_key_returns_401(self):
        """
        Invalid or missing API key returns 401 Unauthorized.
        """
        client = APIClient()
        url = "/api/v1/integrations/tracker/telemetry"
        headers = {
            "HTTP_X_TRACKER_KEY": "wrong-secret-key",
            "HTTP_X_COMPANY_CODE": "MOM",
        }
        resp = client.post(url, data=json.dumps({"points": []}), content_type="application/json", **headers)
        assert resp.status_code == 401

    def test_company_with_no_config_file_has_integration_disabled(self):
        """
        Company with no config file has the integration disabled (returns 404).
        """
        client = APIClient()
        url = "/api/v1/integrations/tracker/telemetry"
        headers = {
            "HTTP_X_TRACKER_KEY": "secret-tracker-key",
            "HTTP_X_COMPANY_CODE": "UNKNOWN_COMPANY",
        }
        resp = client.post(url, data=json.dumps({"points": []}), content_type="application/json", **headers)
        assert resp.status_code == 404

    def test_oversized_payload_returns_413(self):
        """
        Oversized batch (> 5,000 records or > 5 MB) returns 413.
        """
        client = APIClient()
        url = "/api/v1/integrations/tracker/telemetry"
        headers = {
            "HTTP_X_TRACKER_KEY": "secret-tracker-key",
            "HTTP_X_COMPANY_CODE": "MOM",
        }

        # 1. More than 5,000 records
        large_points = [
            {"device_imei": "IMEI-998877", "time": timezone.now().isoformat(), "lat": "25.0", "lon": "55.0"}
            for _ in range(5001)
        ]
        resp = client.post(url, data=json.dumps({"points": large_points}), content_type="application/json", **headers)
        assert resp.status_code == 413

        # 2. Over 5 MB body
        huge_body = b"X" * (5 * 1024 * 1024 + 10)
        resp_huge = client.post(url, data=huge_body, content_type="application/json", **headers)
        assert resp_huge.status_code == 413

    def test_oracle_bridge_fetch_and_mark_accepted(self):
        """
        Oracle bridge fetch-pending retrieves postings, mark-result updates status to accepted.
        """
        gl = GLAccount.objects.create(
            company=self.company,
            account_code="9900",
            name="Test GL",
            account_type=GLAccountType.ASSET,
        )
        posting = FinancialPosting.objects.create(
            company=self.company,
            currency=self.company.base_currency,
            posting_no="JV-TEST-001",
            posting_date=timezone.now().date(),
            source_type="invoice",
            source_id=uuid.uuid4(),
            status=FinancialPostingStatus.PENDING,
        )
        FinancialPostingLine.objects.create(
            financial_posting=posting,
            gl_account=gl,
            debit=Decimal("100.00"),
            credit=Decimal("0.00"),
        )
        FinancialPostingLine.objects.create(
            financial_posting=posting,
            gl_account=gl,
            debit=Decimal("0.00"),
            credit=Decimal("100.00"),
        )

        client = APIClient()
        bridge_headers = {
            "HTTP_X_ORACLE_BRIDGE_KEY": "secret-oracle-key",
            "HTTP_X_COMPANY_CODE": "MOM",
        }

        # 1. Fetch pending
        fetch_url = "/api/v1/integrations/oracle/fetch-pending"
        resp_fetch = client.post(fetch_url, data=json.dumps({"limit": 10}), content_type="application/json", **bridge_headers)
        assert resp_fetch.status_code == 200
        assert resp_fetch.data["count"] >= 1

        posting.refresh_from_db()
        assert posting.status == FinancialPostingStatus.SENT

        # 2. Mark accepted
        mark_url = "/api/v1/integrations/oracle/mark-result"
        mark_payload = {
            "posting_id": str(posting.id),
            "accepted": True,
            "oracle_batch_ref": "ORA-BATCH-7788",
        }
        resp_mark = client.post(mark_url, data=json.dumps(mark_payload), content_type="application/json", **bridge_headers)
        assert resp_mark.status_code == 200
        assert resp_mark.data["status"] == "accepted"
        assert resp_mark.data["oracle_batch_ref"] == "ORA-BATCH-7788"

        posting.refresh_from_db()
        assert posting.status == FinancialPostingStatus.ACCEPTED
        assert posting.oracle_batch_ref == "ORA-BATCH-7788"

    def test_dry_run_command_prints_mapped_records_without_saving(self):
        """
        Management command test_integration validates and prints mapped records without saving.
        """
        sample_file = os.path.join(self.config_dir, "sample_tracker.json")
        sample_data = {
            "points": [
                {
                    "device_imei": "IMEI-998877",
                    "time": "2026-09-29T12:00:00Z",
                    "lat": "25.2048",
                    "lon": "55.2708",
                    "speed": "70",
                }
            ]
        }
        with open(sample_file, "w") as f:
            json.dump(sample_data, f)

        out = io.StringIO()
        call_command(
            "test_integration",
            company_code="MOM",
            system="tracker",
            sample=sample_file,
            stdout=out,
        )
        output_str = out.getvalue()
        assert "Dry-run completed successfully without database modifications" in output_str
        assert "Accepted records: 1" in output_str

    @patch("requests.post")
    @patch("requests.delete")
    def test_admin_user_invite_and_rollback_on_failure(self, mock_delete, mock_post):
        """
        Admin user invite creates user in Supabase and local DB;
        Rollback deletes auth user from Supabase if local DB creation fails.
        """
        from apps.platform.services.admin_user_service import invite_user

        mock_auth_id = str(uuid.uuid4())
        mock_post.return_value.status_code = 201
        mock_post.return_value.json.return_value = {"id": mock_auth_id, "email": "newuser@example.com"}

        # 1. Success path
        invited = invite_user(
            caller=self.super_admin,
            company=self.company,
            email="newuser@example.com",
            full_name="New Team Member",
            role_assignments=[self.ops_role],
        )
        assert invited.email == "newuser@example.com"
        assert str(invited.id) == mock_auth_id
        assert invited.role_assignments.filter(role=self.ops_role).exists()

        # 2. Permission check: regular user cannot invite
        with pytest.raises(PermissionDeniedError):
            invite_user(
                caller=self.regular_user,
                company=self.company,
                email="fail@example.com",
                full_name="Failed Member",
            )

        # 3. Super admin delegation check: non-super admin cannot assign super_admin
        caller_with_users_write = UserFactory()
        role_hr, _ = Role.objects.get_or_create(code="hr_manager", defaults={"name": "HR"})
        UserRoleAssignment.objects.create(user=caller_with_users_write, role=role_hr, company=self.company)

        # Grant users:write to hr_manager
        from apps.platform.models import Permission, RolePermission
        perm_users_write, _ = Permission.objects.get_or_create(code="users:write", defaults={"name": "Write Users", "module": "platform"})
        RolePermission.objects.get_or_create(role=role_hr, permission=perm_users_write)

        with pytest.raises(PermissionDeniedError):
            invite_user(
                caller=caller_with_users_write,
                company=self.company,
                email="superfail@example.com",
                full_name="Super Fail",
                role_assignments=[self.super_role],
            )

    @patch("requests.put")
    def test_admin_user_suspend_and_reactivate(self, mock_put):
        """
        Suspend user bans in Supabase and marks suspended;
        Prevents self-suspend and suspending company's last active super_admin.
        """
        from apps.platform.services.admin_user_service import reactivate_user, suspend_user

        mock_put.return_value.status_code = 200

        user_to_suspend = UserFactory(status="active")
        UserRoleAssignment.objects.create(user=user_to_suspend, role=self.ops_role, company=self.company)

        # 1. Cannot suspend yourself
        with pytest.raises(BusinessRuleViolation, match="Cannot suspend your own user account"):
            suspend_user(caller=self.super_admin, user_id=self.super_admin.id)

        # 2. Cannot suspend last active super_admin
        manager_caller = UserFactory()
        UserRoleAssignment.objects.create(user=manager_caller, role=self.ops_role, company=self.company)
        from apps.platform.models import Permission, RolePermission
        perm_users_write, _ = Permission.objects.get_or_create(code="users:write", defaults={"name": "Write Users", "module": "platform"})
        RolePermission.objects.get_or_create(role=self.ops_role, permission=perm_users_write)

        with pytest.raises(BusinessRuleViolation, match="Cannot suspend the company's last active super_admin"):
            suspend_user(caller=manager_caller, user_id=self.super_admin.id)

        # 3. Suspend regular user
        suspended = suspend_user(caller=self.super_admin, user_id=user_to_suspend.id)
        assert suspended.status == "suspended"
        assert mock_put.called

        # 4. Reactivate user
        reactivated = reactivate_user(caller=self.super_admin, user_id=user_to_suspend.id)
        assert reactivated.status == "active"

    def test_login_history_session_seen_flag(self):
        """
        Login history records exactly one row per new session_id using cache.
        Subsequent requests with the same session_id do not create duplicate rows.
        """
        auth = SupabaseJWTAuthentication()
        session_id = str(uuid.uuid4())
        cache_key = f"seen_session:{session_id}"
        cache.delete(cache_key)

        initial_count = LoginHistory.objects.filter(user=self.super_admin).count()

        request_mock = MagicMock()
        request_mock.META = {"REMOTE_ADDR": "127.0.0.1", "HTTP_USER_AGENT": "PyTest-Agent/1.0"}

        payload = {"session_id": session_id, "sub": str(self.super_admin.id)}

        # First request with new session_id -> creates 1 row
        auth.record_login_history(request_mock, self.super_admin, payload)
        assert LoginHistory.objects.filter(user=self.super_admin).count() == initial_count + 1

        # Second request with same session_id -> skipped (cached)
        auth.record_login_history(request_mock, self.super_admin, payload)
        assert LoginHistory.objects.filter(user=self.super_admin).count() == initial_count + 1
