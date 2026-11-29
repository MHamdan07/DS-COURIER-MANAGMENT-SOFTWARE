import datetime
import io
import json
import pytest
from django.core import mail
from django.core.management import call_command
from apps.platform.tests.factories import BranchFactory, CompanyFactory
from apps.digest.models import DailyDigest
from apps.digest.services import render_digest_text


@pytest.mark.django_db
def test_digest_preview_without_save_creates_no_record():
    """digest_preview without --save outputs facts and text, but creates NO DailyDigest records."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    initial_count = DailyDigest.objects.count()

    out = io.StringIO()
    call_command("digest_preview", company=company.code, branch=branch.code, date="2026-11-03", stdout=out)
    output = out.getvalue()

    assert DailyDigest.objects.count() == initial_count
    assert "=== FACTS JSON ===" in output
    assert "=== RENDERED TEXT ===" in output
    assert "Read-only preview mode: no database records modified" in output


@pytest.mark.django_db
def test_digest_preview_with_save_creates_record():
    """digest_preview with --save saves the DailyDigest to the database."""
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    out = io.StringIO()
    call_command("digest_preview", company=company.code, branch=branch.code, date="2026-11-03", save=True, stdout=out)

    assert DailyDigest.objects.filter(company=company, branch=branch, digest_date="2026-11-03").exists()
    digest = DailyDigest.objects.get(company=company, branch=branch, digest_date="2026-11-03")
    assert digest.status == DailyDigest.Status.GENERATED
    assert digest.facts["version"] == 1
    assert "Successfully saved DailyDigest" in out.getvalue()

    # Calling with --save again should skip
    out2 = io.StringIO()
    call_command("digest_preview", company=company.code, branch=branch.code, date="2026-11-03", save=True, stdout=out2)
    assert "DailyDigest already exists" in out2.getvalue()



@pytest.mark.django_db
def test_digest_test_email_unconfigured(monkeypatch):
    """When EMAIL_HOST or DEFAULT_FROM_EMAIL is not set, digest_test_email prints a warning and exits."""
    monkeypatch.delenv("EMAIL_HOST", raising=False)
    monkeypatch.delenv("DEFAULT_FROM_EMAIL", raising=False)

    out = io.StringIO()
    call_command("digest_test_email", to="tester@example.com", stdout=out)
    output = out.getvalue()

    assert "Email is not configured" in output
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_digest_test_email_sends_to_target_and_leaves_status_unchanged(monkeypatch):
    """digest_test_email sends only to the given address for a branch and does not modify the DailyDigest email_status."""
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    monkeypatch.setenv("DEFAULT_FROM_EMAIL", "noreply@example.com")

    company = CompanyFactory()
    branch = BranchFactory(company=company)
    digest = DailyDigest.objects.create(
        company=company,
        branch=branch,
        digest_date="2026-11-03",
        text="Sample digest text",
        email_status=DailyDigest.EmailStatus.NOT_SENT,
    )

    out = io.StringIO()
    call_command("digest_test_email", to="single_recipient@example.com", company=company.code, stdout=out)

    digest.refresh_from_db()
    # email_status MUST remain NOT_SENT
    assert digest.email_status == DailyDigest.EmailStatus.NOT_SENT
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["single_recipient@example.com"]
    assert "Successfully sent test daily digest" in out.getvalue()
    assert branch.code in out.getvalue() or (branch.name and branch.name in out.getvalue())

    # Test explicit --branch
    out2 = io.StringIO()
    call_command(
        "digest_test_email",
        to="single_recipient@example.com",
        company=company.code,
        branch=branch.code,
        stdout=out2,
    )
    assert len(mail.outbox) == 2
    assert "Successfully sent test daily digest" in out2.getvalue()
