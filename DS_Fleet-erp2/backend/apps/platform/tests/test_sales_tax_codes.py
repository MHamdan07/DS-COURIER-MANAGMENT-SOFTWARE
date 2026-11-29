import datetime
from decimal import Decimal
import uuid
import pytest
from rest_framework import status
from apps.billing.models import Invoice, InvoiceLine
from apps.masterdata.models import Customer
from apps.platform.models import (
    AuditLog,
    Company,
    NumberSequence,
    Permission,
    Role,
    RolePermission,
    TaxCode,
    User,
    UserRoleAssignment,
)
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    CurrencyFactory,
    UserFactory,
)


@pytest.fixture
def test_setup():
    company = CompanyFactory()
    branch = BranchFactory(company=company, code="LHR")
    currency = CurrencyFactory(code=f"PKR_{uuid.uuid4().hex[:4]}")
    company.base_currency = currency
    company.save()

    for doc_type, prefix in [
        ("invoice", f"{branch.code}-INV"),
        ("credit_note", f"{branch.code}-CN"),
        ("debit_note", f"{branch.code}-DN"),
    ]:
        NumberSequence.objects.create(
            company=company,
            branch=branch,
            document_type=doc_type,
            fiscal_year=2026,
            prefix=prefix,
            padding=4,
            reset_policy="yearly",
            next_number=1,
        )

    # Permission
    perm_tax_manage, _ = Permission.objects.get_or_create(
        code="tax:manage",
        defaults={"module": "tax", "action": "manage"},
    )
    perm_platform_read, _ = Permission.objects.get_or_create(
        code="platform:read",
        defaults={"module": "platform", "action": "read"},
    )

    # User with tax:manage
    user_tax_manager = UserFactory()
    role_tax_manager = Role.objects.create(code=f"tax_mgr_{uuid.uuid4().hex[:4]}", name="Tax Manager")
    RolePermission.objects.create(role=role_tax_manager, permission=perm_tax_manage)
    RolePermission.objects.create(role=role_tax_manager, permission=perm_platform_read)
    UserRoleAssignment.objects.create(
        user=user_tax_manager,
        role=role_tax_manager,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    # User without tax:manage
    user_regular = UserFactory()
    role_regular = Role.objects.create(code=f"regular_{uuid.uuid4().hex[:4]}", name="Regular User")
    RolePermission.objects.create(role=role_regular, permission=perm_platform_read)
    UserRoleAssignment.objects.create(
        user=user_regular,
        role=role_regular,
        company=company,
        valid_from=datetime.date(2026, 1, 1),
    )

    return {
        "company": company,
        "branch": branch,
        "currency": currency,
        "user_tax_manager": user_tax_manager,
        "user_regular": user_regular,
    }


@pytest.mark.django_db
def test_tax_manage_permission_required(api_client, test_setup):
    """
    tax:manage permission gating:
    - User without tax:manage receives 403 on create/edit/delete.
    - User with tax:manage succeeds.
    """
    company = test_setup["company"]
    user_tax_manager = test_setup["user_tax_manager"]
    user_regular = test_setup["user_regular"]

    # 1. Regular user trying to create tax code -> 403
    api_client.force_authenticate(user=user_regular)
    res = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "TEST-NO-PERM",
            "name": "Unauthorized Code",
            "rate_percent": "15.0000",
            "tax_authority": "PRA",
            "valid_from": "2026-01-01",
        },
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN

    # 2. Tax manager user can create tax code -> 201
    api_client.force_authenticate(user=user_tax_manager)
    res = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "PRA-FRT-15",
            "name": "PRA Freight 15%",
            "rate_percent": "15.0000",
            "tax_authority": "PRA",
            "valid_from": "2026-01-01",
        },
    )
    assert res.status_code == status.HTTP_201_CREATED
    tax_code_id = res.json()["id"]

    # 3. Regular user trying to edit -> 403
    api_client.force_authenticate(user=user_regular)
    res = api_client.patch(
        f"/api/v1/platform/tax-codes/{tax_code_id}/",
        {"name": "Attempted Unauthorized Update"},
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN

    # 4. Tax manager user can edit -> 200
    api_client.force_authenticate(user=user_tax_manager)
    res = api_client.patch(
        f"/api/v1/platform/tax-codes/{tax_code_id}/",
        {"name": "PRA Freight Standard 15%"},
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["name"] == "PRA Freight Standard 15%"


@pytest.mark.django_db
def test_tax_code_rate_validation(api_client, test_setup):
    """Rate must be between 0 and 100."""
    company = test_setup["company"]
    user_tax_manager = test_setup["user_tax_manager"]
    api_client.force_authenticate(user=user_tax_manager)

    # Negative rate
    res = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "NEG-RATE",
            "name": "Negative Rate",
            "rate_percent": "-5.0000",
            "valid_from": "2026-01-01",
        },
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST

    # Rate > 100
    res = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "OVER-100",
            "name": "Over 100 Rate",
            "rate_percent": "105.0000",
            "valid_from": "2026-01-01",
        },
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST

    # Boundary: 0% and 100% succeed
    res0 = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "ZERO-RATE",
            "name": "Zero Rate",
            "rate_percent": "0.0000",
            "valid_from": "2026-01-01",
        },
    )
    assert res0.status_code == status.HTTP_201_CREATED

    res100 = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "HUNDRED-RATE",
            "name": "100 Percent Rate",
            "rate_percent": "100.0000",
            "valid_from": "2026-01-01",
        },
    )
    assert res100.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_unused_tax_code_fully_editable(api_client, test_setup):
    """An unused tax code can have its code and rate modified freely."""
    company = test_setup["company"]
    user_tax_manager = test_setup["user_tax_manager"]
    api_client.force_authenticate(user=user_tax_manager)

    tc = TaxCode.objects.create(
        company=company,
        code="EDIT-ME",
        name="Editable Code",
        rate_percent=Decimal("13.0000"),
        tax_authority="SRB",
        valid_from=datetime.date(2026, 1, 1),
    )

    res = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc.id}/",
        {
            "code": "EDIT-ME-NEW",
            "rate_percent": "16.0000",
            "tax_authority": "SRB Logistics",
        },
    )
    assert res.status_code == status.HTTP_200_OK
    tc.refresh_from_db()
    assert tc.code == "EDIT-ME-NEW"
    assert tc.rate_percent == Decimal("16.0000")
    assert tc.tax_authority == "SRB Logistics"


@pytest.mark.django_db
def test_locked_tax_code_cannot_change_rate_or_code(api_client, test_setup):
    """
    A tax code used on a POSTED invoice line is locked:
    - Changing rate_percent or code returns 400 with locking error hint.
    - Status can still be changed to inactive.
    - Valid_to can still be updated.
    """
    company = test_setup["company"]
    branch = test_setup["branch"]
    currency = test_setup["currency"]
    user_tax_manager = test_setup["user_tax_manager"]
    api_client.force_authenticate(user=user_tax_manager)

    tc = TaxCode.objects.create(
        company=company,
        code="LOCKED-CODE",
        name="Locked Tax Code",
        rate_percent=Decimal("15.0000"),
        tax_authority="PRA",
        valid_from=datetime.date(2026, 1, 1),
        status="active",
    )

    customer = Customer.objects.create(
        company=company,
        owner_branch=branch,
        customer_code=f"CUST_{uuid.uuid4().hex[:6]}",
        name="Test Cust",
        currency=currency,
        payment_terms_days=30,
        billing_cycle="monthly",
    )

    invoice = Invoice.objects.create(
        company=company,
        branch=branch,
        customer=customer,
        currency=currency,
        invoice_no="INV-LOCK-001",
        invoice_date=datetime.date(2026, 2, 1),
        due_date=datetime.date(2026, 3, 1),
        billing_basis="job",
        status="posted",  # POSTED invoice
        subtotal=Decimal("1000.00"),
        tax_amount=Decimal("150.00"),
        total_amount=Decimal("1150.00"),
    )

    InvoiceLine.objects.create(
        invoice=invoice,
        description="Freight charge",
        charge_type="freight",
        quantity=Decimal("1.00"),
        rate=Decimal("1000.00"),
        amount=Decimal("1000.00"),
        tax_code=tc,
        tax_rate=Decimal("15.0000"),
        tax_amount=Decimal("150.00"),
        line_total=Decimal("1150.00"),
    )

    assert tc.is_locked is True

    # 1. Attempt to change rate_percent -> 400
    res_rate = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc.id}/",
        {"rate_percent": "18.0000"},
    )
    assert res_rate.status_code == status.HTTP_400_BAD_REQUEST
    assert "Used on posted invoices" in str(res_rate.data)

    # 2. Attempt to change code -> 400
    res_code = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc.id}/",
        {"code": "NEW-LOCKED-CODE"},
    )
    assert res_code.status_code == status.HTTP_400_BAD_REQUEST
    assert "Used on posted invoices" in str(res_code.data)

    # 3. Inactivating or setting valid_to is allowed
    res_inactivate = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc.id}/",
        {
            "status": "inactive",
            "valid_to": "2026-12-31",
        },
    )
    assert res_inactivate.status_code == status.HTTP_200_OK
    tc.refresh_from_db()
    assert tc.status == "inactive"
    assert str(tc.valid_to) == "2026-12-31"


@pytest.mark.django_db
def test_audit_log_entry_created(api_client, test_setup):
    """Every create/edit/inactivate writes an AuditLog entry."""
    company = test_setup["company"]
    user_tax_manager = test_setup["user_tax_manager"]
    api_client.force_authenticate(user=user_tax_manager)

    initial_count = AuditLog.objects.filter(entity_type="TaxCode").count()

    # Create
    res_create = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "company": str(company.id),
            "code": "AUDIT-TC",
            "name": "Audit Test Code",
            "rate_percent": "14.0000",
            "tax_authority": "FBR",
            "valid_from": "2026-01-01",
        },
    )
    assert res_create.status_code == status.HTTP_201_CREATED
    tc_id = res_create.json()["id"]

    audit_create = AuditLog.objects.filter(entity_type="TaxCode", entity_id=tc_id, action="create").first()
    assert audit_create is not None
    assert audit_create.user == user_tax_manager
    assert audit_create.new_values.get("code") == "AUDIT-TC"

    # Edit
    res_edit = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc_id}/",
        {"name": "Audit Test Code Updated"},
    )
    assert res_edit.status_code == status.HTTP_200_OK

    audit_edit = AuditLog.objects.filter(entity_type="TaxCode", entity_id=tc_id, action="update").order_by("-created_at").first()
    assert audit_edit is not None
    assert audit_edit.old_values.get("name") == "Audit Test Code"
    assert audit_edit.new_values.get("name") == "Audit Test Code Updated"

    # Inactivate
    res_inact = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc_id}/",
        {"status": "inactive"},
    )
    assert res_inact.status_code == status.HTTP_200_OK

    final_count = AuditLog.objects.filter(entity_type="TaxCode", entity_id=tc_id).count()
    assert final_count >= 3


@pytest.mark.django_db
def test_invoice_line_tax_and_posted_rate_preserved(test_setup):
    """
    Line tax calculation: tax_amount = (line amount - discount) * rate.
    Posted invoice line keeps its tax_rate.
    """
    from apps.billing.services.invoice_service import add_invoice_line, mark_invoice_posted

    company = test_setup["company"]
    branch = test_setup["branch"]
    currency = test_setup["currency"]
    user_tax_manager = test_setup["user_tax_manager"]

    tc = TaxCode.objects.create(
        company=company,
        code="PRA-16",
        name="PRA 16%",
        rate_percent=Decimal("16.0000"),
        tax_authority="PRA",
        valid_from=datetime.date(2026, 1, 1),
        status="active",
    )

    customer = Customer.objects.create(
        company=company,
        owner_branch=branch,
        customer_code=f"CUST_{uuid.uuid4().hex[:6]}",
        name="Customer 16",
        currency=currency,
        default_tax_code=tc,
        payment_terms_days=30,
        billing_cycle="monthly",
    )

    invoice = Invoice.objects.create(
        company=company,
        branch=branch,
        customer=customer,
        currency=currency,
        invoice_no="INV-CALC-001",
        invoice_date=datetime.date(2026, 2, 1),
        due_date=datetime.date(2026, 3, 1),
        billing_basis="job",
        status="draft",
        subtotal=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("0.00"),
    )

    # Line 1: quantity=2, rate=500 -> amount=1000. discount=200 -> taxable base=800.
    # 800 * 16% = 128.00.
    line = add_invoice_line(
        invoice_id=invoice.id,
        description="Cargo Haulage",
        quantity=Decimal("2.00"),
        rate=Decimal("500.00"),
        charge_type="freight",
        tax_code=tc,
        discount_amount=Decimal("200.00"),
    )

    assert line.amount == Decimal("1000.00")
    assert line.discount_amount == Decimal("200.00")
    assert line.tax_amount == Decimal("128.00")
    assert line.tax_rate == Decimal("16.0000")
    assert line.line_total == Decimal("928.00")  # 1000 - 200 + 128

    # Post invoice
    invoice.status = "approved"
    invoice.save()
    posted_inv = mark_invoice_posted(invoice.id, user=user_tax_manager)

    assert posted_inv.status == "posted"
    line.refresh_from_db()
    assert line.tax_rate == Decimal("16.0000")
    assert line.effective_tax_rate == Decimal("16.0000")


@pytest.mark.django_db
def test_tax_code_invoices_endpoint_scoped_and_permission_checked(api_client, test_setup):
    """
    Tax code invoices endpoint:
    - Scoped to company
    - Accessible by users with tax:manage, billing:read, finance:read, or platform:read
    - Returns serialized invoice lines with taxable amount, tax amount, customer, status
    - Anonymous gets 401
    """
    company = test_setup["company"]
    branch = test_setup["branch"]
    currency = test_setup["currency"]
    user_tax_manager = test_setup["user_tax_manager"]

    # Other company setup
    other_company = CompanyFactory()
    other_branch = BranchFactory(company=other_company, code="KHI")
    other_currency = CurrencyFactory(code=f"PKR_{uuid.uuid4().hex[:4]}")
    other_tc = TaxCode.objects.create(
        company=other_company,
        code="SRB-13",
        name="SRB Services 13%",
        rate_percent=Decimal("13.0000"),
        tax_authority="SRB",
        valid_from=datetime.date(2026, 1, 1),
        status="active",
    )

    tc = TaxCode.objects.create(
        company=company,
        code="PRA-16",
        name="PRA Transport 16%",
        rate_percent=Decimal("16.0000"),
        tax_authority="PRA",
        valid_from=datetime.date(2026, 1, 1),
        status="active",
    )

    customer = Customer.objects.create(
        company=company,
        owner_branch=branch,
        customer_code=f"CUST_{uuid.uuid4().hex[:6]}",
        name="Lahore Cargo Corp",
        currency=currency,
        payment_terms_days=30,
        billing_cycle="monthly",
    )

    invoice = Invoice.objects.create(
        company=company,
        branch=branch,
        customer=customer,
        currency=currency,
        invoice_no="INV-TC-001",
        invoice_date=datetime.date(2026, 3, 1),
        due_date=datetime.date(2026, 3, 31),
        billing_basis="job",
        status="posted",
        subtotal=Decimal("1000.00"),
        tax_amount=Decimal("160.00"),
        total_amount=Decimal("1160.00"),
    )

    InvoiceLine.objects.create(
        invoice=invoice,
        description="Container Transport Lahore to Gujranwala",
        quantity=Decimal("1.00"),
        rate=Decimal("1000.00"),
        amount=Decimal("1000.00"),
        discount_amount=Decimal("0.00"),
        tax_code=tc,
        tax_rate=Decimal("16.0000"),
        tax_amount=Decimal("160.00"),
        line_total=Decimal("1160.00"),
    )

    # 1. Unauthenticated gets 401
    url = f"/api/v1/platform/tax-codes/{tc.id}/invoices/"
    resp = api_client.get(url)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    # 2. Tax manager gets 200 and sees invoice line
    api_client.force_authenticate(user=user_tax_manager)
    resp = api_client.get(url, HTTP_X_COMPANY_ID=str(company.id))
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert len(data) == 1
    item = data[0]
    assert item["invoice_no"] == "INV-TC-001"
    assert item["customer_name"] == "Lahore Cargo Corp"
    assert item["status"] == "posted"
    assert Decimal(item["taxable_amount"]) == Decimal("1000.00")
    assert Decimal(item["tax_rate"]) == Decimal("16.0000")
    assert Decimal(item["tax_amount"]) == Decimal("160.00")
    assert Decimal(item["line_total"]) == Decimal("1160.00")

    # 3. User with billing:read can also view invoices
    user_billing = UserFactory()
    perm_billing_read, _ = Permission.objects.get_or_create(code="billing:read", defaults={"module": "billing", "action": "read"})
    role_billing = Role.objects.create(code=f"bill_{uuid.uuid4().hex[:4]}", name="Billing User")
    RolePermission.objects.create(role=role_billing, permission=perm_billing_read)
    UserRoleAssignment.objects.create(user=user_billing, role=role_billing, company=company, valid_from=datetime.date(2026, 1, 1))

    api_client.force_authenticate(user=user_billing)
    resp = api_client.get(url, HTTP_X_COMPANY_ID=str(company.id))
    assert resp.status_code == status.HTTP_200_OK
    assert len(resp.json()) == 1

    # 4. Scoping: Company user cannot access tax-code invoices of another company (returns 404)
    other_url = f"/api/v1/platform/tax-codes/{other_tc.id}/invoices/"
    resp = api_client.get(other_url, HTTP_X_COMPANY_ID=str(company.id))
    assert resp.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_view_only_user_cannot_create_or_edit_tax_codes(api_client, test_setup):
    """
    A user with only billing:read or finance:read cannot create or edit tax codes (403 Forbidden).
    """
    company = test_setup["company"]

    user_view_only = UserFactory()
    perm_billing_read, _ = Permission.objects.get_or_create(code="billing:read", defaults={"module": "billing", "action": "read"})
    role_view_only = Role.objects.create(code=f"view_{uuid.uuid4().hex[:4]}", name="View Only Billing")
    RolePermission.objects.create(role=role_view_only, permission=perm_billing_read)
    UserRoleAssignment.objects.create(user=user_view_only, role=role_view_only, company=company, valid_from=datetime.date(2026, 1, 1))

    api_client.force_authenticate(user=user_view_only)

    # Attempt to create tax code -> 403
    create_resp = api_client.post(
        "/api/v1/platform/tax-codes/",
        {
            "code": "TEST-403",
            "name": "Unauthorized Code",
            "rate_percent": "15.0000",
            "valid_from": "2026-01-01",
            "status": "active",
        },
        format="json",
        HTTP_X_COMPANY_ID=str(company.id),
    )
    assert create_resp.status_code == status.HTTP_403_FORBIDDEN

    # Attempt to update tax code -> 403
    tc = TaxCode.objects.create(
        company=company,
        code="EXISTING-01",
        name="Existing Tax Code",
        rate_percent=Decimal("15.0000"),
        valid_from=datetime.date(2026, 1, 1),
        status="active",
    )
    patch_resp = api_client.patch(
        f"/api/v1/platform/tax-codes/{tc.id}/",
        {"name": "Hacked Code"},
        format="json",
        HTTP_X_COMPANY_ID=str(company.id),
    )
    assert patch_resp.status_code == status.HTTP_403_FORBIDDEN

