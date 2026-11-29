import datetime
import sys
from zoneinfo import ZoneInfo
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from apps.platform.models import Company
from apps.digest.emailing import email_configured, send_digest_email
from apps.digest.models import DailyDigest, DigestSettings
from apps.digest.services import build_digest_facts, render_digest_text


class Command(BaseCommand):
    help = "Send a test daily digest email to a single recipient without updating email_status."

    def add_arguments(self, parser):
        parser.add_argument(
            "--to",
            type=str,
            required=True,
            help="Recipient email address for the test.",
        )
        parser.add_argument(
            "--company",
            type=str,
            default=None,
            help="Company code (defaults to 'HQ' or the first available company).",
        )
        parser.add_argument(
            "--branch",
            type=str,
            default=None,
            help="Branch code (defaults to the first branch that has a digest).",
        )
        parser.add_argument(
            "--date",
            type=str,
            default=None,
            help="Date in YYYY-MM-DD format. Defaults to latest branch digest.",
        )

    def handle(self, *args, **options):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            if hasattr(self.stdout, "_out") and hasattr(self.stdout._out, "reconfigure"):
                self.stdout._out.reconfigure(encoding="utf-8")
        except Exception:
            pass

        to_address = options["to"].strip()
        company_code = options["company"]
        branch_code = options.get("branch")
        date_str = options["date"]

        if not email_configured():
            self.stdout.write(
                self.style.WARNING(
                    "Email is not configured. Please set EMAIL_HOST and DEFAULT_FROM_EMAIL in your environment."
                )
            )
            return

        # Resolve Company
        if company_code:
            company = Company.objects.filter(code=company_code).first()
            if not company:
                raise CommandError(f"Company '{company_code}' does not exist.")
        else:
            company = Company.objects.filter(code="HQ").first() or Company.objects.first()
            if not company:
                raise CommandError("No company found in database.")

        # Resolve Branch
        branch = None
        if branch_code:
            branch = company.branches.filter(code=branch_code).first()
            if not branch:
                raise CommandError(f"Branch '{branch_code}' does not exist for company '{company.code}'.")
        else:
            # Default to first branch that has a digest
            first_digest_with_branch = (
                DailyDigest.objects.filter(company=company, branch__isnull=False)
                .order_by("-digest_date")
                .first()
            )
            if first_digest_with_branch:
                branch = first_digest_with_branch.branch
            else:
                branch = company.branches.filter(status="active").first() or company.branches.first()

        if not branch:
            raise CommandError(f"No branch found for company '{company.code}'.")

        digest = None
        if date_str:
            try:
                target_date = datetime.date.fromisoformat(date_str)
            except ValueError:
                raise CommandError(f"Invalid date format '{date_str}'. Expected YYYY-MM-DD.")
            digest = DailyDigest.objects.filter(
                company=company,
                branch=branch,
                digest_date=target_date,
            ).first()
            if not digest:
                # Generate in-memory preview instance without touching DB
                facts = build_digest_facts(company, branch, target_date)
                text = render_digest_text(facts)
                digest = DailyDigest(
                    company=company,
                    branch=branch,
                    digest_date=target_date,
                    facts=facts,
                    text=text,
                    status=DailyDigest.Status.GENERATED,
                )
        else:
            # Pick latest branch digest
            digest = DailyDigest.objects.filter(
                company=company,
                branch=branch,
            ).order_by("-digest_date").first()

            if not digest:
                # Generate for yesterday
                settings_obj = DigestSettings.objects.filter(company=company).first()
                tz_name = settings_obj.timezone if settings_obj and settings_obj.timezone else "Asia/Karachi"
                try:
                    tz = ZoneInfo(tz_name)
                except Exception:
                    tz = ZoneInfo("Asia/Karachi")
                target_date = timezone.now().astimezone(tz).date() - datetime.timedelta(days=1)
                facts = build_digest_facts(company, branch, target_date)
                text = render_digest_text(facts)
                digest = DailyDigest(
                    company=company,
                    branch=branch,
                    digest_date=target_date,
                    facts=facts,
                    text=text,
                    status=DailyDigest.Status.GENERATED,
                )

        # Store initial email_status to ensure it remains strictly unchanged
        orig_email_status = digest.email_status

        sent_count = send_digest_email(digest, recipients=[to_address])

        # Assert unchanged if persisted
        if digest.id:
            digest.refresh_from_db()
            assert digest.email_status == orig_email_status

        branch_label = digest.branch.name or digest.branch.code if digest.branch else "All"
        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully sent test daily digest ({digest.company.code} - {branch_label} - {digest.digest_date}) to {to_address} (delivered: {sent_count}, email_status unchanged)."
            )
        )

