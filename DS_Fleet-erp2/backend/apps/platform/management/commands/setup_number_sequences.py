import datetime
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from apps.platform.models import Branch, Company, NumberSequence


class Command(BaseCommand):
    help = "Sets up default number sequences for a company and branch (RRR, Job, Trip, etc.)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--company-code",
            type=str,
            required=True,
            help="Code of the company (e.g. ML)",
        )
        parser.add_argument(
            "--branch-code",
            type=str,
            required=True,
            help="Code of the branch (e.g. DXB)",
        )

    def handle(self, *args, **options):
        company_code = options["company_code"]
        branch_code = options["branch_code"]

        company = Company.objects.filter(code=company_code).first()
        if not company:
            raise CommandError(f"Company with code '{company_code}' not found.")

        branch = Branch.objects.filter(company=company, code=branch_code).first()
        if not branch:
            raise CommandError(
                f"Branch with code '{branch_code}' not found for company '{company_code}'."
            )

        now = timezone.now().date()
        fy_start = company.fiscal_year_start_month
        if now.month >= fy_start:
            fiscal_year = now.year
        else:
            fiscal_year = now.year - 1

        # Document types configured for Stage 3 & Stage 5
        # (Later stages will add billing, finance, etc.)
        doc_configs = [
            ("rrr", f"{branch.code}-RRR"),
            ("job", f"{branch.code}-JOB"),
            ("trip", f"{branch.code}-TRP"),
            ("job_card", f"{branch.code}-JC"),
            ("requisition", f"{branch.code}-REQ"),
            ("purchase_request", f"{branch.code}-PR"),
            ("stock_movement", f"{branch.code}-SM"),
            ("fuel", f"{branch.code}-FUEL"),
            ("expense", f"{branch.code}-EXP"),
            ("advance", f"{branch.code}-ADV"),
            ("invoice", f"{branch.code}-INV"),
            ("credit_note", f"{branch.code}-CN"),
            ("debit_note", f"{branch.code}-DN"),
        ]

        created_count = 0
        updated_count = 0

        for doc_type, prefix in doc_configs:
            seq, created = NumberSequence.objects.update_or_create(
                company=company,
                branch=branch,
                document_type=doc_type,
                fiscal_year=fiscal_year,
                defaults={
                    "prefix": prefix,
                    "padding": 4,
                    "reset_policy": "yearly",
                    "next_number": 1,
                },
            )
            if created:
                created_count += 1
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Created sequence for '{doc_type}' ({prefix}) FY{fiscal_year}"
                    )
                )
            else:
                updated_count += 1
                self.stdout.write(
                    f"Sequence already exists for '{doc_type}' ({prefix}) FY{fiscal_year}"
                )

        # Company-level 'posting' sequence (branch NULL, prefix 'JV', padding 6, yearly)
        _, post_created = NumberSequence.objects.update_or_create(
            company=company,
            branch=None,
            document_type="posting",
            fiscal_year=fiscal_year,
            defaults={
                "prefix": "JV",
                "padding": 6,
                "reset_policy": "yearly",
                "next_number": 1,
            },
        )
        if post_created:
            created_count += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created company-level sequence for 'posting' (JV) FY{fiscal_year}"
                )
            )
        else:
            updated_count += 1
            self.stdout.write(
                f"Company-level sequence already exists for 'posting' (JV) FY{fiscal_year}"
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Number sequences setup complete: {created_count} created, {updated_count} verified."
            )
        )
