import uuid
import pytest
from rest_framework.test import APIClient
from core.auth import SupabaseUser


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def mock_supabase_user():
    user_id = uuid.uuid4()
    return SupabaseUser(
        user_id=user_id,
        email="testadmin@example.com",
        payload={"sub": str(user_id), "email": "testadmin@example.com", "role": "authenticated"},
    )


@pytest.fixture
def authenticated_client(api_client, mock_supabase_user):
    api_client.force_authenticate(user=mock_supabase_user)
    return api_client


@pytest.fixture(autouse=True)
def guard_test_database_isolation():
    """Ensure automated tests never run against momentum_dev (#26)."""
    from django.db import connection
    db_name = connection.settings_dict.get("NAME", "")
    if db_name == "momentum_dev":
        raise RuntimeError(
            "FATAL SAFETY VIOLATION: Automated tests attempted to connect to 'momentum_dev'! "
            "Tests must run on a separate test database (test_momentum_dev)."
        )


@pytest.fixture(autouse=True)
def guard_supabase_real_api_calls(monkeypatch):
    """Guard against automated tests calling the real Supabase project URL."""
    from django.conf import settings
    import requests
    from urllib.parse import urlparse

    real_supabase_url = getattr(settings, "SUPABASE_URL", "")
    real_host = urlparse(real_supabase_url).netloc.lower() if real_supabase_url else ""

    orig_request = requests.Session.request

    def guarded_request(self, method, url, *args, **kwargs):
        parsed = urlparse(str(url))
        req_host = parsed.netloc.lower()
        if real_host and req_host == real_host and real_host != "example.supabase.co":
            raise RuntimeError(
                f"FATAL SAFETY VIOLATION: Test attempted to call REAL Supabase URL ({url})! "
                "All Supabase admin calls must be mocked in tests."
            )
        return orig_request(self, method, url, *args, **kwargs)

    monkeypatch.setattr(requests.Session, "request", guarded_request)

