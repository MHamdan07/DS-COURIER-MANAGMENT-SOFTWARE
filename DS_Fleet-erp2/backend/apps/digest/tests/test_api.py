import datetime
import uuid
import pytest
from rest_framework import status
from apps.costs.tests.factories import FuelTransactionFactory
from apps.operations.models import ExceptionStatus, ExceptionType, OperationException
from apps.operations.tests.factories import (
    JobFactory,
    OperationExceptionFactory,
    TripFactory,
    VehicleFactory,
)
from apps.platform.models import Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    RoleFactory,
    UserFactory,
)
from apps.digest.models import DailyDigest, DigestSettings


@pytest.fixture
def test_setup():
    company_a = CompanyFactory(name="Company A")
    company_b = CompanyFactory(name="Company B")
    branch_a1 = BranchFactory(company=company_a, code="BA1", name="Branch A1")
    branch_a2 = BranchFactory(company=company_a, code="BA2", name="Branch A2")
    branch_b = BranchFactory(company=company_b, code="BB", name="Branch B")

    role_user, _ = Role.objects.get_or_create(code="regular_user", defaults={"name": "Regular User"})
    role_admin, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})

    today = datetime.date.today()

    # User 1: Branch A1 only
    u_branch = UserFactory(email="branch_user@example.com", status="active")
    UserRoleAssignment.objects.create(
        user=u_branch, company=company_a, branch=branch_a1, role=role_user, valid_from=today
    )

    # User 2: All branches in Company A (branch is None)
    u_all_branches = UserFactory(email="all_user@example.com", status="active")
    UserRoleAssignment.objects.create(
        user=u_all_branches, company=company_a, branch=None, role=role_user, valid_from=today
    )

    # User 3: Settings admin in Company A
    u_admin = UserFactory(email="admin_user@example.com", status="active")
    UserRoleAssignment.objects.create(
        user=u_admin, company=company_a, branch=None, role=role_admin, valid_from=today
    )

    return {
        "company_a": company_a,
        "company_b": company_b,
        "branch_a1": branch_a1,
        "branch_a2": branch_a2,
        "branch_b": branch_b,
        "u_branch": u_branch,
        "u_all_branches": u_all_branches,
        "u_admin": u_admin,
        "role_user": role_user,
        "role_admin": role_admin,
    }


@pytest.mark.django_db
def test_unauthenticated_api_access(api_client):
    """Unauthenticated requests must receive 401 or 403."""
    res = api_client.get("/api/v1/digest/")
    assert res.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


@pytest.mark.django_db
def test_branch_user_scoping_and_cross_company_isolation(api_client, test_setup):
    """
    Branch user sees only their branch digests.
    Never sees company-wide (404 on direct detail), never sees other branches or other companies.
    """
    s = test_setup
    digest_date = datetime.date(2026, 11, 3)

    d_a1 = DailyDigest.objects.create(
        company=s["company_a"],
        branch=s["branch_a1"],
        digest_date=digest_date,
        text="Branch A1 digest",
    )
    d_a2 = DailyDigest.objects.create(
        company=s["company_a"],
        branch=s["branch_a2"],
        digest_date=digest_date,
        text="Branch A2 digest",
    )
    d_all = DailyDigest.objects.create(
        company=s["company_a"],
        branch=None,
        digest_date=digest_date,
        text="Company-wide digest",
    )
    d_b = DailyDigest.objects.create(
        company=s["company_b"],
        branch=s["branch_b"],
        digest_date=digest_date,
        text="Company B digest",
    )

    api_client.force_authenticate(user=s["u_branch"])

    # 1. List endpoint
    res = api_client.get(f"/api/v1/digest/?date={digest_date}")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert len(data) == 1
    assert data[0]["id"] == str(d_a1.id)
    assert data[0]["branch"]["id"] == str(s["branch_a1"].id)

    # 2. Detail endpoint for own branch -> 200 OK
    res_detail = api_client.get(f"/api/v1/digest/{d_a1.id}/")
    assert res_detail.status_code == status.HTTP_200_OK
    assert res_detail.json()["id"] == str(d_a1.id)

    # 3. Detail endpoint for another branch in same company -> 404
    res_other_branch = api_client.get(f"/api/v1/digest/{d_a2.id}/")
    assert res_other_branch.status_code == status.HTTP_404_NOT_FOUND

    # 4. Detail endpoint for company-wide digest -> 404 for branch user
    res_company_wide = api_client.get(f"/api/v1/digest/{d_all.id}/")
    assert res_company_wide.status_code == status.HTTP_404_NOT_FOUND

    # 5. Detail endpoint for other company's digest -> 404
    res_other_company = api_client.get(f"/api/v1/digest/{d_b.id}/")
    assert res_other_company.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_all_branch_user_sees_all_branches_and_company_wide(api_client, test_setup):
    """
    All-branch user sees all branch digests plus company-wide digest.
    Can also filter by branch query param.
    """
    s = test_setup
    digest_date = datetime.date(2026, 11, 3)

    d_a1 = DailyDigest.objects.create(
        company=s["company_a"], branch=s["branch_a1"], digest_date=digest_date
    )
    d_a2 = DailyDigest.objects.create(
        company=s["company_a"], branch=s["branch_a2"], digest_date=digest_date
    )
    d_all = DailyDigest.objects.create(
        company=s["company_a"], branch=None, digest_date=digest_date
    )

    api_client.force_authenticate(user=s["u_all_branches"])

    # List all for date
    res = api_client.get(f"/api/v1/digest/?date={digest_date}")
    assert res.status_code == status.HTTP_200_OK
    ids = {item["id"] for item in res.json()}
    assert ids == {str(d_a1.id), str(d_a2.id), str(d_all.id)}

    # Filter by specific branch
    res_filter = api_client.get(f"/api/v1/digest/?date={digest_date}&branch={s['branch_a1'].code}")
    assert res_filter.status_code == status.HTTP_200_OK
    assert len(res_filter.json()) == 1
    assert res_filter.json()[0]["id"] == str(d_a1.id)

    # Can access company-wide detail
    res_detail = api_client.get(f"/api/v1/digest/{d_all.id}/")
    assert res_detail.status_code == status.HTTP_200_OK
    assert res_detail.json()["branch"] is None


@pytest.mark.django_db
def test_live_status_resolution_and_missing_read_only(api_client, test_setup):
    """
    Single digest detail includes live_status mapping for every exception_id in facts.
    Shows 'resolved' when resolved, 'open' when open, and 'missing' when unknown.
    Guarantees OperationException is read-only (count and updated_at unchanged).
    """
    s = test_setup
    digest_date = datetime.date(2026, 11, 3)

    ex_open = OperationExceptionFactory(company=s["company_a"], branch=s["branch_a1"], status=ExceptionStatus.OPEN)
    ex_to_resolve = OperationExceptionFactory(company=s["company_a"], branch=s["branch_a1"], status=ExceptionStatus.OPEN)
    missing_id = uuid.uuid4()

    facts = {
        "version": 1,
        "digest_date": "2026-11-03",
        "branch_id": str(s["branch_a1"].id),
        "old_pending": {
            "count": 1,
            "items": [{"exception_id": str(ex_open.id), "reason": "Late delivery"}],
        },
        "open_by_type": {
            "delay": {
                "count": 1,
                "items": [{"exception_id": str(ex_to_resolve.id), "reason": "Weather delay"}],
            }
        },
        "resolved": {
            "count": 1,
            "items": [{"exception_id": str(missing_id), "reason": "Purged item"}],
        },
    }

    digest = DailyDigest.objects.create(
        company=s["company_a"],
        branch=s["branch_a1"],
        digest_date=digest_date,
        facts=facts,
        text="Digest with exceptions",
    )

    # Resolve ex_to_resolve in database
    ex_to_resolve.status = ExceptionStatus.RESOLVED
    ex_to_resolve.save(update_fields=["status", "updated_at"])

    initial_count = OperationException.objects.count()
    ex_open.refresh_from_db()
    initial_updated_at = ex_open.updated_at

    api_client.force_authenticate(user=s["u_branch"])
    res = api_client.get(f"/api/v1/digest/{digest.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()

    assert "live_status" in data
    live_status = data["live_status"]

    assert live_status[str(ex_open.id)] == "open"
    assert live_status[str(ex_to_resolve.id)] == "resolved"
    assert live_status[str(missing_id)] == "missing"

    # Verify read-only guarantee: OperationException records were not mutated
    ex_open.refresh_from_db()
    assert OperationException.objects.count() == initial_count
    assert ex_open.updated_at == initial_updated_at


@pytest.mark.django_db
def test_email_fields_hidden_for_non_admin_and_visible_for_admin(api_client, test_setup):
    """email_status, email_error, email_recipient_count are visible only to settings-admin users."""
    s = test_setup
    digest_date = datetime.date(2026, 11, 3)

    digest = DailyDigest.objects.create(
        company=s["company_a"],
        branch=s["branch_a1"],
        digest_date=digest_date,
        email_status=DailyDigest.EmailStatus.SENT,
        email_error="None",
        email_recipient_count=3,
    )

    # 1. Non-admin branch user
    api_client.force_authenticate(user=s["u_branch"])
    res_list = api_client.get(f"/api/v1/digest/?date={digest_date}")
    assert res_list.status_code == status.HTTP_200_OK
    assert "email_status" not in res_list.json()[0]
    assert "email_error" not in res_list.json()[0]
    assert "email_recipient_count" not in res_list.json()[0]

    res_detail = api_client.get(f"/api/v1/digest/{digest.id}/")
    assert res_detail.status_code == status.HTTP_200_OK
    assert "email_status" not in res_detail.json()

    # 2. Settings admin user
    api_client.force_authenticate(user=s["u_admin"])
    res_admin_list = api_client.get(f"/api/v1/digest/?date={digest_date}&branch={s['branch_a1'].code}")
    assert res_admin_list.status_code == status.HTTP_200_OK
    item = res_admin_list.json()[0]
    assert item["email_status"] == DailyDigest.EmailStatus.SENT
    assert item["email_error"] == "None"
    assert item["email_recipient_count"] == 3

    res_admin_detail = api_client.get(f"/api/v1/digest/{digest.id}/")
    assert res_admin_detail.status_code == status.HTTP_200_OK
    assert res_admin_detail.json()["email_status"] == DailyDigest.EmailStatus.SENT


@pytest.mark.django_db
def test_available_dates_endpoint_scoping(api_client, test_setup):
    """GET /api/v1/digest/dates/ respects branch scoping and returns desc list."""
    s = test_setup

    DailyDigest.objects.create(
        company=s["company_a"], branch=s["branch_a1"], digest_date=datetime.date(2026, 11, 1)
    )
    DailyDigest.objects.create(
        company=s["company_a"], branch=s["branch_a2"], digest_date=datetime.date(2026, 11, 2)
    )
    DailyDigest.objects.create(
        company=s["company_a"], branch=None, digest_date=datetime.date(2026, 11, 3)
    )

    # Branch user sees only Branch A1's date
    api_client.force_authenticate(user=s["u_branch"])
    res = api_client.get("/api/v1/digest/dates/")
    assert res.status_code == status.HTTP_200_OK
    assert res.json() == ["2026-11-01"]

    # All-branches user sees all 3 dates in descending order
    api_client.force_authenticate(user=s["u_all_branches"])
    res_all = api_client.get("/api/v1/digest/dates/")
    assert res_all.status_code == status.HTTP_200_OK
    assert res_all.json() == ["2026-11-03", "2026-11-02", "2026-11-01"]


@pytest.mark.django_db
def test_settings_permissions_and_validation(api_client, test_setup):
    """Settings endpoints reject non-admin with 403, allow admin PATCH, and validate via clean()."""
    s = test_setup

    # 1. Non-admin gets 403
    api_client.force_authenticate(user=s["u_branch"])
    assert api_client.get("/api/v1/digest/settings/").status_code == status.HTTP_403_FORBIDDEN
    assert api_client.patch("/api/v1/digest/settings/", {"enabled": True}).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.get("/api/v1/digest/settings/options/").status_code == status.HTTP_403_FORBIDDEN

    # 2. Admin GET settings & options
    api_client.force_authenticate(user=s["u_admin"])
    res_options = api_client.get("/api/v1/digest/settings/options/")
    assert res_options.status_code == status.HTTP_200_OK
    assert "exception_types" in res_options.json()
    assert "roles" in res_options.json()

    res_get = api_client.get("/api/v1/digest/settings/")
    assert res_get.status_code == status.HTTP_200_OK
    assert "enabled" in res_get.json()
    assert "send_time" in res_get.json()

    # 3. Admin valid PATCH
    valid_payload = {
        "enabled": True,
        "send_time": "08:45",
        "email_enabled": True,
        "recipient_roles": ["super_admin"],
        "unavailable_feature_types": {"expense_missing_receipt": "Receipt upload not available yet"},
    }
    res_patch = api_client.patch("/api/v1/digest/settings/", valid_payload, format="json")
    assert res_patch.status_code == status.HTTP_200_OK
    assert res_patch.json()["enabled"] is True
    assert res_patch.json()["send_time"] == "08:45"
    assert res_patch.json()["recipient_roles"] == ["super_admin"]

    # 4. Admin invalid PATCH: invalid exception type -> 400
    invalid_type_payload = {
        "unavailable_feature_types": {"nonexistent_type_xyz": "Invalid Type"},
    }
    res_inv_type = api_client.patch("/api/v1/digest/settings/", invalid_type_payload, format="json")
    assert res_inv_type.status_code == status.HTTP_400_BAD_REQUEST
    assert "unavailable_feature_types" in res_inv_type.json()

    # 5. Admin invalid PATCH: nonexistent role -> 400
    invalid_role_payload = {
        "recipient_roles": ["ghost_role_1234"],
    }
    res_inv_role = api_client.patch("/api/v1/digest/settings/", invalid_role_payload, format="json")
    assert res_inv_role.status_code == status.HTTP_400_BAD_REQUEST
    assert "recipient_roles" in res_inv_role.json()

    # 6. Admin invalid PATCH: empty label -> 400
    empty_label_payload = {
        "unavailable_feature_types": {"missing_rate": "   "},
    }
    res_empty_label = api_client.patch("/api/v1/digest/settings/", empty_label_payload, format="json")
    assert res_empty_label.status_code == status.HTTP_400_BAD_REQUEST
    assert "unavailable_feature_types" in res_empty_label.json()


@pytest.mark.django_db
def test_detail_links_returns_source_record_references(api_client, test_setup):
    """Links returns correct job_id, trip_id, vehicle_id, and source_type/source_id, and top_vehicles has vehicle_id."""
    s = test_setup
    company = s["company_a"]
    branch = s["branch_a1"]

    veh = VehicleFactory(company=company, unit_no="VEH-LINK-01")
    job = JobFactory(company=company, branch=branch)
    trip = TripFactory(company=company, branch=branch, vehicle=veh)
    source_uuid = uuid.uuid4()

    exc = OperationExceptionFactory(
        company=company,
        branch=branch,
        vehicle=veh,
        job=job,
        trip=trip,
        source_entity_type="invoice",
        source_entity_id=source_uuid,
        status=ExceptionStatus.OPEN,
    )

    facts = {
        "summary": {"total": 1},
        "open_by_type": {
            "route_deviation": {
                "count": 1,
                "items": [{"exception_id": str(exc.id), "reason": "Deviation"}],
            }
        },
        "top_vehicles": [
            {"vehicle_code": "VEH-LINK-01", "count": 1}
        ],
    }

    digest = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 3),
        facts=facts,
        text="Digest with links",
    )

    api_client.force_authenticate(user=s["u_branch"])
    res = api_client.get(f"/api/v1/digest/{digest.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()

    assert "links" in data
    assert str(exc.id) in data["links"]
    link = data["links"][str(exc.id)]
    assert link["exception_id"] == str(exc.id)
    assert link["source_type"] == "invoice"
    assert link["source_id"] == str(source_uuid)
    assert link["job_id"] == str(job.id)
    assert link["trip_id"] == str(trip.id)
    assert link["vehicle_id"] == str(veh.id)

    # Check top_vehicles enrichment
    top_veh = data["facts"]["top_vehicles"]
    assert len(top_veh) == 1
    assert top_veh[0]["vehicle_code"] == "VEH-LINK-01"
    assert top_veh[0]["vehicle_id"] == str(veh.id)


@pytest.mark.django_db
def test_detail_backward_compatibility_empty_links(api_client, test_setup):
    """Facts without exception IDs or empty facts return empty links and no crash."""
    s = test_setup
    company = s["company_a"]
    branch = s["branch_a1"]

    facts = {
        "summary": {"total": 0},
        "old_pending": {"count": 0, "items": []},
        "open_by_type": {},
        "top_vehicles": [],
        "resolved": {"count": 0, "items": []},
    }

    digest = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 3),
        facts=facts,
        text="Digest without items",
    )

    api_client.force_authenticate(user=s["u_branch"])
    res = api_client.get(f"/api/v1/digest/{digest.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()
    assert data["links"] == {}
    assert data["live_status"] == {}


@pytest.mark.django_db
def test_detail_query_count_is_constant(api_client, test_setup):
    """Single query for exceptions, single query for vehicles regardless of item count (no N+1)."""
    from django.test.utils import CaptureQueriesContext
    from django.db import connection

    s = test_setup
    company = s["company_a"]
    branch = s["branch_a1"]

    # Create 5 exceptions and 3 vehicles
    vehs = [VehicleFactory(company=company, unit_no=f"VEH-N1-{i}") for i in range(3)]
    excs = [
        OperationExceptionFactory(company=company, branch=branch, vehicle=vehs[i % 3])
        for i in range(5)
    ]

    facts_5 = {
        "open_by_type": {
            "type_a": {
                "count": 5,
                "items": [{"exception_id": str(e.id)} for e in excs],
            }
        },
        "top_vehicles": [
            {"vehicle_code": v.unit_no, "count": 1} for v in vehs
        ],
    }

    digest_5 = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 3),
        facts=facts_5,
        text="Digest 5",
    )

    facts_1 = {
        "open_by_type": {
            "type_a": {
                "count": 1,
                "items": [{"exception_id": str(excs[0].id)}],
            }
        },
        "top_vehicles": [
            {"vehicle_code": vehs[0].unit_no, "count": 1}
        ],
    }
    digest_1 = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 2),
        facts=facts_1,
        text="Digest 1",
    )

    api_client.force_authenticate(user=s["u_branch"])

    with CaptureQueriesContext(connection) as ctx_5:
        res_5 = api_client.get(f"/api/v1/digest/{digest_5.id}/")
        assert res_5.status_code == status.HTTP_200_OK

    with CaptureQueriesContext(connection) as ctx_1:
        res_1 = api_client.get(f"/api/v1/digest/{digest_1.id}/")
        assert res_1.status_code == status.HTTP_200_OK

    # Query counts must be identical between 5 items and 1 item (proving O(1) query complexity)
    assert len(ctx_5.captured_queries) == len(ctx_1.captured_queries)


@pytest.mark.django_db
def test_detail_cross_company_records_never_linked(api_client, test_setup):
    """Cross-company exception records and vehicles are never linked or revealed."""
    s = test_setup
    company_a = s["company_a"]
    company_b = s["company_b"]
    branch_a = s["branch_a1"]
    branch_b = s["branch_b"]

    veh_b = VehicleFactory(company=company_b, unit_no="VEH-COMPANY-B")
    exc_b = OperationExceptionFactory(company=company_b, branch=branch_b, vehicle=veh_b)

    # Inject company B's exception ID and vehicle code into company A's digest facts
    facts = {
        "open_by_type": {
            "type_x": {
                "count": 1,
                "items": [{"exception_id": str(exc_b.id), "reason": "Comp B Exc"}],
            }
        },
        "top_vehicles": [
            {"vehicle_code": "VEH-COMPANY-B", "count": 5, "vehicle_id": str(veh_b.id)}
        ],
    }

    digest_a = DailyDigest.objects.create(
        company=company_a,
        branch=branch_a,
        digest_date=datetime.date(2026, 11, 3),
        facts=facts,
        text="Digest A with foreign facts",
    )

    api_client.force_authenticate(user=s["u_branch"])
    res = api_client.get(f"/api/v1/digest/{digest_a.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()

    # Company B exception must NOT be linked
    assert str(exc_b.id) not in data["links"]
    assert data["live_status"][str(exc_b.id)] == "missing"

    # Company B vehicle must have vehicle_id resolved to None
    top_veh = data["facts"]["top_vehicles"]
    assert len(top_veh) == 1
    assert top_veh[0]["vehicle_id"] is None


@pytest.mark.django_db
def test_detail_endpoint_resolves_real_document_number_and_source_label_for_old_digest(api_client, test_setup):
    """Old digest with fallback ref shows correct display_ref and source_label in detail API live."""
    s = test_setup
    company = s["company_a"]
    branch = s["branch_a1"]

    fuel_txn = FuelTransactionFactory(company=company, branch=branch)
    exc = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.FUEL_ANOMALY,
        source_entity_type="fuel",
        source_entity_id=fuel_txn.id,
        trip=None,
        job=None,
        vehicle=None,
        status=ExceptionStatus.OPEN,
    )

    # Saved fact from older version has old fallback ref and no source_label
    old_facts = {
        "summary": {"total": 1},
        "open_by_type": {
            "fuel_anomaly": {
                "count": 1,
                "items": [
                    {
                        "exception_id": str(exc.id),
                        "ref": f"FUEL-{str(fuel_txn.id)[:8]}",
                        "reason": "Fuel anomaly flagged",
                    }
                ],
            }
        },
        "top_vehicles": [],
    }

    digest = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 3),
        facts=old_facts,
        text="Old digest",
    )

    api_client.force_authenticate(user=s["u_branch"])
    res = api_client.get(f"/api/v1/digest/{digest.id}/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()

    assert "links" in data
    assert str(exc.id) in data["links"]
    link = data["links"][str(exc.id)]
    assert link["display_ref"] == fuel_txn.fuel_no
    assert link["source_label"] == "Fuel Transaction"


@pytest.mark.django_db
def test_detail_query_count_does_not_grow_with_source_documents(api_client, test_setup):
    """Query count does not grow with number of source entity items (batched resolution, no N+1)."""
    from django.test.utils import CaptureQueriesContext
    from django.db import connection

    s = test_setup
    company = s["company_a"]
    branch = s["branch_a1"]

    # Create 5 fuel transactions and 5 exceptions
    fuel_txns = [FuelTransactionFactory(company=company, branch=branch) for _ in range(5)]
    excs_5 = [
        OperationExceptionFactory(
            company=company,
            branch=branch,
            source_entity_type="fuel",
            source_entity_id=ft.id,
            trip=None,
            job=None,
            vehicle=None,
            status=ExceptionStatus.OPEN,
        )
        for ft in fuel_txns
    ]

    facts_5 = {
        "open_by_type": {
            "fuel_anomaly": {
                "count": 5,
                "items": [{"exception_id": str(e.id)} for e in excs_5],
            }
        },
        "top_vehicles": [],
    }
    digest_5 = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 3),
        facts=facts_5,
        text="Digest 5 fuel items",
    )

    facts_1 = {
        "open_by_type": {
            "fuel_anomaly": {
                "count": 1,
                "items": [{"exception_id": str(excs_5[0].id)}],
            }
        },
        "top_vehicles": [],
    }
    digest_1 = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date=datetime.date(2026, 11, 2),
        facts=facts_1,
        text="Digest 1 fuel item",
    )

    api_client.force_authenticate(user=s["u_branch"])

    with CaptureQueriesContext(connection) as ctx_5:
        res_5 = api_client.get(f"/api/v1/digest/{digest_5.id}/")
        assert res_5.status_code == status.HTTP_200_OK

    with CaptureQueriesContext(connection) as ctx_1:
        res_1 = api_client.get(f"/api/v1/digest/{digest_1.id}/")
        assert res_1.status_code == status.HTTP_200_OK

    # Query counts must be identical between 5 items and 1 item (proving O(1) query complexity for source resolution)
    assert len(ctx_5.captured_queries) == len(ctx_1.captured_queries)


