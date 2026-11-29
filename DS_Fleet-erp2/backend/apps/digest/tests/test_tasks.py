import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo
import pytest
from django.contrib import admin
from django.db import IntegrityError
from apps.platform.tests.factories import BranchFactory, CompanyFactory
from apps.digest.models import DailyDigest, DigestSettings
from apps.digest.tasks import digest_tick


@pytest.mark.django_db
def test_flag_off_nothing_created(monkeypatch):
    """When DIGEST_ENABLED is false/missing, digest_tick returns immediately and creates nothing."""
    monkeypatch.setenv("DIGEST_ENABLED", "false")
    company = CompanyFactory()
    DigestSettings.objects.create(
        company=company,
        enabled=True,
        send_time=datetime.time(6, 0),
    )

    res = digest_tick()

    assert res == {"skipped": "DIGEST_ENABLED is false"}
    assert DailyDigest.objects.count() == 0


@pytest.mark.django_db
def test_settings_disabled_nothing_created(monkeypatch):
    """When DigestSettings.enabled is False, nothing is created."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company = CompanyFactory()
    DigestSettings.objects.create(
        company=company,
        enabled=False,
        send_time=datetime.time(6, 0),
    )

    res = digest_tick()

    assert res["processed"] == 0
    assert res["created"] == 0
    assert DailyDigest.objects.count() == 0


@pytest.mark.django_db
def test_before_send_time_nothing_created(monkeypatch):
    """Before send_time in the company's timezone, nothing is created."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company = CompanyFactory()
    DigestSettings.objects.create(
        company=company,
        enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    # 02:00 UTC = 07:00 Asia/Karachi (before 07:30)
    fake_now = datetime.datetime(2026, 11, 4, 2, 0, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        res = digest_tick()

    assert res["processed"] == 1
    assert res["created"] == 0
    assert res["skipped"] == 1
    assert DailyDigest.objects.count() == 0


@pytest.mark.django_db
def test_at_or_after_send_time_creates_company_and_branch_records(monkeypatch):
    """At/after send_time, creates DailyDigest for company-wide (branch=None) and each active branch."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company = CompanyFactory()
    branch1 = BranchFactory(company=company, status="active")
    branch2 = BranchFactory(company=company, status="active")
    inactive_branch = BranchFactory(company=company, status="inactive")

    DigestSettings.objects.create(
        company=company,
        enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    # 02:35 UTC = 07:35 Asia/Karachi (after 07:30) on 2026-11-04
    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        res = digest_tick()

    assert res["processed"] == 1
    # 1 company-wide + 2 active branches = 3 created
    assert res["created"] == 3
    assert DailyDigest.objects.count() == 3

    yesterday = datetime.date(2026, 11, 3)

    # Company-wide record
    cw_digest = DailyDigest.objects.get(company=company, branch__isnull=True)
    assert cw_digest.digest_date == yesterday
    assert cw_digest.status == DailyDigest.Status.GENERATED
    assert cw_digest.facts["version"] == 1
    assert cw_digest.facts["branch_id"] is None
    assert cw_digest.text != ""

    # Branch 1 record
    b1_digest = DailyDigest.objects.get(company=company, branch=branch1)
    assert b1_digest.digest_date == yesterday
    assert b1_digest.facts["branch_id"] == str(branch1.id)

    # Branch 2 record
    b2_digest = DailyDigest.objects.get(company=company, branch=branch2)
    assert b2_digest.digest_date == yesterday
    assert b2_digest.facts["branch_id"] == str(branch2.id)

    # Inactive branch should not have a record
    assert not DailyDigest.objects.filter(company=company, branch=inactive_branch).exists()


@pytest.mark.django_db
def test_running_tick_twice_no_duplicates(monkeypatch):
    """Running digest_tick multiple times does not create duplicates across branches or company."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company = CompanyFactory()
    BranchFactory(company=company, status="active")

    DigestSettings.objects.create(
        company=company,
        enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    # First tick at 07:35
    fake_now_1 = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now_1):
        res1 = digest_tick()

    # 1 company-wide + 1 branch = 2 created
    assert res1["created"] == 2
    assert DailyDigest.objects.count() == 2

    # Second tick 15 minutes later at 07:50
    fake_now_2 = datetime.datetime(2026, 11, 4, 2, 50, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now_2):
        res2 = digest_tick()

    assert res2["created"] == 0
    assert res2["skipped"] == 2
    assert DailyDigest.objects.count() == 2


@pytest.mark.django_db
def test_unique_constraint_prevents_duplicate():
    """DB unique constraint on (company, branch, digest_date) prevents duplicate insertion."""
    company = CompanyFactory()
    digest_date = datetime.date(2026, 11, 3)

    DailyDigest.objects.create(
        company=company,
        branch=None,
        digest_date=digest_date,
        facts={"skeleton": True},
        text="First",
        status=DailyDigest.Status.GENERATED,
    )

    with pytest.raises(IntegrityError):
        DailyDigest.objects.create(
            company=company,
            branch=None,
            digest_date=digest_date,
            facts={"skeleton": True},
            text="Second",
            status=DailyDigest.Status.GENERATED,
        )


@pytest.mark.django_db
def test_one_company_failing_does_not_stop_another(monkeypatch):
    """If one company fails during processing, it logs failure and continues with other companies."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company_fail = CompanyFactory(code="FAIL_CO")
    company_ok = CompanyFactory(code="OK_CO")

    DigestSettings.objects.create(
        company=company_fail,
        enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )
    DigestSettings.objects.create(
        company=company_ok,
        enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)

    orig_create = DailyDigest.objects.create

    def mocked_create(**kwargs):
        if kwargs.get("company") == company_fail and kwargs.get("status") == DailyDigest.Status.GENERATED:
            raise RuntimeError("Simulated failure for FAIL_CO")
        return orig_create(**kwargs)

    with patch("django.utils.timezone.now", return_value=fake_now):
        with patch.object(DailyDigest.objects, "create", side_effect=mocked_create):
            res = digest_tick()

    assert res["processed"] == 2
    assert res["failed"] >= 1
    assert res["created"] >= 1

    # company_fail should have a failed record
    fail_digest = DailyDigest.objects.filter(company=company_fail).first()
    assert fail_digest is not None
    assert fail_digest.status == DailyDigest.Status.FAILED
    assert "Simulated failure for FAIL_CO" in fail_digest.error

    # company_ok should have a generated record
    ok_digest = DailyDigest.objects.filter(company=company_ok).first()
    assert ok_digest is not None
    assert ok_digest.status == DailyDigest.Status.GENERATED


@pytest.mark.django_db
def test_branch_failure_does_not_stop_other_branches(monkeypatch):
    """If one branch fails, it saves status=failed and continues with other branches in the same company."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company = CompanyFactory()
    branch_fail = BranchFactory(company=company, status="active", code="BR_FAIL")
    branch_ok = BranchFactory(company=company, status="active", code="BR_OK")

    DigestSettings.objects.create(
        company=company,
        enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    orig_create = DailyDigest.objects.create

    def mocked_create(**kwargs):
        if kwargs.get("branch") == branch_fail and kwargs.get("status") == DailyDigest.Status.GENERATED:
            raise RuntimeError("Simulated error for BR_FAIL")
        return orig_create(**kwargs)

    with patch("django.utils.timezone.now", return_value=fake_now):
        with patch.object(DailyDigest.objects, "create", side_effect=mocked_create):
            res = digest_tick()

    assert res["failed"] == 1
    assert res["created"] == 2  # Company-wide + BR_OK

    fail_record = DailyDigest.objects.get(company=company, branch=branch_fail)
    assert fail_record.status == DailyDigest.Status.FAILED
    assert "Simulated error for BR_FAIL" in fail_record.error

    ok_record = DailyDigest.objects.get(company=company, branch=branch_ok)
    assert ok_record.status == DailyDigest.Status.GENERATED


def test_admin_registration():
    """Verify models are registered with Django admin and DigestSettings has editable fields."""
    assert admin.site.is_registered(DigestSettings)
    assert admin.site.is_registered(DailyDigest)

    settings_admin = admin.site._registry[DigestSettings]
    assert "enabled" in settings_admin.list_editable
    assert "send_time" in settings_admin.list_editable


@pytest.mark.django_db
def test_email_enabled_false_no_email_sent(monkeypatch):
    """When DigestSettings.email_enabled is False, branch DailyDigest email_status remains not_sent, company-wide is skipped."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    DigestSettings.objects.create(
        company=company,
        enabled=True,
        email_enabled=False,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        digest_tick()

    # Company-wide is skipped by policy
    digest_all = DailyDigest.objects.get(company=company, branch__isnull=True)
    assert digest_all.email_status == DailyDigest.EmailStatus.SKIPPED
    assert digest_all.email_error == "Company-wide digest is not emailed"

    # Branch digest remains not_sent because email_enabled is False
    digest_branch = DailyDigest.objects.get(company=company, branch=branch)
    assert digest_branch.email_status == DailyDigest.EmailStatus.NOT_SENT
    assert digest_branch.emailed_at is None
    assert digest_branch.email_recipient_count == 0


@pytest.mark.django_db
def test_email_not_configured_marks_skipped(monkeypatch):
    """When email_enabled is True but EMAIL_HOST/DEFAULT_FROM_EMAIL is missing, branch email_status is skipped with error."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    monkeypatch.delenv("EMAIL_HOST", raising=False)
    monkeypatch.delenv("DEFAULT_FROM_EMAIL", raising=False)

    company = CompanyFactory()
    branch = BranchFactory(company=company)
    DigestSettings.objects.create(
        company=company,
        enabled=True,
        email_enabled=True,
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        digest_tick()

    digest_all = DailyDigest.objects.get(company=company, branch__isnull=True)
    assert digest_all.email_status == DailyDigest.EmailStatus.SKIPPED
    assert digest_all.email_error == "Company-wide digest is not emailed"

    digest_branch = DailyDigest.objects.get(company=company, branch=branch)
    assert digest_branch.email_status == DailyDigest.EmailStatus.SKIPPED
    assert "not configured" in digest_branch.email_error.lower()


@pytest.mark.django_db
def test_email_configured_but_no_recipients_marks_skipped(monkeypatch):
    """When email is configured but no users match recipient_roles for the branch, email_status is skipped with error."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    monkeypatch.setenv("DEFAULT_FROM_EMAIL", "noreply@example.com")

    company = CompanyFactory()
    branch = BranchFactory(company=company)
    DigestSettings.objects.create(
        company=company,
        enabled=True,
        email_enabled=True,
        recipient_roles=["branch_manager"],  # No users have this role
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        digest_tick()

    digest_branch = DailyDigest.objects.get(company=company, branch=branch)
    assert digest_branch.email_status == DailyDigest.EmailStatus.SKIPPED
    assert "no eligible recipients" in digest_branch.email_error.lower()


@pytest.mark.django_db
def test_email_success_and_sent_once_only(monkeypatch):
    """When email is sent successfully for a branch, marks sent with recipient count. Second tick does not resend."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    monkeypatch.setenv("DEFAULT_FROM_EMAIL", "noreply@example.com")

    company = CompanyFactory()
    branch = BranchFactory(company=company)
    from apps.platform.models import Role, UserRoleAssignment
    from apps.platform.tests.factories import UserFactory
    role_mgr = Role.objects.create(code="hq_manager", name="HQ Manager")
    u = UserFactory(email="hq_mgr@example.com", status="active")
    # All branches user (branch=None) receives email for this branch
    UserRoleAssignment.objects.create(user=u, company=company, branch=None, role=role_mgr, valid_from=datetime.date(2026, 11, 1))

    DigestSettings.objects.create(
        company=company,
        enabled=True,
        email_enabled=True,
        recipient_roles=["hq_manager"],
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        res = digest_tick()

    assert res["created"] == 2  # Company-wide + 1 Branch
    digest_all = DailyDigest.objects.get(company=company, branch__isnull=True)
    assert digest_all.email_status == DailyDigest.EmailStatus.SKIPPED
    assert digest_all.email_error == "Company-wide digest is not emailed"

    digest_branch = DailyDigest.objects.get(company=company, branch=branch)
    assert digest_branch.email_status == DailyDigest.EmailStatus.SENT
    assert digest_branch.email_recipient_count == 1
    assert digest_branch.emailed_at is not None
    assert digest_branch.email_error == ""

    # Second tick runs later the same day -> does not resend
    with patch("apps.digest.tasks.send_digest_email") as mock_send:
        fake_now_2 = datetime.datetime(2026, 11, 4, 2, 50, 0, tzinfo=datetime.timezone.utc)
        with patch("django.utils.timezone.now", return_value=fake_now_2):
            digest_tick()
        mock_send.assert_not_called()


@pytest.mark.django_db
def test_email_failure_marks_failed_and_keeps_digest(monkeypatch):
    """When send_digest_email raises an error on branch digest, email_status is marked failed, but record is kept."""
    monkeypatch.setenv("DIGEST_ENABLED", "true")
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    monkeypatch.setenv("DEFAULT_FROM_EMAIL", "noreply@example.com")

    company = CompanyFactory()
    branch = BranchFactory(company=company)
    from apps.platform.models import Role, UserRoleAssignment
    from apps.platform.tests.factories import UserFactory
    role_mgr = Role.objects.create(code="hq_manager2", name="HQ Manager 2")
    u = UserFactory(email="hq_mgr2@example.com", status="active")
    UserRoleAssignment.objects.create(user=u, company=company, branch=None, role=role_mgr, valid_from=datetime.date(2026, 11, 1))

    DigestSettings.objects.create(
        company=company,
        enabled=True,
        email_enabled=True,
        recipient_roles=["hq_manager2"],
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("apps.digest.tasks.send_digest_email", side_effect=RuntimeError("SMTP connection timeout")):
        with patch("django.utils.timezone.now", return_value=fake_now):
            digest_tick()

    # Digest record was created and kept
    digest_branch = DailyDigest.objects.get(company=company, branch=branch)
    assert digest_branch.status == DailyDigest.Status.GENERATED
    assert digest_branch.email_status == DailyDigest.EmailStatus.FAILED
    assert "SMTP connection timeout" in digest_branch.email_error


@pytest.mark.django_db
def test_branch_manager_gets_only_branch_email_and_all_branch_gets_each(monkeypatch):
    """
    Branch manager gets only their branch email.
    All-branch user gets one separate email per active branch.
    Company-wide digest is never emailed.
    """
    from django.core import mail
    from apps.platform.models import Role, UserRoleAssignment
    from apps.platform.tests.factories import UserFactory

    monkeypatch.setenv("DIGEST_ENABLED", "true")
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    monkeypatch.setenv("DEFAULT_FROM_EMAIL", "noreply@example.com")

    company = CompanyFactory(name="Apex Logistics")
    branch_1 = BranchFactory(company=company, name="Lahore Hub")
    branch_2 = BranchFactory(company=company, name="Karachi Hub")

    role_bm = Role.objects.create(code="branch_mgr", name="Branch Manager")
    role_exec = Role.objects.create(code="executive", name="Executive")

    # User 1: Branch manager for branch 1 only
    u_bm1 = UserFactory(email="bm1@example.com", status="active")
    UserRoleAssignment.objects.create(user=u_bm1, company=company, branch=branch_1, role=role_bm, valid_from=datetime.date(2026, 11, 1))

    # User 2: Executive with branch=None (all branches)
    u_exec = UserFactory(email="exec@example.com", status="active")
    UserRoleAssignment.objects.create(user=u_exec, company=company, branch=None, role=role_exec, valid_from=datetime.date(2026, 11, 1))

    DigestSettings.objects.create(
        company=company,
        enabled=True,
        email_enabled=True,
        recipient_roles=["branch_mgr", "executive"],
        send_time=datetime.time(7, 30),
        timezone="Asia/Karachi",
    )

    fake_now = datetime.datetime(2026, 11, 4, 2, 35, 0, tzinfo=datetime.timezone.utc)
    with patch("django.utils.timezone.now", return_value=fake_now):
        res = digest_tick()

    assert res["created"] == 3  # company-wide + branch_1 + branch_2

    # Company-wide digest was skipped
    d_all = DailyDigest.objects.get(company=company, branch__isnull=True)
    assert d_all.email_status == DailyDigest.EmailStatus.SKIPPED

    # Branch 1 digest was sent to bm1 and exec (2 deliveries)
    d_b1 = DailyDigest.objects.get(company=company, branch=branch_1)
    assert d_b1.email_status == DailyDigest.EmailStatus.SENT
    assert d_b1.email_recipient_count == 2

    # Branch 2 digest was sent to exec only (1 delivery)
    d_b2 = DailyDigest.objects.get(company=company, branch=branch_2)
    assert d_b2.email_status == DailyDigest.EmailStatus.SENT
    assert d_b2.email_recipient_count == 1

    # Total emails in outbox = 3
    # 2 for branch 1 (bm1@example.com, exec@example.com)
    # 1 for branch 2 (exec@example.com)
    assert len(mail.outbox) == 3
    b1_emails = [m for m in mail.outbox if "Lahore Hub" in m.subject]
    b2_emails = [m for m in mail.outbox if "Karachi Hub" in m.subject]

    assert len(b1_emails) == 2
    assert {m.to[0] for m in b1_emails} == {"bm1@example.com", "exec@example.com"}

    assert len(b2_emails) == 1
    assert b2_emails[0].to == ["exec@example.com"]
