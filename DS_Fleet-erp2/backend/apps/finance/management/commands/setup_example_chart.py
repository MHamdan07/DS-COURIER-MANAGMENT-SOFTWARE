from django.core.management.base import BaseCommand, CommandError
from apps.platform.models import Company
from apps.finance.models import (
    GLAccount,
    GLAccountStatus,
    GLAccountType,
    PostingChargeType,
    PostingEventType,
    PostingRule,
    PostingRuleStatus,
)


class Command(BaseCommand):
    help = "Sets up an example UAE Chart of Accounts and default posting rules for a company."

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

        self.stdout.write(
            self.style.WARNING("====================================================================")
        )
        self.stdout.write(
            self.style.WARNING("EXAMPLE — replace with the client's chart of accounts")
        )
        self.stdout.write(
            self.style.WARNING("====================================================================")
        )

        accounts_data = [
            # Assets
            ("1010", "Cash and Bank Clearing", GLAccountType.ASSET),
            ("1100", "Accounts Receivable", GLAccountType.ASSET),
            ("1200", "Driver Advances Receivable", GLAccountType.ASSET),
            ("1300", "Parts & Materials Inventory", GLAccountType.ASSET),
            ("1510", "Accumulated Depreciation - Vehicles", GLAccountType.ASSET),
            # Liabilities
            ("2100", "Accounts Payable Clearing", GLAccountType.LIABILITY),
            ("2200", "VAT Payable", GLAccountType.LIABILITY),
            ("2300", "Payroll & Incentive Clearing", GLAccountType.LIABILITY),
            # Revenue
            ("4100", "Freight Revenue", GLAccountType.REVENUE),
            ("4200", "Rental Revenue", GLAccountType.REVENUE),
            ("4900", "Other Operating Revenue", GLAccountType.REVENUE),
            # Expenses
            ("5100", "Fuel Expense", GLAccountType.EXPENSE),
            ("5200", "Trip Operating Expenses", GLAccountType.EXPENSE),
            ("5300", "Driver Incentive Expense", GLAccountType.EXPENSE),
            ("5400", "Maintenance & Repair Expense", GLAccountType.EXPENSE),
            ("5410", "Parts & Consumables Expense", GLAccountType.EXPENSE),
            ("5420", "Inventory Variance / Adjustment", GLAccountType.EXPENSE),
            ("5500", "Vehicle Depreciation Expense", GLAccountType.EXPENSE),
        ]

        gl_map = {}
        for code, name, acc_type in accounts_data:
            acc, created = GLAccount.objects.update_or_create(
                company=company,
                account_code=code,
                defaults={
                    "name": name,
                    "account_type": acc_type,
                    "status": GLAccountStatus.ACTIVE,
                },
            )
            gl_map[code] = acc
            status_text = "Created" if created else "Updated"
            self.stdout.write(f"  {status_text} GL account: {code} - {name} ({acc_type})")

        # Posting rules data
        rules_data = [
            # Invoice Revenue by charge_type
            ("invoice_revenue", "freight", None, "1100", "4100"),
            ("invoice_revenue", "rental", None, "1100", "4200"),
            ("invoice_revenue", "parking", None, "1100", "4900"),
            ("invoice_revenue", "other", None, "1100", "4900"),
            # Invoice Tax
            ("invoice_tax", None, None, "1100", "2200"),
            # Credit Note Revenue by charge_type
            ("credit_note_revenue", "freight", None, "4100", "1100"),
            ("credit_note_revenue", "rental", None, "4200", "1100"),
            ("credit_note_revenue", "parking", None, "4900", "1100"),
            ("credit_note_revenue", "other", None, "4900", "1100"),
            # Credit Note Tax
            ("credit_note_tax", None, None, "2200", "1100"),
            # Debit Note Revenue by charge_type
            ("debit_note_revenue", "freight", None, "1100", "4100"),
            ("debit_note_revenue", "rental", None, "1100", "4200"),
            ("debit_note_revenue", "parking", None, "1100", "4900"),
            ("debit_note_revenue", "other", None, "1100", "4900"),
            # Debit Note Tax
            ("debit_note_tax", None, None, "1100", "2200"),
            # Expense (fallback default)
            ("expense", None, None, "5200", "2100"),
            # Fuel
            ("fuel", None, None, "5100", "2100"),
            # Driver Advance
            ("driver_advance", None, None, "1200", "1010"),
            # Incentive
            ("incentive", None, None, "5300", "2300"),
            # Maintenance External
            ("maintenance_external", None, None, "5400", "2100"),
            # Stock Movements
            ("stock_receipt", None, None, "1300", "2100"),
            ("stock_issue", None, None, "5410", "1300"),
            ("stock_return", None, None, "1300", "5410"),
            ("stock_adjustment", None, None, "5420", "1300"),
            ("stock_scrap", None, None, "5420", "1300"),
            # Depreciation
            ("depreciation", None, None, "5500", "1510"),
        ]

        rules_created = 0
        rules_updated = 0
        for event_type, charge_type, cat_id, deb_code, crd_code in rules_data:
            rule, created = PostingRule.objects.update_or_create(
                company=company,
                event_type=event_type,
                charge_type=charge_type,
                expense_category_id=cat_id,
                defaults={
                    "debit_gl_account": gl_map[deb_code],
                    "credit_gl_account": gl_map[crd_code],
                    "status": PostingRuleStatus.ACTIVE,
                },
            )
            if created:
                rules_created += 1
            else:
                rules_updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"\nSetup complete for '{company_code}': "
                f"{len(accounts_data)} GL accounts verified, "
                f"{rules_created} posting rules created, {rules_updated} updated."
            )
        )
