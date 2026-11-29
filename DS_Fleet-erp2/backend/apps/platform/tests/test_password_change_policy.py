import datetime
import uuid
import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.platform.models import AuditLog, Company, Branch, Permission, Role, RolePermission, Setting, User, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.platform.services.admin_user_service import (
    invite_user,
    reset_user_password,
    complete_password_change,
)
from apps.platform.services.settings_service import (
    is_first_login_password_change_required,
    set_setting,
)


@pytest.fixture
def platform_auth_setup(db):
    company = CompanyFactory(name="HQ Logistics LLC")
    branch = BranchFactory(company=company, code="HQ")

    # Permissions
    perm_codes = ["users:read", "users:create", "users:write", "users:delete", "platform:modules"]
    for p_code in perm_codes:
        module, action = p_code.split(":")
        Permission.objects.get_or_create(code=p_code, defaults={"module": module, "action": action})

    # Super Admin
    admin_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    for p in Permission.objects.filter(code__in=perm_codes):
        RolePermission.objects.get_or_create(role=admin_role, permission=p)

    admin = UserFactory(email="admin@momentum.ae")
    UserRoleAssignment.objects.create(
        user=admin, role=admin_role, company=company, branch=branch, valid_from=datetime.date(2026, 1, 1)
    )

    # Standard User
    user_role, _ = Role.objects.get_or_create(code="dispatcher", defaults={"name": "Dispatcher"})
    regular_user = UserFactory(email="dispatcher@momentum.ae")
    UserRoleAssignment.objects.create(
        user=regular_user, role=user_role, company=company, branch=branch, valid_from=datetime.date(2026, 1, 1)
    )

    return {
        "company": company,
        "branch": branch,
        "admin": admin,
        "regular_user": regular_user,
        "user_role": user_role,
    }


@pytest.fixture(autouse=True)
def mock_supabase_admin_calls(monkeypatch):
    """Ensure all Supabase admin calls in password change tests are mocked."""
    from apps.platform.services import admin_user_service

    def fake_create_or_invite(email, full_name="", phone="", temp_password=None):
        return {
            "id": str(uuid.uuid4()),
            "email": email,
            "user_metadata": {
                "full_name": full_name,
                "phone": phone,
                "force_password_change": bool(temp_password),
            },
        }

    monkeypatch.setattr(admin_user_service, "create_or_invite_supabase_user", fake_create_or_invite)

    # Also mock requests.put in reset_user_password by intercepting requests.put
    import requests

    class FakeResponse:
        def __init__(self, status_code=200, json_data=None, text=""):
            self.status_code = status_code
            self._json = json_data or {}
            self.text = text

        def json(self):
            return self._json

    orig_put = requests.put

    def fake_put(url, *args, **kwargs):
        if "auth/v1/admin/users" in str(url):
            return FakeResponse(status_code=200, json_data={"id": str(uuid.uuid4())})
        return orig_put(url, *args, **kwargs)

    monkeypatch.setattr(requests, "put", fake_put)


@pytest.mark.django_db
class TestPasswordChangePolicy:
    """Item #62: Force password change on first login for temporary password users."""

    def test_invite_user_with_temp_password_sets_must_change_password(self, platform_auth_setup):
        """When require_password_change_on_first_login is True (default), must_change_password is True."""
        set_setting("require_password_change_on_first_login", True)
        assert is_first_login_password_change_required() is True

        unique_email_1 = f"newhire_{uuid.uuid4().hex[:8]}@momentum.ae"
        user = invite_user(
            caller=platform_auth_setup["admin"],
            company=platform_auth_setup["company"],
            email=unique_email_1,
            full_name="Tariq Mansoor",
            role_assignments=[{"role": platform_auth_setup["user_role"]}],
            temp_password="InitialTempPass123!",
        )

        assert user.must_change_password is True
        assert user.status == "invited"

    def test_invite_user_with_policy_disabled_does_not_set_flag(self, platform_auth_setup):
        """When require_password_change_on_first_login is False, must_change_password is False."""
        set_setting("require_password_change_on_first_login", False)
        assert is_first_login_password_change_required() is False

        unique_email_2 = f"newhire_{uuid.uuid4().hex[:8]}@momentum.ae"
        user = invite_user(
            caller=platform_auth_setup["admin"],
            company=platform_auth_setup["company"],
            email=unique_email_2,
            full_name="Salem Dhaheri",
            role_assignments=[{"role": platform_auth_setup["user_role"]}],
            temp_password="InitialTempPass123!",
        )

        assert user.must_change_password is False

    def test_complete_password_change_clears_flag_and_activates_user(self, platform_auth_setup):
        """Calling complete_password_change clears the flag and transitions invited status to active."""
        user = UserFactory(email="tempuser@momentum.ae", status="invited", must_change_password=True)

        res = complete_password_change(user=user)
        assert res["status"] == "ok"
        user.refresh_from_db()
        assert user.must_change_password is False
        assert user.status == "active"

        # Check AuditLog: password_changed event without plaintext password in payload
        audit = AuditLog.objects.filter(entity_type="User", entity_id=user.id, action="update").first()
        assert audit is not None
        assert audit.new_values.get("action") == "password_change_completed"
        assert "InitialTempPass123!" not in str(audit.new_values)
        assert "temporary_password" not in audit.new_values

    def test_system_parameter_toggle_endpoint_permissions(self, platform_auth_setup):
        """Super Admin can get/set toggle; regular users receive 403 Forbidden."""
        client = APIClient()

        # Regular user tries to access toggle
        client.force_authenticate(user=platform_auth_setup["regular_user"])
        res_forbidden = client.get("/api/v1/platform/system-parameters/require-password-change/")
        assert res_forbidden.status_code == status.HTTP_403_FORBIDDEN

        res_post_forbidden = client.post(
            "/api/v1/platform/system-parameters/require-password-change/", {"enabled": False}, format="json"
        )
        assert res_post_forbidden.status_code == status.HTTP_403_FORBIDDEN

        # Super admin accesses toggle
        client.force_authenticate(user=platform_auth_setup["admin"])
        res_get = client.get("/api/v1/platform/system-parameters/require-password-change/")
        assert res_get.status_code == status.HTTP_200_OK

        res_post = client.post(
            "/api/v1/platform/system-parameters/require-password-change/", {"enabled": False}, format="json"
        )
        assert res_post.status_code == status.HTTP_200_OK
        assert res_post.data["required"] is False

    def test_admin_reset_user_password(self, platform_auth_setup):
        """Super Admin can generate a new temporary password, setting must_change_password=True."""
        client = APIClient()
        target_user = UserFactory(email="forgotten@momentum.ae", status="invited", must_change_password=False)

        client.force_authenticate(user=platform_auth_setup["admin"])
        res = client.post(f"/api/v1/platform/users/{target_user.id}/reset-password/")
        assert res.status_code == status.HTTP_200_OK
        assert "temporary_password" in res.data
        temp_pwd = res.data["temporary_password"]

        target_user.refresh_from_db()
        assert target_user.must_change_password is True

        # Check AuditLog
        audit = AuditLog.objects.filter(entity_type="User", entity_id=target_user.id, action="update").first()
        assert audit is not None
        assert audit.new_values.get("action") == "password_reset"
        assert temp_pwd not in str(audit.new_values)
        assert "temporary_password" not in audit.new_values

    def test_reset_password_active_email_invited_user(self, platform_auth_setup):
        """#63: Super admin can reset password for an active user created via email invite."""
        client = APIClient()
        target_user = UserFactory(email="email_invited_active@momentum.ae", status="active", must_change_password=False)
        UserRoleAssignment.objects.create(
            user=target_user,
            role=platform_auth_setup["user_role"],
            company=platform_auth_setup["company"],
            branch=platform_auth_setup["branch"],
            valid_from=datetime.date(2026, 1, 1),
        )

        client.force_authenticate(user=platform_auth_setup["admin"])
        res = client.post(
            f"/api/v1/platform/users/{target_user.id}/reset-password/",
            HTTP_X_FORWARDED_FOR="192.168.1.100, 10.0.0.1",
        )
        assert res.status_code == status.HTTP_200_OK
        assert "temporary_password" in res.data
        temp_pwd = res.data["temporary_password"]

        target_user.refresh_from_db()
        assert target_user.must_change_password is True

        audit = AuditLog.objects.filter(entity_type="User", entity_id=target_user.id, action="update").first()
        assert audit is not None
        assert audit.new_values.get("action") == "password_reset"
        assert audit.ip_address == "192.168.1.100"
        assert temp_pwd not in str(audit.new_values)

    def test_reset_password_active_temp_password_user(self, platform_auth_setup):
        """#63: Super admin can reset password for an active user created via temp password."""
        client = APIClient()
        target_user = UserFactory(email="temp_pwd_active@momentum.ae", status="active", must_change_password=False)
        UserRoleAssignment.objects.create(
            user=target_user,
            role=platform_auth_setup["user_role"],
            company=platform_auth_setup["company"],
            branch=platform_auth_setup["branch"],
            valid_from=datetime.date(2026, 1, 1),
        )

        client.force_authenticate(user=platform_auth_setup["admin"])
        res = client.post(f"/api/v1/platform/users/{target_user.id}/reset-password/")
        assert res.status_code == status.HTTP_200_OK
        assert "temporary_password" in res.data

        target_user.refresh_from_db()
        assert target_user.must_change_password is True

    def test_non_admin_cannot_reset_password_403(self, platform_auth_setup):
        """#63: User lacking users:write permission receives 403 Forbidden."""
        client = APIClient()
        target_user = UserFactory(email="target@momentum.ae", status="active")

        client.force_authenticate(user=platform_auth_setup["regular_user"])
        res = client.post(f"/api/v1/platform/users/{target_user.id}/reset-password/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_suspended_user_cannot_be_reset(self, platform_auth_setup):
        """#63: Suspended user password cannot be reset (returns 400 Bad Request)."""
        client = APIClient()
        suspended_user = UserFactory(email="suspended@momentum.ae", status="suspended", must_change_password=False)

        client.force_authenticate(user=platform_auth_setup["admin"])
        res = client.post(f"/api/v1/platform/users/{suspended_user.id}/reset-password/")
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "Cannot reset password: User status is 'suspended'" in res.data["detail"]

        suspended_user.refresh_from_db()
        assert suspended_user.must_change_password is False

    def test_super_admin_cannot_reset_own_password(self, platform_auth_setup):
        """#63: Super admin cannot reset their own password via user list."""
        client = APIClient()
        admin = platform_auth_setup["admin"]

        client.force_authenticate(user=admin)
        res = client.post(f"/api/v1/platform/users/{admin.id}/reset-password/")
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert "cannot reset their own password via user list" in res.data["detail"]

    def test_reset_password_same_as_temp_rejection(self, platform_auth_setup):
        """#65: Setting new password identical to temporary password is rejected via server-side hash compare."""
        client = APIClient()
        target_user = UserFactory(email="employee@momentum.ae", status="active", must_change_password=False)

        # Admin resets password (stores hash in cache)
        client.force_authenticate(user=platform_auth_setup["admin"])
        reset_res = client.post(f"/api/v1/platform/users/{target_user.id}/reset-password/")
        assert reset_res.status_code == status.HTTP_200_OK
        temp_pwd = reset_res.data["temporary_password"]

        target_user.refresh_from_db()
        assert target_user.must_change_password is True

        # Target user tries to set same password as temporary password (server-side hash compare only)
        user_client = APIClient()
        user_client.force_authenticate(user=target_user)
        err_res = user_client.post(
            "/api/v1/platform/me/complete-password-change/",
            {"new_password": temp_pwd},
            format="json",
        )
        assert err_res.status_code == status.HTTP_400_BAD_REQUEST
        assert "New password must be different from the temporary password." in err_res.data["detail"]

        target_user.refresh_from_db()
        assert target_user.must_change_password is True

    def test_reset_login_set_password_access_flow(self, platform_auth_setup):
        """#65: Full flow: reset -> login with temp -> set new password -> access workspace."""
        client = APIClient()
        target_user = UserFactory(email="reset_flow@momentum.ae", status="invited", must_change_password=False)
        UserRoleAssignment.objects.create(
            user=target_user,
            role=platform_auth_setup["user_role"],
            company=platform_auth_setup["company"],
            branch=platform_auth_setup["branch"],
            valid_from=datetime.date(2026, 1, 1),
        )

        # 1. Reset by super admin
        client.force_authenticate(user=platform_auth_setup["admin"])
        res = client.post(f"/api/v1/platform/users/{target_user.id}/reset-password/")
        assert res.status_code == status.HTTP_200_OK
        temp_pwd = res.data["temporary_password"]

        target_user.refresh_from_db()
        assert target_user.must_change_password is True

        # 2. User logs in with temp password & submits valid new password on Set Password screen
        user_client = APIClient()
        user_client.force_authenticate(user=target_user)

        change_res = user_client.post(
            "/api/v1/platform/me/complete-password-change/",
            {"new_password": "CompletelyNewSecretPassword2026!"},
            format="json",
        )
        assert change_res.status_code == status.HTTP_200_OK
        assert change_res.data["must_change_password"] is False

        # 3. Access verified: flag is cleared and user is active
        target_user.refresh_from_db()
        assert target_user.must_change_password is False
        assert target_user.status == "active"

        # Check me endpoint access
        me_res = user_client.get("/api/v1/platform/me/")
        assert me_res.status_code == status.HTTP_200_OK
        assert me_res.data["must_change_password"] is False

    def test_set_password_endpoints_without_session_401(self):
        """#65: Calling complete-password-change or me without an active session returns 401."""
        client = APIClient()

        # Without session, complete-password-change returns 401
        res = client.post(
            "/api/v1/platform/me/complete-password-change/",
            {"new_password": "SomeNewPassword123!"},
            format="json",
        )
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # Without session, profile check returns 401
        me_res = client.get("/api/v1/platform/me/")
        assert me_res.status_code == status.HTTP_401_UNAUTHORIZED


