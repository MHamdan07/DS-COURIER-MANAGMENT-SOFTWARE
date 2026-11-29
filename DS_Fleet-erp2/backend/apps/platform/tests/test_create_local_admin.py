from decimal import Decimal
import uuid
import pytest
from django.core.management import call_command
from apps.platform.models import (
    Branch,
    Company,
    Currency,
    Department,
    Role,
    TaxCode,
    User,
    UserRoleAssignment,
)


@pytest.mark.django_db
def test_create_local_admin_command_execution():
    admin_auth_id = str(uuid.uuid4())
    admin_email = "dxb.admin@momentum.ae"
    company_code = "ML_DXB"

    call_command(
        "create_local_admin",
        auth_user_id=admin_auth_id,
        email=admin_email,
        full_name="Dubai Administrator",
        company_code=company_code,
        fiscal_year_start_month=1,
    )

    # 1. Company
    company = Company.objects.filter(code=company_code).first()
    assert company is not None
    assert company.base_currency.code == "PKR"
    assert company.fiscal_year_start_month == 1

    # 2. HQ Branch & MGMT Dept
    branch = Branch.objects.filter(company=company, code="HQ").first()
    assert branch is not None
    assert branch.branch_type == "head_office"
    assert branch.province == "punjab"

    dept = Department.objects.filter(company=company, code="MGMT").first()
    assert dept is not None

    # 3. User profile
    user = User.objects.filter(id=admin_auth_id).first()
    assert user is not None
    assert user.email == admin_email
    assert user.full_name == "Dubai Administrator"
    assert user.department_id == dept.id
    assert user.status == "active"

    # 4. Super Admin Role Assignment
    ura = UserRoleAssignment.objects.filter(user=user, role__code="super_admin").first()
    assert ura is not None
    assert ura.company_id == company.id
    assert ura.branch_id is None  # Access across all branches

    # 5. Default Pakistan Sales Tax Code Placeholder
    st_std = TaxCode.objects.filter(company=company, code="ST-STD").first()
    assert st_std is not None
    assert st_std.rate_percent == Decimal("0.0000")
    assert TaxCode.objects.filter(company=company, code="VAT5").first() is None
    assert TaxCode.objects.filter(company=company, code="VAT0").first() is None
