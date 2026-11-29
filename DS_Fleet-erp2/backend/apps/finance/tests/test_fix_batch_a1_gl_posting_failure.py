import datetime
from decimal import Decimal
import pytest
from django.utils import timezone
from apps.costs.api.serializers import ExpenseSerializer, FuelTransactionSerializer
from apps.costs.models import Expense, ExpenseCategory, FuelTransaction
from apps.costs.services.expense_service import create_expense, submit_expense
from apps.finance.models import (
    FinancialPosting,
    FinancialPostingSourceType,
    FinancialPostingStatus,
    GLAccount,
    PostingRule,
)
from apps.finance.services.posting_service import generate_posting, retry_posting
from apps.billing.api.serializers import InvoiceSerializer
from apps.billing.models import Invoice, InvoiceStatus
from apps.platform.models import Company, Notification, NumberSequence, Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.tests.factories import CustomerFactory, DriverFactory, VehicleFactory


@pytest.mark.django_db
def test_gl_posting_failure_notification_and_serializer_fields():
    company = Company.objects.filter(code="ML").first()
    if not company:
        company = CompanyFactory(code="ML", name="Momentum Logistics")
    branch = BranchFactory(company=company)

    # User with finance:post permission
    finance_user = UserFactory()
    fin_role, _ = Role.objects.get_or_create(code="finance_manager", defaults={"name": "Finance Manager"})
    post_perm, _ = Permission.objects.get_or_create(code="finance:post", defaults={"module": "finance", "action": "post"})
    RolePermission.objects.get_or_create(role=fin_role, permission=post_perm)
    UserRoleAssignment.objects.create(user=finance_user, role=fin_role, company=company)

    # 1. Test failed posting on Expense (no active posting rule)
    NumberSequence.objects.get_or_create(
        company=company,
        branch=branch,
        document_type="expense",
        defaults={"prefix": "EXP", "next_number": 1, "padding": 4, "reset_policy": "never"},
    )
    cat, _ = ExpenseCategory.objects.get_or_create(
        company=company,
        code="UNMAPPED_CAT",
        defaults={"name": "Unmapped Category"},
    )
    exp = create_expense(
        company_id=company.id,
        branch_id=branch.id,
        expense_date=timezone.now().date(),
        expense_category_id=cat.id,
        amount=Decimal("450.00"),
        description="Testing posting failure",
    )

    # Trigger failed posting directly via generate_posting
    posting = generate_posting(FinancialPostingSourceType.EXPENSE, exp.id)
    assert posting is not None
    assert posting.status == FinancialPostingStatus.FAILED
    assert "No active posting rule" in posting.error_message

    # Verify notification created for finance user
    notif = Notification.objects.filter(
        user=finance_user,
        entity_type="expense",
        entity_id=exp.id,
    ).first()
    assert notif is not None
    assert notif.title == "Financial Posting Failed"
    assert "Accounting entry failed" in notif.message

    # Verify ExpenseSerializer exposes posting fields
    exp_data = ExpenseSerializer(exp).data
    assert exp_data["posting_status"] == "failed"
    assert "No active posting rule" in exp_data["posting_error"]
    assert exp_data["posting_id"] == str(posting.id)

    # 2. Test failed posting on Invoice
    from apps.billing.models import InvoiceLine
    customer = CustomerFactory(company=company)
    inv = Invoice.objects.create(
        company=company,
        branch=branch,
        customer=customer,
        invoice_no="INV-FAIL-001",
        invoice_date=timezone.now().date(),
        due_date=timezone.now().date(),
        currency=company.base_currency,
        total_amount=Decimal("1500.00"),
        status=InvoiceStatus.APPROVED,
    )
    InvoiceLine.objects.create(
        invoice=inv,
        charge_type="freight",
        description="Freight shipping",
        amount=Decimal("1500.00"),
        rate=Decimal("1500.00"),
        quantity=Decimal("1.00"),
        tax_amount=Decimal("0.00"),
        discount_amount=Decimal("0.00"),
    )
    inv_posting = generate_posting(FinancialPostingSourceType.INVOICE, inv.id)
    assert inv_posting is not None
    assert inv_posting.status == FinancialPostingStatus.FAILED

    inv_data = InvoiceSerializer(inv).data
    assert inv_data["posting_status"] == "failed"
    assert inv_data["posting_error"] is not None
    assert inv_data["posting_id"] == str(inv_posting.id)

    # 3. Test failed posting on Fuel
    vehicle = VehicleFactory(company=company, home_branch=branch)
    driver = DriverFactory(company=company, home_branch=branch)
    fuel = FuelTransaction.objects.create(
        company=company,
        branch=branch,
        fuel_no="FUEL-FAIL-001",
        fuel_type="diesel",
        vehicle=vehicle,
        driver=driver,
        transacted_at=timezone.now(),
        litres=Decimal("50.00"),
        rate_per_litre=Decimal("250.00"),
        total_cost=Decimal("12500.00"),
        status="approved",
    )
    fuel_posting = generate_posting(FinancialPostingSourceType.FUEL, fuel.id)
    assert fuel_posting is not None
    assert fuel_posting.status == FinancialPostingStatus.FAILED

    fuel_data = FuelTransactionSerializer(fuel).data
    assert fuel_data["posting_status"] == "failed"
    assert fuel_data["posting_error"] is not None
    assert fuel_data["posting_id"] == str(fuel_posting.id)
