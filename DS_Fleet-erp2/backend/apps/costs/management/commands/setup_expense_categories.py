from django.core.management.base import BaseCommand, CommandError
from apps.platform.models import Company
from apps.costs.models import ExpenseCategory


class Command(BaseCommand):
    help = "Sets up default SOW 13 expense categories for a company."

    def add_arguments(self, parser):
        parser.add_argument(
            "--company-code",
            type=str,
            required=True,
            help="Code of the company (e.g. ML)",
        )

    def handle(self, *args, **options):
        company_code = options["company_code"]
        company = Company.objects.filter(code=company_code).first()
        if not company:
            raise CommandError(f"Company with code '{company_code}' not found.")

        categories = [
            ("tolls", "Tolls & Weighbridge Charges"),
            ("meals", "Driver Meals"),
            ("loading", "Loading & Labor Charges"),
            ("unloading", "Unloading Charges"),
            ("washing", "Vehicle Washing & Cleaning"),
            ("tyres", "Emergency Tyre Repair & Punctures"),
            ("repairs", "Minor En-route Vehicle Repairs"),
            ("miscellaneous", "Miscellaneous Trip Expenses"),
        ]

        created_count = 0
        updated_count = 0

        for code, name in categories:
            cat, created = ExpenseCategory.objects.update_or_create(
                company=company,
                code=code,
                defaults={
                    "name": name,
                    "requires_receipt": True,
                    "is_approved_category": True,
                    "status": "active",
                },
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"Created expense category: {code} ({name})"))
            else:
                updated_count += 1
                self.stdout.write(f"Updated expense category: {code} ({name})")

        self.stdout.write(
            self.style.SUCCESS(
                f"Expense categories setup complete: {created_count} created, {updated_count} updated."
            )
        )
