import datetime
from decimal import Decimal
import uuid
import pytest
from rest_framework import status
from django.core.exceptions import ValidationError

from apps.platform.models import Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import CompanyFactory, UserFactory, UserRoleAssignmentFactory
from apps.masterdata.models import RateCard, RateCardLine
from apps.masterdata.tests.factories import (
    ContractFactory,
    CustomerFactory,
    RateCardFactory,
    RateCardLineFactory,
    RouteFactory,
    VehicleTypeFactory,
)
from apps.masterdata.services.contract_rate_service import (
    activate_rate_card,
    create_rate_card_version,
    get_applicable_rate,
)
from apps.operations.tests.factories import JobChargeFactory, JobFactory


def assign_permission_to_user(user, permission_code: str, company, branch=None):
    module, action = permission_code.split(":")
    perm, _ = Permission.objects.get_or_create(code=permission_code, defaults={"module": module, "action": action})
    code = f"r_{uuid.uuid4().hex[:10]}"
    role = Role.objects.create(code=code, name=f"Role {code}")
    RolePermission.objects.create(role=role, permission=perm)
    return UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )


@pytest.mark.django_db
def test_rate_card_list_isolated_by_contract_query_param(api_client):
    """Rate cards endpoint filters strictly by contract parameter."""
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "customers:read", company)
    api_client.force_authenticate(user=user)

    contract_a = ContractFactory(company=company, contract_no="CTR-ABC-001")
    contract_b = ContractFactory(company=company, contract_no="CTR-XYZ-001")

    card_a = RateCardFactory(contract=contract_a, valid_from=datetime.date(2026, 10, 1), status="active")
    card_b = RateCardFactory(contract=contract_b, valid_from=datetime.date(2026, 10, 5), status="draft")

    # When querying for Contract A
    res_a = api_client.get(f"/api/v1/masterdata/rate-cards/?contract={contract_a.id}")
    assert res_a.status_code == status.HTTP_200_OK
    results_a = res_a.json()["results"]
    ids_a = [c["id"] for c in results_a]
    assert str(card_a.id) in ids_a
    assert str(card_b.id) not in ids_a

    # When querying for Contract B
    res_b = api_client.get(f"/api/v1/masterdata/rate-cards/?contract={contract_b.id}")
    assert res_b.status_code == status.HTTP_200_OK
    results_b = res_b.json()["results"]
    ids_b = [c["id"] for c in results_b]
    assert str(card_b.id) in ids_b
    assert str(card_a.id) not in ids_b


@pytest.mark.django_db
def test_create_rate_card_version_copies_only_from_same_contract(api_client):
    """Creating a new rate card version copies lines strictly from the previous version of the same contract."""
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "customers:read", company)
    assign_permission_to_user(user, "customers:write", company)
    api_client.force_authenticate(user=user)

    contract_a = ContractFactory(company=company, contract_no="CTR-ABC-001")
    contract_b = ContractFactory(company=company, contract_no="CTR-XYZ-001")

    vtype = VehicleTypeFactory()
    route_abc = RouteFactory(company=company, route_code="JAP-AQZ")
    route_xyz1 = RouteFactory(company=company, route_code="JAP-DIC")
    route_xyz2 = RouteFactory(company=company, route_code="DIC-JAP")

    # Contract A has an active card with 1 line (1500)
    card_a = RateCardFactory(contract=contract_a, valid_from=datetime.date(2026, 10, 1), status="active")
    RateCardLineFactory(rate_card=card_a, vehicle_type=vtype, route=route_abc, rate=Decimal("1500.00"))

    # Contract B creates its initial rate card -> should have 0 lines (must NOT copy ABC's lines)
    res_b1 = api_client.post(
        "/api/v1/masterdata/rate-cards/",
        {
            "contract": str(contract_b.id),
            "valid_from": "2026-10-05",
            "status": "draft",
        },
        format="json",
    )
    assert res_b1.status_code == status.HTTP_201_CREATED
    card_b1_id = res_b1.json()["id"]
    card_b1 = RateCard.objects.get(id=card_b1_id)
    assert card_b1.lines.count() == 0

    # Add lines to Contract B's card
    RateCardLineFactory(rate_card=card_b1, vehicle_type=vtype, route=route_xyz1, rate=Decimal("1200.00"))
    RateCardLineFactory(rate_card=card_b1, vehicle_type=vtype, route=route_xyz2, rate=Decimal("1100.00"))
    assert card_b1.lines.count() == 2

    # Now create version 2 for Contract B (valid_from 2026-11-01)
    res_b2 = api_client.post(
        "/api/v1/masterdata/rate-cards/",
        {
            "contract": str(contract_b.id),
            "valid_from": "2026-11-01",
            "status": "draft",
        },
        format="json",
    )
    assert res_b2.status_code == status.HTTP_201_CREATED
    card_b2_id = res_b2.json()["id"]
    card_b2 = RateCard.objects.get(id=card_b2_id)

    # Should have copied exactly the 2 lines from card_b1, NOT the line from card_a
    assert card_b2.lines.count() == 2
    b2_routes = set(card_b2.lines.values_list("route__route_code", flat=True))
    assert b2_routes == {"JAP-DIC", "DIC-JAP"}
    assert "JAP-AQZ" not in b2_routes


@pytest.mark.django_db
def test_rate_card_activation_affects_only_same_contract():
    """Activating a rate card deactivates/sets valid_to only on prior cards of the same contract."""
    company = CompanyFactory()
    contract_a = ContractFactory(company=company, contract_no="CTR-ABC-001")
    contract_b = ContractFactory(company=company, contract_no="CTR-XYZ-001")

    # Contract A has an active card
    card_a = RateCardFactory(contract=contract_a, valid_from=datetime.date(2026, 10, 1), valid_to=None, status="active")

    # Contract B has an active card (from 2026-10-01) and a draft card (from 2026-10-05)
    card_b1 = RateCardFactory(contract=contract_b, valid_from=datetime.date(2026, 10, 1), valid_to=None, status="active")
    card_b2 = RateCardFactory(contract=contract_b, valid_from=datetime.date(2026, 10, 5), valid_to=None, status="draft")

    # Activate Contract B's card
    activate_rate_card(card_b2.id)

    card_b1.refresh_from_db()
    card_b2.refresh_from_db()
    card_a.refresh_from_db()

    # Contract B cards updated
    assert card_b2.status == "active"
    assert card_b2.valid_to is None
    assert card_b1.status in ["active", "expired"]
    assert card_b1.valid_to == datetime.date(2026, 10, 4)

    # Contract A card MUST NOT be altered
    assert card_a.status == "active"
    assert card_a.valid_to is None


@pytest.mark.django_db
def test_prevent_duplicate_valid_from_for_same_contract(api_client):
    """Validation prevents two rate cards on the same contract with the same valid_from date."""
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "customers:read", company)
    assign_permission_to_user(user, "customers:write", company)
    api_client.force_authenticate(user=user)

    contract = ContractFactory(company=company)
    RateCardFactory(contract=contract, valid_from=datetime.date(2026, 10, 5), status="draft")

    # Attempting to create another card with the same valid_from via API returns 400
    res = api_client.post(
        "/api/v1/masterdata/rate-cards/",
        {
            "contract": str(contract.id),
            "valid_from": "2026-10-05",
            "status": "draft",
        },
        format="json",
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST
    assert "already exists for this contract" in str(res.json())

    # Model clean() also rejects it
    duplicate_card = RateCard(contract=contract, valid_from=datetime.date(2026, 10, 5), status="draft")
    with pytest.raises(ValidationError, match="already exists for this contract"):
        duplicate_card.clean()


@pytest.mark.django_db
def test_rate_line_delete_protected_error_handled(api_client):
    """Deleting a rate line that is used by a job charge returns 400 with a clear error, not 500."""
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "customers:read", company)
    assign_permission_to_user(user, "customers:write", company)
    api_client.force_authenticate(user=user)

    contract = ContractFactory(company=company)
    card = RateCardFactory(contract=contract, status="draft")
    line = RateCardLineFactory(rate_card=card, rate=Decimal("1500.00"))

    # 1. Unreferenced line can be deleted
    unreferenced_line = RateCardLineFactory(rate_card=card, rate=Decimal("2000.00"))
    res_del_ok = api_client.delete(f"/api/v1/masterdata/rate-card-lines/{unreferenced_line.id}/")
    assert res_del_ok.status_code == status.HTTP_204_NO_CONTENT
    assert not RateCardLine.objects.filter(id=unreferenced_line.id).exists()

    # 2. Attach a JobCharge to the other line
    job = JobFactory(company=company)
    JobChargeFactory(job=job, rate_card_line=line)

    # Attempting to delete the line now returns 400/422 with a descriptive error message
    res_del_fail = api_client.delete(f"/api/v1/masterdata/rate-card-lines/{line.id}/")
    assert res_del_fail.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY)
    err_body = str(res_del_fail.json())
    assert "Cannot delete rate line" in err_body
    assert "job charge" in err_body


@pytest.mark.django_db
def test_job_rate_lookup_picks_correct_contract_line():
    """Job rate lookup respects contract boundaries and retrieves the exact contract's line."""
    company = CompanyFactory()
    contract_a = ContractFactory(company=company, contract_no="CTR-ABC-001")
    contract_b = ContractFactory(company=company, contract_no="CTR-XYZ-001")

    vtype = VehicleTypeFactory()
    route = RouteFactory(company=company)

    card_a = RateCardFactory(contract=contract_a, valid_from=datetime.date(2026, 10, 1), status="active")
    RateCardLineFactory(
        rate_card=card_a,
        charge_type="freight",
        vehicle_type=vtype,
        route=route,
        rate=Decimal("1500.00"),
    )

    card_b = RateCardFactory(contract=contract_b, valid_from=datetime.date(2026, 10, 5), status="active")
    RateCardLineFactory(
        rate_card=card_b,
        charge_type="freight",
        vehicle_type=vtype,
        route=route,
        rate=Decimal("1200.00"),
    )

    lookup_date = datetime.date(2026, 10, 10)

    # Contract A lookup
    rate_a = get_applicable_rate(
        contract_id=contract_a.id,
        charge_type="freight",
        vehicle_type_id=vtype.id,
        route_id=route.id,
        date=lookup_date,
    )
    assert rate_a == Decimal("1500.00")

    # Contract B lookup
    rate_b = get_applicable_rate(
        contract_id=contract_b.id,
        charge_type="freight",
        vehicle_type_id=vtype.id,
        route_id=route.id,
        date=lookup_date,
    )
    assert rate_b == Decimal("1200.00")


@pytest.mark.django_db
def test_contract_type_display_and_customer_currency_default(api_client):
    """Customer currency defaults to PKR and contract includes contract_type_display."""
    company = CompanyFactory()
    user = UserFactory()
    assign_permission_to_user(user, "customers:read", company)
    assign_permission_to_user(user, "customers:write", company)
    api_client.force_authenticate(user=user)

    # Create customer without currency -> defaults to PKR
    res_cust = api_client.post(
        "/api/v1/masterdata/customers/",
        {
            "customer_code": "CUST-TEST-001",
            "name": "Test Customer LLC",
            "company": str(company.id),
        },
        format="json",
    )
    assert res_cust.status_code == status.HTTP_201_CREATED
    cust_data = res_cust.json()
    assert cust_data.get("currency_code") == "PKR"

    # Create contract with per_trip
    res_ctr = api_client.post(
        "/api/v1/masterdata/contracts/",
        {
            "customer": cust_data["id"],
            "contract_no": "CTR-TEST-001",
            "contract_type": "per_trip",
            "start_date": "2026-10-01",
            "billing_cycle": "monthly",
            "company": str(company.id),
        },
        format="json",
    )
    assert res_ctr.status_code == status.HTTP_201_CREATED
    ctr_data = res_ctr.json()
    assert ctr_data["contract_type"] == "per_trip"
    assert ctr_data.get("contract_type_display") == "Per Trip Rate Agreement"


@pytest.mark.django_db
def test_lookup_endpoints_accessible_by_authenticated_users(api_client):
    """Lookup endpoints are readable by any authenticated user for forms."""
    company = CompanyFactory()
    user = UserFactory()
    UserRoleAssignmentFactory(user=user, company=company)
    api_client.force_authenticate(user=user)

    endpoints = [
        "/api/v1/platform/currencies/",
        "/api/v1/platform/tax-codes/",
        "/api/v1/platform/departments/",
        "/api/v1/masterdata/routes/",
        "/api/v1/masterdata/locations/",
        "/api/v1/masterdata/vehicle-types/",
        "/api/v1/maintenance/service-categories/",
    ]

    for ep in endpoints:
        res = api_client.get(ep)
        assert res.status_code == status.HTTP_200_OK, f"Failed accessing {ep}: {res.status_code}"
