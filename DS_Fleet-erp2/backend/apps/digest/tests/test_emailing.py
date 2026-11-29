import datetime
import pytest
from django.core import mail
from apps.platform.models import Role, User, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.digest.emailing import email_configured, get_recipients, send_digest_email
from apps.digest.models import DailyDigest, DigestSettings


@pytest.mark.django_db
def test_get_recipients_filtering_and_scoping():
    """Recipients are strictly filtered by company, active status, role in recipient_roles, non-empty email, and scope."""
    company_a = CompanyFactory()
    company_b = CompanyFactory()
    branch_a1 = BranchFactory(company=company_a)
    branch_a2 = BranchFactory(company=company_a)

    role_mgr = Role.objects.create(code="branch_manager", name="Branch Manager")
    role_other = Role.objects.create(code="driver_role", name="Driver")

    DigestSettings.objects.create(
        company=company_a,
        email_enabled=True,
        recipient_roles=["branch_manager"],
    )

    today = datetime.date.today()

    # User 1: Valid recipient for Branch A1
    u1 = UserFactory(email="u1@example.com", status="active")
    UserRoleAssignment.objects.create(user=u1, company=company_a, branch=branch_a1, role=role_mgr, valid_from=today)

    # User 2: Valid recipient for all branches (branch=None)
    u2 = UserFactory(email="u2@example.com", status="active")
    UserRoleAssignment.objects.create(user=u2, company=company_a, branch=None, role=role_mgr, valid_from=today)

    # User 3: Branch A2 only
    u3 = UserFactory(email="u3@example.com", status="active")
    UserRoleAssignment.objects.create(user=u3, company=company_a, branch=branch_a2, role=role_mgr, valid_from=today)

    # User 4: Wrong role (driver_role)
    u4 = UserFactory(email="u4@example.com", status="active")
    UserRoleAssignment.objects.create(user=u4, company=company_a, branch=branch_a1, role=role_other, valid_from=today)

    # User 5: Other company (Company B)
    u5 = UserFactory(email="u5@example.com", status="active")
    UserRoleAssignment.objects.create(user=u5, company=company_b, branch=None, role=role_mgr, valid_from=today)

    # User 6: Inactive user (suspended)
    u6 = UserFactory(email="u6@example.com", status="suspended")
    UserRoleAssignment.objects.create(user=u6, company=company_a, branch=branch_a1, role=role_mgr, valid_from=today)

    # User 7: User with empty email
    u7 = UserFactory(email="", status="active")
    UserRoleAssignment.objects.create(user=u7, company=company_a, branch=branch_a1, role=role_mgr, valid_from=today)

    # Test 1: Branch A1 digest -> u1 (branch A1) and u2 (company-wide)
    digest_a1 = DailyDigest.objects.create(
        company=company_a,
        branch=branch_a1,
        digest_date="2026-11-03",
        text="Sample digest",
    )
    recipients_a1 = get_recipients(digest_a1)
    assert set(recipients_a1) == {"u1@example.com", "u2@example.com"}

    # Test 2: Branch A2 digest -> u3 (branch A2) and u2 (company-wide)
    digest_a2 = DailyDigest.objects.create(
        company=company_a,
        branch=branch_a2,
        digest_date="2026-11-03",
        text="Sample digest",
    )
    recipients_a2 = get_recipients(digest_a2)
    assert set(recipients_a2) == {"u3@example.com", "u2@example.com"}

    # Test 3: Company-wide digest (branch=None) is never emailed -> empty list
    digest_all = DailyDigest.objects.create(
        company=company_a,
        branch=None,
        digest_date="2026-11-03",
        text="Sample digest",
    )
    recipients_all = get_recipients(digest_all)
    assert recipients_all == []


@pytest.mark.django_db
def test_send_digest_email_individual_sends_not_exposed(monkeypatch):
    """Emails are sent individually so recipients are never exposed to each other."""
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    monkeypatch.setenv("DEFAULT_FROM_EMAIL", "noreply@example.com")
    monkeypatch.setenv("APP_BASE_URL", "http://localhost:5173")

    company = CompanyFactory(name="Apex Logistics")
    branch = BranchFactory(company=company, name="Lahore Hub")
    digest = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date="2026-11-03",
        text="Daily summary content",
    )

    recipients = ["alice@example.com", "bob@example.com"]
    sent_count = send_digest_email(digest, recipients=recipients)

    assert sent_count == 2
    assert len(mail.outbox) == 2

    # Each message must have exactly ONE recipient in 'to'
    msg1 = mail.outbox[0]
    msg2 = mail.outbox[1]

    assert msg1.to == ["alice@example.com"]
    assert msg2.to == ["bob@example.com"]
    assert "Daily Digest — Apex Logistics — Lahore Hub — 2026-11-03" in msg1.subject
    assert "http://localhost:5173/digest?date=2026-11-03" in msg1.alternatives[0][0]

