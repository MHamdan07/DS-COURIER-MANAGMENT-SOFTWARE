from decimal import Decimal
import uuid
import factory
from factory.django import DjangoModelFactory
from apps.platform.models import (
    ApprovalRule,
    Branch,
    Company,
    Currency,
    Department,
    NumberSequence,
    Permission,
    Role,
    TaxCode,
    User,
    UserRoleAssignment,
)


class CurrencyFactory(DjangoModelFactory):
    class Meta:
        model = Currency
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"C{n:02d}")
    name = factory.Faker("currency_name")
    decimal_places = 2


class CompanyFactory(DjangoModelFactory):
    class Meta:
        model = Company

    code = factory.Sequence(lambda n: f"CO_{uuid.uuid4().hex[:6]}_{n}")
    name = factory.Faker("company")
    tax_registration_no = factory.Sequence(lambda n: f"TRN_{uuid.uuid4().hex[:6]}_{n}")
    base_currency = factory.SubFactory(CurrencyFactory)
    fiscal_year_start_month = 1
    status = "active"


class BranchFactory(DjangoModelFactory):
    class Meta:
        model = Branch

    company = factory.SubFactory(CompanyFactory)
    code = factory.Sequence(lambda n: f"BR{n}")
    name = factory.Faker("city")
    branch_type = "branch"
    status = "active"


class DepartmentFactory(DjangoModelFactory):
    class Meta:
        model = Department

    company = factory.SubFactory(CompanyFactory)
    code = factory.Sequence(lambda n: f"DP{n}")
    name = factory.Faker("job")
    status = "active"


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    id = factory.LazyFunction(uuid.uuid4)
    email = factory.Sequence(lambda n: f"user_{uuid.uuid4().hex[:8]}_{n}@example.com")
    full_name = factory.Faker("name")
    status = "active"


class RoleFactory(DjangoModelFactory):
    class Meta:
        model = Role
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"role_{n}")
    name = factory.Sequence(lambda n: f"Role {n}")
    status = "active"


class PermissionFactory(DjangoModelFactory):
    class Meta:
        model = Permission
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"mod{n}:action_{n}")
    module = factory.Sequence(lambda n: f"mod{n}")
    action = factory.Sequence(lambda n: f"action_{n}")


class UserRoleAssignmentFactory(DjangoModelFactory):
    class Meta:
        model = UserRoleAssignment

    user = factory.SubFactory(UserFactory)
    role = factory.SubFactory(RoleFactory)
    company = factory.SubFactory(CompanyFactory)
    valid_from = factory.Faker("date_object")


class ApprovalRuleFactory(DjangoModelFactory):
    class Meta:
        model = ApprovalRule

    company = factory.SubFactory(CompanyFactory)
    document_type = "invoice"
    min_amount = Decimal("0.00")
    level = 1
    approver_role = factory.SubFactory(RoleFactory)
    approver_scope = "same_branch"
    status = "active"


class NumberSequenceFactory(DjangoModelFactory):
    class Meta:
        model = NumberSequence

    company = factory.SubFactory(CompanyFactory)
    document_type = "invoice"
    prefix = "INV"
    next_number = 1
    padding = 4
    reset_policy = "yearly"
    fiscal_year = 2026
