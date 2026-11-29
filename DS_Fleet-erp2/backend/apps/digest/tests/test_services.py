import datetime
from zoneinfo import ZoneInfo
import pytest
from apps.costs.tests.factories import ExpenseFactory, FuelTransactionFactory
from apps.operations.models import ExceptionStatus, ExceptionType, OperationException
from apps.operations.tests.factories import JobFactory, OperationExceptionFactory, TripFactory
from apps.platform.tests.factories import BranchFactory, CompanyFactory
from apps.digest.constants import MAX_ITEMS, OLD_PENDING_DAYS
from apps.digest.models import DigestSettings
from apps.digest.services import build_digest_facts, render_digest_text


@pytest.mark.django_db
def test_empty_day_zero_summary_and_check_mark():
    """Empty day produces zero summary and 'No exceptions yesterday ✅' text."""
    company = CompanyFactory()
    digest_date = datetime.date(2026, 11, 3)

    facts = build_digest_facts(company, None, digest_date)

    assert facts["version"] == 1
    assert facts["digest_date"] == "2026-11-03"
    assert facts["branch_id"] is None
    assert facts["summary"] == {"raised": 0, "resolved": 0, "open": 0, "old_pending": 0}
    assert facts["old_pending"]["count"] == 0
    assert facts["old_pending"]["items"] == []
    assert facts["open_by_type"] == {}
    assert facts["top_vehicles"] == []
    assert facts["resolved"]["count"] == 0
    assert facts["resolved"]["items"] == []

    text = render_digest_text(facts)
    assert text == "No exceptions yesterday ✅"


@pytest.mark.django_db
def test_resolved_exceptions_counted_in_summary_not_in_open():
    """Resolved exceptions in the window appear in summary.resolved and facts.resolved, not in open lists."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest_date = datetime.date(2026, 11, 3)
    tz = ZoneInfo("Asia/Karachi")

    # Time within 2026-11-03 in Asia/Karachi (05:00 UTC = 10:00 PKT)
    window_time = datetime.datetime(2026, 11, 3, 5, 0, 0, tzinfo=datetime.timezone.utc)

    # 1 open exception in window
    ex_open = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.DELAY,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_open.id).update(created_at=window_time)

    # 1 resolved exception in window
    ex_resolved = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.KM_MISMATCH,
        status=ExceptionStatus.RESOLVED,
        resolution_note="KM verified with logbook",
    )
    OperationException.objects.filter(id=ex_resolved.id).update(created_at=window_time)

    facts = build_digest_facts(company, branch, digest_date)

    assert facts["summary"]["raised"] == 2
    assert facts["summary"]["open"] == 1
    assert facts["summary"]["resolved"] == 1
    assert facts["summary"]["old_pending"] == 0

    # open_by_type should only contain DELAY, not KM_MISMATCH
    assert "delay" in facts["open_by_type"]
    assert "km_mismatch" not in facts["open_by_type"]
    assert facts["open_by_type"]["delay"]["count"] == 1

    # resolved should contain the resolved exception
    assert facts["resolved"]["count"] == 1
    assert len(facts["resolved"]["items"]) == 1
    assert facts["resolved"]["items"][0]["exception_id"] == str(ex_resolved.id)
    assert "KM verified with logbook" in facts["resolved"]["items"][0]["reason"]


@pytest.mark.django_db
def test_old_pending_appears_oldest_first_and_resolved_old_excluded():
    """Exceptions open and created > 3 days ago appear in old_pending (oldest first). Resolved old ones do not."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest_date = datetime.date(2026, 11, 3)

    # Cutoff for 2026-11-03 Asia/Karachi is 2026-10-31 00:00 Asia/Karachi
    # Exception 5 days old (2026-10-29) - open
    ex_old1 = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.DELAY,
        status=ExceptionStatus.OPEN,
    )
    dt1 = datetime.datetime(2026, 10, 29, 6, 0, 0, tzinfo=datetime.timezone.utc)
    OperationException.objects.filter(id=ex_old1.id).update(created_at=dt1)

    # Exception 4 days old (2026-10-30) - open
    ex_old2 = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.MISSING_RATE,
        status=ExceptionStatus.OPEN,
    )
    dt2 = datetime.datetime(2026, 10, 30, 6, 0, 0, tzinfo=datetime.timezone.utc)
    OperationException.objects.filter(id=ex_old2.id).update(created_at=dt2)

    # Exception 5 days old (2026-10-29) - RESOLVED (should NOT appear in old_pending)
    ex_old_resolved = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.ROUTE_DEVIATION,
        status=ExceptionStatus.RESOLVED,
    )
    OperationException.objects.filter(id=ex_old_resolved.id).update(created_at=dt1)

    facts = build_digest_facts(company, branch, digest_date)

    assert facts["summary"]["raised"] == 0
    assert facts["summary"]["old_pending"] == 2
    assert facts["old_pending"]["count"] == 2

    items = facts["old_pending"]["items"]
    assert len(items) == 2
    # Oldest first: ex_old1 (Oct 29) then ex_old2 (Oct 30)
    assert items[0]["exception_id"] == str(ex_old1.id)
    assert items[1]["exception_id"] == str(ex_old2.id)
    assert items[0]["age_days"] >= 5
    assert items[1]["age_days"] >= 4

    text = render_digest_text(facts)
    assert "⚠️ Old Pending Exceptions (2):" in text
    assert str(ex_old1.id)[:8] in text or items[0]["ref"] in text


@pytest.mark.django_db
def test_company_isolation_and_branch_filter():
    """Exceptions from another company never appear, and branch filter isolates branches."""
    company_a = CompanyFactory()
    company_b = CompanyFactory()
    branch_a1 = BranchFactory(company=company_a)
    branch_a2 = BranchFactory(company=company_a)
    branch_b = BranchFactory(company=company_b)

    digest_date = datetime.date(2026, 11, 3)
    window_time = datetime.datetime(2026, 11, 3, 6, 0, 0, tzinfo=datetime.timezone.utc)

    # Exception in Co A, Branch 1
    ex_a1 = OperationExceptionFactory(company=company_a, branch=branch_a1, status=ExceptionStatus.OPEN)
    OperationException.objects.filter(id=ex_a1.id).update(created_at=window_time)

    # Exception in Co A, Branch 2
    ex_a2 = OperationExceptionFactory(company=company_a, branch=branch_a2, status=ExceptionStatus.OPEN)
    OperationException.objects.filter(id=ex_a2.id).update(created_at=window_time)

    # Exception in Co B
    ex_b = OperationExceptionFactory(company=company_b, branch=branch_b, status=ExceptionStatus.OPEN)
    OperationException.objects.filter(id=ex_b.id).update(created_at=window_time)

    # Branch A1 facts
    facts_a1 = build_digest_facts(company_a, branch_a1, digest_date)
    assert facts_a1["summary"]["raised"] == 1
    assert facts_a1["branch_id"] == str(branch_a1.id)

    # Company-wide facts for Co A includes both branches, but not Co B
    facts_a_all = build_digest_facts(company_a, None, digest_date)
    assert facts_a_all["summary"]["raised"] == 2
    assert facts_a_all["branch_id"] is None

    # Company B facts
    facts_b = build_digest_facts(company_b, None, digest_date)
    assert facts_b["summary"]["raised"] == 1


@pytest.mark.django_db
def test_items_contain_exception_id_and_caps_respected():
    """Items always contain exception_id. Item lists are capped at MAX_ITEMS while count is true total."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest_date = datetime.date(2026, 11, 3)
    window_time = datetime.datetime(2026, 11, 3, 6, 0, 0, tzinfo=datetime.timezone.utc)

    # Create 55 open exceptions of type DELAY
    created_ids = []
    for _ in range(55):
        ex = OperationExceptionFactory(
            company=company,
            branch=branch,
            exception_type=ExceptionType.DELAY,
            status=ExceptionStatus.OPEN,
        )
        created_ids.append(ex.id)

    OperationException.objects.filter(id__in=created_ids).update(created_at=window_time)

    facts = build_digest_facts(company, branch, digest_date)

    assert facts["summary"]["raised"] == 55
    assert facts["open_by_type"]["delay"]["count"] == 55
    # Capped at MAX_ITEMS (50)
    items = facts["open_by_type"]["delay"]["items"]
    assert len(items) == MAX_ITEMS

    # Check all items have required fields
    for item in items:
        assert "exception_id" in item
        assert item["exception_id"] in [str(i) for i in created_ids]
        assert "type" in item
        assert "ref" in item
        assert "reason" in item
        assert "created_at" in item
        assert "age_days" in item


@pytest.mark.django_db
def test_readonly_guarantee_operation_exception_unchanged():
    """OperationException records are strictly read-only: count and updated_at remain identical."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest_date = datetime.date(2026, 11, 3)
    window_time = datetime.datetime(2026, 11, 3, 6, 0, 0, tzinfo=datetime.timezone.utc)

    ex = OperationExceptionFactory(company=company, branch=branch, status=ExceptionStatus.OPEN)
    OperationException.objects.filter(id=ex.id).update(created_at=window_time)
    ex.refresh_from_db()

    initial_count = OperationException.objects.count()
    initial_updated_at = ex.updated_at

    # Call build_digest_facts multiple times
    build_digest_facts(company, branch, digest_date)
    build_digest_facts(company, None, digest_date)

    ex.refresh_from_db()
    assert OperationException.objects.count() == initial_count
    assert ex.updated_at == initial_updated_at



@pytest.mark.django_db
def test_unavailable_types_excluded_from_main_sections():
    """Unavailable feature types are excluded from summary, old_pending, open_by_type, top_vehicles, and resolved."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest_date = datetime.date(2026, 11, 3)

    DigestSettings.objects.create(
        company=company,
        unavailable_feature_types={"expense_missing_receipt": "Receipt upload not available yet"},
    )

    # 1 normal open exception in window
    window_time = datetime.datetime(2026, 11, 3, 6, 0, 0, tzinfo=datetime.timezone.utc)
    ex_normal = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.DELAY,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_normal.id).update(created_at=window_time)

    # 1 unavailable feature exception in window
    ex_unavail = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.EXPENSE_MISSING_RECEIPT,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_unavail.id).update(created_at=window_time)

    # 1 old unavailable feature exception (>3 days ago)
    old_time = datetime.datetime(2026, 10, 25, 6, 0, 0, tzinfo=datetime.timezone.utc)
    ex_old_unavail = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.EXPENSE_MISSING_RECEIPT,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_old_unavail.id).update(created_at=old_time)

    facts = build_digest_facts(company, branch, digest_date)

    # Summary: only the normal exception is counted as raised
    assert facts["summary"]["raised"] == 1
    assert facts["summary"]["open"] == 1
    assert facts["summary"]["old_pending"] == 0

    # open_by_type contains only DELAY
    assert "delay" in facts["open_by_type"]
    assert "expense_missing_receipt" not in facts["open_by_type"]

    # unavailable_features contains exactly 1 new yesterday (the old one is NOT counted)
    assert len(facts["unavailable_features"]) == 1
    entry = facts["unavailable_features"][0]
    assert entry["type"] == "expense_missing_receipt"
    assert entry["label"] == "Receipt upload not available yet"
    assert entry["new_count"] == 1

    text = render_digest_text(facts)
    assert "ℹ️ Expense Missing Receipt: 1 new yesterday (Receipt upload not available yet)" in text


@pytest.mark.django_db
def test_unavailable_features_zero_omitted_and_empty_day_check_ignores():
    """When new_count is 0, entry is omitted. When only unavailable exceptions exist yesterday, 'No exceptions yesterday' still appears with info line."""
    company = CompanyFactory()
    digest_date = datetime.date(2026, 11, 3)

    DigestSettings.objects.create(
        company=company,
        unavailable_feature_types={"expense_missing_receipt": "Receipt upload not available yet"},
    )

    # Only 1 unavailable exception created yesterday, zero operational exceptions
    window_time = datetime.datetime(2026, 11, 3, 6, 0, 0, tzinfo=datetime.timezone.utc)
    ex = OperationExceptionFactory(
        company=company,
        exception_type=ExceptionType.EXPENSE_MISSING_RECEIPT,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex.id).update(created_at=window_time)

    facts = build_digest_facts(company, None, digest_date)

    # Operational summary is 0
    assert facts["summary"]["raised"] == 0
    assert facts["summary"]["old_pending"] == 0
    assert len(facts["unavailable_features"]) == 1

    text = render_digest_text(facts)
    # Check that "No exceptions yesterday ✅" appears and info line is appended
    assert "No exceptions yesterday ✅" in text
    assert "ℹ️ Expense Missing Receipt: 1 new yesterday (Receipt upload not available yet)" in text


@pytest.mark.django_db
def test_changing_settings_changes_facts_without_code_change():
    """Dynamically adding a type to unavailable_feature_types changes facts immediately without code changes."""
    company = CompanyFactory()
    digest_date = datetime.date(2026, 11, 3)
    window_time = datetime.datetime(2026, 11, 3, 6, 0, 0, tzinfo=datetime.timezone.utc)

    settings = DigestSettings.objects.create(
        company=company,
        unavailable_feature_types={},
    )

    ex = OperationExceptionFactory(
        company=company,
        exception_type=ExceptionType.EXPENSE_MISSING_RECEIPT,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex.id).update(created_at=window_time)

    # Initially empty unavailable_feature_types -> missing receipt IS in operational summary
    facts1 = build_digest_facts(company, None, digest_date)
    assert facts1["summary"]["raised"] == 1
    assert "expense_missing_receipt" in facts1["open_by_type"]
    assert facts1["unavailable_features"] == []

    # Update settings to exclude it
    settings.unavailable_feature_types = {"expense_missing_receipt": "Custom feature note"}
    settings.save()

    facts2 = build_digest_facts(company, None, digest_date)
    assert facts2["summary"]["raised"] == 0
    assert "expense_missing_receipt" not in facts2["open_by_type"]
    assert len(facts2["unavailable_features"]) == 1
    assert facts2["unavailable_features"][0]["label"] == "Custom feature note"


@pytest.mark.django_db
def test_build_digest_facts_real_document_numbers():
    """Fuel and expense exceptions get real document numbers and source labels in facts; jobs/trips unchanged."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest_date = datetime.date(2026, 11, 3)
    window_time = datetime.datetime(2026, 11, 3, 5, 0, 0, tzinfo=datetime.timezone.utc)

    # 1. Fuel transaction exception
    fuel_txn = FuelTransactionFactory(company=company, branch=branch)
    ex_fuel = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.FUEL_ANOMALY,
        source_entity_type="fuel",
        source_entity_id=fuel_txn.id,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_fuel.id).update(created_at=window_time)

    # 2. Expense exception
    exp = ExpenseFactory(company=company, branch=branch)
    ex_exp = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.EXPENSE_ABOVE_LIMIT,
        source_entity_type="expense",
        source_entity_id=exp.id,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_exp.id).update(created_at=window_time)

    # 3. Job exception (no source entity)
    job = JobFactory(company=company, branch=branch)
    ex_job = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.DELAY,
        job=job,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_job.id).update(created_at=window_time)

    # 4. Trip exception (no source entity)
    trip = TripFactory(company=company, branch=branch)
    ex_trip = OperationExceptionFactory(
        company=company,
        branch=branch,
        exception_type=ExceptionType.ROUTE_DEVIATION,
        trip=trip,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex_trip.id).update(created_at=window_time)

    facts = build_digest_facts(company, branch, digest_date)

    items_by_id = {}
    for t_data in facts["open_by_type"].values():
        for item in t_data["items"]:
            items_by_id[item["exception_id"]] = item

    # Fuel item: real document number (e.g. DXB-FUEL-0001) and Fuel Transaction label
    fuel_item = items_by_id[str(ex_fuel.id)]
    assert fuel_item["ref"] == fuel_txn.fuel_no
    assert fuel_item["source_label"] == "Fuel Transaction"

    # Expense item: real document number (e.g. DXB-EXP-0001) and Expense label
    exp_item = items_by_id[str(ex_exp.id)]
    assert exp_item["ref"] == exp.expense_no
    assert exp_item["source_label"] == "Expense"

    # Job item: job_no and Job label
    job_item = items_by_id[str(ex_job.id)]
    assert job_item["ref"] == job.job_no
    assert job_item["source_label"] == "Job"

    # Trip item: trip_no and Trip label
    trip_item = items_by_id[str(ex_trip.id)]
    assert trip_item["ref"] == trip.trip_no
    assert trip_item["source_label"] == "Trip"


@pytest.mark.django_db
def test_cross_company_source_documents_never_used():
    """Exceptions referencing another company's source document fall back to ID prefix, never revealing foreign data."""
    company_a = CompanyFactory()
    company_b = CompanyFactory()
    branch_a = BranchFactory(company=company_a)
    branch_b = BranchFactory(company=company_b)
    digest_date = datetime.date(2026, 11, 3)
    window_time = datetime.datetime(2026, 11, 3, 5, 0, 0, tzinfo=datetime.timezone.utc)

    # Foreign fuel transaction in Company B
    fuel_txn_b = FuelTransactionFactory(company=company_b, branch=branch_b)

    # Company A exception referencing Company B's fuel transaction (no trip/job)
    ex = OperationExceptionFactory(
        company=company_a,
        branch=branch_a,
        exception_type=ExceptionType.FUEL_ANOMALY,
        source_entity_type="fuel",
        source_entity_id=fuel_txn_b.id,
        trip=None,
        status=ExceptionStatus.OPEN,
    )
    OperationException.objects.filter(id=ex.id).update(created_at=window_time)

    facts = build_digest_facts(company_a, branch_a, digest_date)
    item = facts["open_by_type"]["fuel_anomaly"]["items"][0]

    # Must NOT have Company B's fuel_no; falls back to FUEL-<prefix>
    assert item["ref"] != fuel_txn_b.fuel_no
    assert item["ref"] == f"FUEL-{str(fuel_txn_b.id)[:8]}"

