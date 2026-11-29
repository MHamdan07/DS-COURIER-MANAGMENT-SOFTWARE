import base64
import datetime
import json
import uuid
from unittest.mock import MagicMock, patch
import jwt
import pytest
from django.conf import settings
from rest_framework import status
from apps.platform.models import User, Role, Permission, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import UserFactory, CompanyFactory, RoleFactory


def make_jwt(header: dict, payload: dict) -> str:
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().rstrip("=")
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return f"{h}.{p}.fake_signature"


@pytest.mark.django_db
def test_auth_hs256_missing_secret(api_client):
    """Token signed with HS256 while SUPABASE_JWT_SECRET is empty must return 401, never 500."""
    token = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": 9999999999},
        "super-secret-key-at-least-32-bytes-long",
        algorithm="HS256"
    )
    with patch.object(settings, "SUPABASE_JWT_SECRET", ""):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error"]["code"] in ["AUTHENTICATION_FAILED", "NOT_AUTHENTICATED"]


@pytest.mark.django_db
def test_auth_asymmetric_missing_kid(api_client):
    """Token with RS256 without 'kid' must return 401, never 500."""
    token = make_jwt({"alg": "RS256", "typ": "JWT"}, {"sub": str(uuid.uuid4())})
    with patch.object(settings, "SUPABASE_JWT_SECRET", ""):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error"]["code"] in ["AUTHENTICATION_FAILED", "NOT_AUTHENTICATED"]


@pytest.mark.django_db
def test_auth_jwks_fetch_failure(api_client):
    """JWKS fetch failure or unknown kid must return 401, never 500."""
    token = make_jwt({"alg": "RS256", "typ": "JWT", "kid": "unknown-kid"}, {"sub": str(uuid.uuid4())})
    with patch("core.auth.get_jwks_client") as mock_jwks:
        mock_client = MagicMock()
        mock_client.get_signing_key_from_jwt.side_effect = Exception("Connection refused fetching JWKS")
        mock_jwks.return_value = mock_client
        with patch.object(settings, "SUPABASE_JWT_SECRET", ""):
            api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            response = api_client.get("/api/v1/platform/me/")
            assert response.status_code == status.HTTP_401_UNAUTHORIZED
            assert response.json()["error"]["code"] in ["AUTHENTICATION_FAILED", "NOT_AUTHENTICATED"]


@pytest.mark.django_db
def test_auth_valid_token_user_not_found(api_client):
    """Valid token but user id does not exist in users table must return 403, never 500."""
    unregistered_uuid = uuid.uuid4()
    with patch("core.auth.SupabaseJWTAuthentication.verify_token") as mock_verify:
        mock_verify.return_value = {"sub": str(unregistered_uuid), "email": "ghost@example.com"}
        api_client.credentials(HTTP_AUTHORIZATION="Bearer fake.jwt.token")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        data = response.json()
        assert data["error"]["code"] == "PERMISSION_DENIED"
        assert "not registered" in data["error"]["message"].lower()


@pytest.mark.django_db
def test_auth_valid_token_inactive_user(api_client):
    """Valid token but user account is inactive or suspended must return 403, never 500."""
    inactive_user = UserFactory(status="suspended")
    with patch("core.auth.SupabaseJWTAuthentication.verify_token") as mock_verify:
        mock_verify.return_value = {"sub": str(inactive_user.id), "email": inactive_user.email}
        api_client.credentials(HTTP_AUTHORIZATION="Bearer fake.jwt.token")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        data = response.json()
        assert data["error"]["code"] == "PERMISSION_DENIED"
        assert "inactive" in data["error"]["message"].lower()


@pytest.mark.django_db
def test_auth_cache_error_login_history_resilience(api_client):
    """Cache connection error during login history must fall back to LocMemCache and not fail the request."""
    user = UserFactory(status="active")
    company = CompanyFactory()
    role = RoleFactory(code="ops_officer")
    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    with patch("core.auth.SupabaseJWTAuthentication.verify_token") as mock_verify:
        mock_verify.return_value = {
            "sub": str(user.id),
            "email": user.email,
            "session_id": "test-session-123",
        }
        # Simulate Redis/cache failure on default cache
        with patch("django.core.cache.cache.add", side_effect=Exception("Redis connection refused")):
            api_client.credentials(HTTP_AUTHORIZATION="Bearer fake.jwt.token")
            response = api_client.get("/api/v1/platform/me/")
            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            assert data["id"] == str(user.id)
            assert data["email"] == user.email


@pytest.mark.django_db
def test_auth_jwt_audience_verification(api_client):
    """Token with aud='authenticated' succeeds; token with wrong or missing aud fails with 401."""
    secret = "a" * 32
    user = UserFactory(status="active")
    company = CompanyFactory()
    role = RoleFactory(code="ops_officer")
    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    # 1. Token with correct aud='authenticated'
    valid_token = jwt.encode(
        {"sub": str(user.id), "email": user.email, "aud": "authenticated", "exp": 9999999999},
        secret,
        algorithm="HS256"
    )
    with patch.object(settings, "SUPABASE_JWT_SECRET", secret):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {valid_token}")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_200_OK

    # 2. Token with wrong aud
    wrong_aud_token = jwt.encode(
        {"sub": str(user.id), "email": user.email, "aud": "anon", "exp": 9999999999},
        secret,
        algorithm="HS256"
    )
    with patch.object(settings, "SUPABASE_JWT_SECRET", secret):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {wrong_aud_token}")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error"]["code"] in ["AUTHENTICATION_FAILED", "NOT_AUTHENTICATED"]

    # 3. Token with missing aud
    no_aud_token = jwt.encode(
        {"sub": str(user.id), "email": user.email, "exp": 9999999999},
        secret,
        algorithm="HS256"
    )
    with patch.object(settings, "SUPABASE_JWT_SECRET", secret):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {no_aud_token}")
        response = api_client.get("/api/v1/platform/me/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["error"]["code"] in ["AUTHENTICATION_FAILED", "NOT_AUTHENTICATED"]

