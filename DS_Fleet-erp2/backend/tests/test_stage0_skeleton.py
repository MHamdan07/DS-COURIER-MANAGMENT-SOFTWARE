import uuid
from decimal import Decimal
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework import status
from core.exceptions import ApplicationError, StateTransitionError
from core.money import quantize_fuel, quantize_money, to_decimal
from core.state_machine import StateMachine, transition_state


from unittest.mock import patch
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIRequestFactory
from config.urls import HealthCheckView


def test_health_check_endpoint_connected():
    factory = APIRequestFactory()
    request = factory.get("/api/v1/health/")
    with patch("django.db.connection.cursor") as mock_cursor:
        mock_cursor.return_value.__enter__.return_value.execute.return_value = None
        view = HealthCheckView.as_view()
        response = view(request)
        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert data["status"] == "healthy"
        assert data["database"] == "connected"
        assert data["version"] == "2.0.0"


def test_health_check_endpoint_degraded():
    factory = APIRequestFactory()
    request = factory.get("/api/v1/health/")
    with patch("django.db.connection.cursor", side_effect=Exception("DB Connection failed")):
        view = HealthCheckView.as_view()
        response = view(request)
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.data
        assert data["status"] == "degraded"
        assert data["database"] == "unreachable"


def test_openapi_schema_generation():
    generator = SchemaGenerator()
    schema = generator.get_schema()
    assert schema is not None
    assert "paths" in schema
    assert "/api/v1/health/" in schema["paths"]


@pytest.mark.django_db
def test_create_local_admin_validation():
    # Valid arguments should pass validation in Stage 0
    valid_uuid = str(uuid.uuid4())
    call_command(
        "create_local_admin",
        auth_user_id=valid_uuid,
        email="admin@momentum.test",
        full_name="Operations Admin",
        company_code="HQ",
    )

    # Invalid UUID should raise CommandError
    with pytest.raises(CommandError, match="not a valid UUID"):
        call_command(
            "create_local_admin",
            auth_user_id="invalid-uuid-string",
            email="admin@momentum.test",
            full_name="Operations Admin",
            company_code="HQ",
        )

    # Invalid email should raise CommandError
    with pytest.raises(CommandError, match="not a valid email"):
        call_command(
            "create_local_admin",
            auth_user_id=valid_uuid,
            email="not-an-email",
            full_name="Operations Admin",
            company_code="HQ",
        )


def test_money_and_decimal_utilities():
    assert quantize_money("123.456") == Decimal("123.46")
    assert quantize_money(100) == Decimal("100.00")
    assert quantize_fuel("45.6789") == Decimal("45.679")

    # Disallow floats explicitly
    with pytest.raises(TypeError, match="Float value"):
        to_decimal(12.34)


def test_state_machine_transition():
    transitions = {
        "draft": ["submitted", "cancelled"],
        "submitted": ["approved", "rejected"],
        "approved": [],
    }

    class DummyEntity:
        def __init__(self, status):
            self.status = status

    item = DummyEntity("draft")
    transition_state(item, "status", "submitted", transitions)
    assert item.status == "submitted"

    # Invalid transition should raise StateTransitionError
    with pytest.raises(StateTransitionError, match="Invalid state transition"):
        transition_state(item, "status", "draft", transitions)


def test_custom_exception_structure():
    err = ApplicationError(detail="Custom failure", code="CUSTOM_CODE", status_code=400)
    assert err.status_code == 400
    assert err.code == "CUSTOM_CODE"
    assert err.message == "Custom failure"
