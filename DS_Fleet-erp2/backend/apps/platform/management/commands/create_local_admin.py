import datetime
from decimal import Decimal
import uuid
from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.utils import timezone


class Command(BaseCommand):
    help = (
        "Create or initialize local business admin profile matching Supabase Auth user.\n"
        "Usage: python manage.py create_local_admin "
        "--auth-user-id <UUID> --email <EMAIL> --full-name <NAME> --company-code <CODE> "
        "[--fiscal-year-start-month 1]"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--auth-user-id",
            required=True,
            type=str,
            help="Supabase Auth User UUID (sub claim)",
        )
        parser.add_argument(
            "--email",
            required=True,
            type=str,
            help="Email address of the administrator",
        )
        parser.add_argument(
            "--full-name",
            required=True,
            type=str,
            help="Full name of the administrator",
        )
        parser.add_argument(
            "--company-code",
            required=True,
            type=str,
            help="Code of the company to assign this admin to",
        )
        parser.add_argument(
            "--fiscal-year-start-month",
            type=int,
            default=1,
            help="Fiscal year starting month (1-12, default 1: January to December)",
        )

    def handle(self, *args, **options):
        auth_user_id_str = options["auth_user_id"].strip()
        email = options["email"].strip()
        full_name = options["full_name"].strip()
        company_code = options["company_code"].strip()
        fy_start_month = options["fiscal_year_start_month"]

        # 1. Validate UUID format
        try:
            auth_user_uuid = uuid.UUID(auth_user_id_str)
        except ValueError:
            raise CommandError(
                f"Invalid --auth-user-id: '{auth_user_id_str}' is not a valid UUID."
            )

        # 2. Validate email format
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError(f"Invalid --email: '{email}' is not a valid email address.")

        # 3. Validate strings and month
        if not full_name:
            raise CommandError("--full-name cannot be empty.")
        if not company_code:
            raise CommandError("--company-code cannot be empty.")
        if not (1 <= fy_start_month <= 12):
            raise CommandError("--fiscal-year-start-month must be between 1 and 12.")

        # 4. Resolve models
        Currency = apps.get_model("platform", "Currency")
        Company = apps.get_model("platform", "Company")
        Branch = apps.get_model("platform", "Branch")
        Department = apps.get_model("platform", "Department")
        User = apps.get_model("platform", "User")
        Role = apps.get_model("platform", "Role")
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
        TaxCode = apps.get_model("platform", "TaxCode")

        # 5. Base Currency PKR
        pkr = Currency.objects.filter(code="PKR").first()
        if not pkr:
            pkr = Currency.objects.create(code="PKR", name="Pakistani Rupee", decimal_places=2)

        # 6. Ensure Company exists
        company, comp_created = Company.objects.get_or_create(
            code=company_code,
            defaults={
                "name": f"{company_code} Logistics",
                "base_currency": pkr,
                "fiscal_year_start_month": fy_start_month,
                "status": "active",
            },
        )
        if comp_created:
            self.stdout.write(self.style.SUCCESS(f"Created company {company_code} with base currency PKR."))

        # 7. Ensure HQ Branch and MGMT Department exist
        branch, _ = Branch.objects.get_or_create(
            company=company,
            code="HQ",
            defaults={"name": "Head Office Lahore", "branch_type": "head_office", "province": "punjab", "status": "active"},
        )
        dept, _ = Department.objects.get_or_create(
            company=company,
            code="MGMT",
            defaults={"name": "Management", "status": "active"},
        )

        # 8. Create or update User profile
        user, u_created = User.objects.update_or_create(
            id=auth_user_uuid,
            defaults={
                "email": email,
                "full_name": full_name,
                "department": dept,
                "status": "active",
            },
        )
        action_word = "Created" if u_created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action_word} User profile for {email}."))

        # 9. Assign super_admin role across all branches
        super_admin_role = Role.objects.filter(code="super_admin").first()
        if super_admin_role:
            UserRoleAssignment.objects.get_or_create(
                user=user,
                role=super_admin_role,
                company=company,
                branch=None,  # All branches
                defaults={
                    "department": dept,
                    "valid_from": timezone.now().date(),
                    "valid_to": None,
                    "assigned_by": user,
                },
            )
            self.stdout.write(self.style.SUCCESS("Assigned super_admin role across all branches."))

        # 10. Default Pakistan Sales Tax Code (Placeholder ST-STD 0% to be configured)
        today = timezone.now().date()
        current_year = today.year if today.month >= fy_start_month else today.year - 1
        fy_start_date = datetime.date(current_year, fy_start_month, 1)

        TaxCode.objects.get_or_create(
            company=company,
            code="ST-STD",
            valid_from=fy_start_date,
            defaults={
                "name": "Standard Sales Tax (to be configured)",
                "rate_percent": Decimal("0.0000"),
                "status": "active",
            },
        )
        self.stdout.write(
            self.style.NOTICE(
                "Created default placeholder tax code ST-STD (0%, to be configured) with validity from fiscal year start."
            )
        )
