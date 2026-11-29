import datetime
import logging
import os
from zoneinfo import ZoneInfo
from celery import shared_task
from django.utils import timezone
from .emailing import email_configured, get_recipients, send_digest_email
from .models import DailyDigest, DigestSettings
from .services import build_digest_facts, render_digest_text

logger = logging.getLogger(__name__)


@shared_task(name="apps.digest.tasks.digest_tick")
def digest_tick():
    """
    Scheduled task that periodically checks whether a daily digest should be
    generated for each enabled company. Runs every 15 minutes.
    Creates one DailyDigest per active branch plus one company-wide (branch=None).
    Company-wide digest is marked as email_status=skipped (not emailed).
    If DigestSettings.email_enabled is True, sends branch-wise digest emails to scoped recipients.
    """
    if os.environ.get("DIGEST_ENABLED", "").lower() not in ("true", "1", "yes", "t"):
        return {"skipped": "DIGEST_ENABLED is false"}

    now_utc = timezone.now()
    active_settings = DigestSettings.objects.filter(enabled=True).select_related("company")

    results = {
        "processed": 0,
        "created": 0,
        "skipped": 0,
        "failed": 0,
    }

    for setting in active_settings:
        results["processed"] += 1
        company = setting.company
        target_yesterday = None
        try:
            try:
                tz = ZoneInfo(setting.timezone)
            except Exception:
                tz = ZoneInfo("Asia/Karachi")

            local_now = now_utc.astimezone(tz)
            target_yesterday = local_now.date() - datetime.timedelta(days=1)

            # If local time is before configured send_time, skip for now
            if local_now.time() < setting.send_time:
                results["skipped"] += 1
                continue

            # Target scopes: company-wide (None) + each active branch
            branches = [None] + list(company.branches.filter(status="active"))

            for branch in branches:
                try:
                    # If DailyDigest already exists for (company, branch, yesterday), skip creation
                    digest = DailyDigest.objects.filter(
                        company=company,
                        branch=branch,
                        digest_date=target_yesterday,
                    ).first()

                    if not digest:
                        facts = build_digest_facts(company, branch, target_yesterday)
                        text = render_digest_text(facts)

                        digest = DailyDigest.objects.create(
                            company=company,
                            branch=branch,
                            digest_date=target_yesterday,
                            facts=facts,
                            text=text,
                            status=DailyDigest.Status.GENERATED,
                        )
                        results["created"] += 1
                    else:
                        results["skipped"] += 1

                    # Email handling
                    # 1. Company-wide digest (branch=None) is NEVER emailed
                    if branch is None:
                        if digest.email_status == DailyDigest.EmailStatus.NOT_SENT:
                            digest.email_status = DailyDigest.EmailStatus.SKIPPED
                            digest.email_error = "Company-wide digest is not emailed"
                            digest.save(update_fields=["email_status", "email_error", "updated_at"])

                    # 2. Branch digests are emailed if setting.email_enabled is True
                    elif setting.email_enabled and digest.email_status == DailyDigest.EmailStatus.NOT_SENT:
                        try:
                            if not email_configured():
                                digest.email_status = DailyDigest.EmailStatus.SKIPPED
                                digest.email_error = (
                                    "Email service not configured (missing host or from-address)"
                                )
                                digest.save(update_fields=["email_status", "email_error", "updated_at"])
                            else:
                                recipients = get_recipients(digest)
                                if not recipients:
                                    digest.email_status = DailyDigest.EmailStatus.SKIPPED
                                    digest.email_error = (
                                        "No eligible recipients found for configured roles and scope"
                                    )
                                    digest.save(update_fields=["email_status", "email_error", "updated_at"])
                                else:
                                    sent_count = send_digest_email(digest, recipients)
                                    digest.email_status = DailyDigest.EmailStatus.SENT
                                    digest.emailed_at = timezone.now()
                                    digest.email_recipient_count = sent_count
                                    digest.email_error = ""
                                    digest.save(
                                        update_fields=[
                                            "email_status",
                                            "emailed_at",
                                            "email_recipient_count",
                                            "email_error",
                                            "updated_at",
                                        ]
                                    )
                        except Exception as email_exc:
                            logger.exception(
                                "Failed to send email for DailyDigest %s: %s", digest.id, email_exc
                            )
                            try:
                                digest.email_status = DailyDigest.EmailStatus.FAILED
                                digest.email_error = str(email_exc)
                                digest.save(update_fields=["email_status", "email_error", "updated_at"])
                            except Exception:
                                pass

                except Exception as branch_exc:
                    logger.exception(
                        "Error generating daily digest for company %s branch %s: %s",
                        company.id,
                        getattr(branch, "id", None),
                        branch_exc,
                    )
                    results["failed"] += 1
                    try:
                        if not DailyDigest.objects.filter(
                            company=company,
                            branch=branch,
                            digest_date=target_yesterday,
                        ).exists():
                            DailyDigest.objects.create(
                                company=company,
                                branch=branch,
                                digest_date=target_yesterday,
                                facts={},
                                text="",
                                status=DailyDigest.Status.FAILED,
                                error=str(branch_exc),
                            )
                    except Exception as inner_exc:
                        logger.exception(
                            "Failed to record DailyDigest failure for company %s branch %s: %s",
                            company.id,
                            getattr(branch, "id", None),
                            inner_exc,
                        )

        except Exception as exc:
            logger.exception("Error processing daily digest for company %s: %s", company.id, exc)
            results["failed"] += 1

    return results
