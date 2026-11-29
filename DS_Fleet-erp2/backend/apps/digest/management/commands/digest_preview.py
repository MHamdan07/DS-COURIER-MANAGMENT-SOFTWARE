import datetime
import json
import sys
from zoneinfo import ZoneInfo
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from apps.platform.models import Branch, Company
from apps.digest.models import DailyDigest, DigestSettings
from apps.digest.services import build_digest_facts, render_digest_text


class Command(BaseCommand):
    help = "Preview or generate daily digest facts and rendered text for a company/branch."

    def add_arguments(self, parser):
        parser.add_argument(
            "--company",
            type=str,
            required=True,
            help="Code of the company (e.g. HQ).",
        )
        parser.add_argument(
            "--branch",
            type=str,
            default=None,
            help="Optional branch code. If omitted, previews company-wide digest.",
        )
        parser.add_argument(
            "--date",
            type=str,
            default=None,
            help="Date in YYYY-MM-DD format. Defaults to yesterday in company's timezone.",
        )
        parser.add_argument(
            "--save",
            action="store_true",
            help="If set, saves the DailyDigest to the database (respects uniqueness).",
        )

    def handle(self, *args, **options):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            if hasattr(self.stdout, "_out") and hasattr(self.stdout._out, "reconfigure"):
                self.stdout._out.reconfigure(encoding="utf-8")
        except Exception:
            pass

        company_code = options["company"]
        branch_code = options["branch"]
        date_str = options["date"]
        should_save = options["save"]

        company = Company.objects.filter(code=company_code).first()
        if not company:
            raise CommandError(f"Company with code '{company_code}' does not exist.")

        branch = None
        if branch_code:
            branch = Branch.objects.filter(company=company, code=branch_code).first()
            if not branch:
                raise CommandError(
                    f"Branch with code '{branch_code}' does not exist for company '{company_code}'."
                )

        if date_str:
            try:
                target_date = datetime.date.fromisoformat(date_str)
            except ValueError:
                raise CommandError(f"Invalid date format '{date_str}'. Expected YYYY-MM-DD.")
        else:
            settings = DigestSettings.objects.filter(company=company).first()
            tz_name = settings.timezone if settings and settings.timezone else "Asia/Karachi"
            try:
                tz = ZoneInfo(tz_name)
            except Exception:
                tz = ZoneInfo("Asia/Karachi")
            local_now = timezone.now().astimezone(tz)
            target_date = local_now.date() - datetime.timedelta(days=1)

        facts = build_digest_facts(company, branch, target_date)
        text = render_digest_text(facts)

        self.stdout.write("=== FACTS JSON ===")
        self.stdout.write(json.dumps(facts, indent=2))
        self.stdout.write("\n=== RENDERED TEXT ===")
        self.stdout.write(text)

        if should_save:
            existing = DailyDigest.objects.filter(
                company=company,
                branch=branch,
                digest_date=target_date,
            ).first()
            if existing:
                self.stdout.write(
                    self.style.WARNING(
                        f"\nDailyDigest already exists for {company.code} / {branch_code or 'company-wide'} on {target_date} (id={existing.id}). Skipped saving."
                    )
                )
            else:
                digest = DailyDigest.objects.create(
                    company=company,
                    branch=branch,
                    digest_date=target_date,
                    facts=facts,
                    text=text,
                    status=DailyDigest.Status.GENERATED,
                )
                self.stdout.write(
                    self.style.SUCCESS(
                        f"\nSuccessfully saved DailyDigest (id={digest.id})."
                    )
                )
        else:
            self.stdout.write(
                self.style.NOTICE("\n(Read-only preview mode: no database records modified)")
            )
