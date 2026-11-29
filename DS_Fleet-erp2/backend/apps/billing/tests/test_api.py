import datetime
from decimal import Decimal
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from apps.billing.models import (
    BillingBasis,
    CreditDebitNote,
    Invoice,
    InvoiceStatus,
    NoteStatus,
    NoteType,
)
from apps.billing.services import (
    add_invoice_line,
    create_blank_invoice,
    create_note,
)
from apps.masterdata.models import RateCardLine
from apps.masterdata.tests.factories import (
    ContractFactory,
    CustomerFactory,
    RateCardFactory,
    VehicleTypeFactory,
)
from apps.operations.tests.factories import JobChargeFactory, JobFactory
from apps.platform.models import (
    NumberSequence,
    Permission,
    Role,
    RolePermission,
    TaxCode,
    UserRoleAssignment,
)
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    CurrencyFactory,
    UserFactory,
)


@pytest.fixture
def billing_api_setup():
    company = CompanyFactory()
    branch = BranchFactory(company=company, code="DXB")
    currency = CurrencyFactory(company=company, code="AED")
    company.base_currency = currency
    company.save()

    tax_code = TaxCode.objects.create(
        company=company,
        code="VAT5",
        name="5% VAT",
        rate_percent=Decimal("5.0000"),
        valid_from=datetime.date(2020, 1, 1),
        status="active",
    )

    customer = CustomerFactory(
        company=company,
        owner_branch=branch,
        currency=currency,
        default_tax_code=tax_code,
    )

    contract = ContractFactory(
        company=company,
        customer=customer,
        contract_type="rental",
        status="active",
        start_date=datetime.date(2026, 1, 1),
        end_date=datetime.date(2026, 12, 31),
    )
    rate_card = RateCardFactory(
        contract=contract,
        status="active",
        valid_from=datetime.date(2026, 1, 1),
    )
    v_type = VehicleTypeFactory()
    RateCardLine.objects.create(
        rate_card=rate_card,
        vehicle_type=v_type,
        charge_type="rental",
        unit="per_month",
        rate=Decimal("5000.00"),
    )

    # Number sequences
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

    # Permissions
    perm_codes = [
        ("billing:read", "billing", "read"),
        ("billing:write", "billing", "write"),
        ("notes:write", "billing", "write"),
    ]
    perms = {}
    for code, mod, act in perm_codes:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": mod, "action": act})
        perms[code] = p

    role_specs = {
        "super_admin": ["billing:read", "billing:write", "notes:write"],
        "finance_manager": ["billing:read", "billing:write", "notes:write"],
        "finance_officer": ["billing:read", "billing:write", "notes:write"],
        "ops_manager": ["billing:read"],
        "dispatcher": [],
    }

    users = {}
    today = datetime.date.today()

    for role_code, assigned_perms in role_specs.items():
        role, _ = Role.objects.get_or_create(code=role_code, defaults={"name": role_code.title()})
        for pcode in assigned_perms:
            RolePermission.objects.get_or_create(role=role, permission=perms[pcode])

        u = UserFactory()
        UserRoleAssignment.objects.create(
            user=u,
            role=role,
            company=company,
            branch=branch,
            valid_from=today - datetime.timedelta(days=1),
        )
        users[role_code] = u

    # Create sample objects
    job = JobFactory(
        company=company,
        branch=branch,
        customer=customer,
        status="trip_closed",
    )
    JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("300.00"))

    # Draft invoice with a line
    draft_invoice = create_blank_invoice(
        customer=customer,
        branch=branch,
        billing_basis=BillingBasis.JOB,
        invoice_date=datetime.date(2026, 3, 1),
        user=users["finance_officer"],
    )
    line = add_invoice_line(
        invoice_id=draft_invoice.id,
        description="Delivery line",
        quantity=Decimal("1.00"),
        rate=Decimal("500.00"),
        charge_type="other",
        other_charge_label="Delivery charge",
        tax_code=tax_code,
        user=users["finance_officer"],
    )

    # Approved invoice for notes
    approved_invoice = create_blank_invoice(
        customer=customer,
        branch=branch,
        billing_basis=BillingBasis.JOB,
        invoice_date=datetime.date(2026, 3, 1),
        user=users["finance_officer"],
    )
    add_invoice_line(
        invoice_id=approved_invoice.id,
        description="Approved line",
        quantity=Decimal("1.00"),
        rate=Decimal("1000.00"),
        charge_type="other",
        other_charge_label="Approved charge",
        tax_code=tax_code,
        user=users["finance_officer"],
    )
    approved_invoice.refresh_from_db()
    approved_invoice.status = InvoiceStatus.APPROVED
    approved_invoice.save(update_fields=["status"])
    approved_invoice.refresh_from_db()

    # Draft note
    draft_note = create_note(
        invoice_id=approved_invoice.id,
        note_type=NoteType.CREDIT,
        amount=Decimal("100.00"),
        reason="Rate dispute",
        user=users["finance_officer"],
    )

    return {
        "company": company,
        "branch": branch,
        "currency": currency,
        "tax_code": tax_code,
        "customer": customer,
        "contract": contract,
        "job": job,
        "draft_invoice": draft_invoice,
        "invoice_line": line,
        "approved_invoice": approved_invoice,
        "draft_note": draft_note,
        "users": users,
    }


@pytest.mark.django_db
class TestBillingPermissionsEveryEndpoint:
    """
    Exhaustive permission test covering all billing endpoints for:
    - 401 Unauthenticated
    - 403 Forbidden (authenticated without required permission)
    - 200/201 Success (authenticated with required permission)
    """

    def test_invoice_list(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]

        # 401
        res = client.get("/api/v1/billing/invoices/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["dispatcher"])
        res = client.get("/api/v1/billing/invoices/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["ops_manager"])
        res = client.get("/api/v1/billing/invoices/")
        assert res.status_code == status.HTTP_200_OK

    def test_invoice_retrieve(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        inv = billing_api_setup["draft_invoice"]

        # 401
        res = client.get(f"/api/v1/billing/invoices/{inv.id}/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["dispatcher"])
        res = client.get(f"/api/v1/billing/invoices/{inv.id}/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["ops_manager"])
        res = client.get(f"/api/v1/billing/invoices/{inv.id}/")
        assert res.status_code == status.HTTP_200_OK

    def test_invoice_create(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        customer = billing_api_setup["customer"]
        branch = billing_api_setup["branch"]

        payload = {
            "customer_id": str(customer.id),
            "branch_id": str(branch.id),
            "billing_basis": BillingBasis.JOB,
            "invoice_date": "2026-03-01",
        }

        # 401
        res = client.post("/api/v1/billing/invoices/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 (ops_manager has read only)
        client.force_authenticate(user=users["ops_manager"])
        res = client.post("/api/v1/billing/invoices/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201
        client.force_authenticate(user=users["finance_officer"])
        res = client.post("/api/v1/billing/invoices/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_invoice_blank_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        customer = billing_api_setup["customer"]
        branch = billing_api_setup["branch"]

        payload = {
            "customer_id": str(customer.id),
            "branch_id": str(branch.id),
            "billing_basis": BillingBasis.JOB,
            "invoice_date": "2026-03-01",
        }

        # 401
        res = client.post("/api/v1/billing/invoices/blank/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post("/api/v1/billing/invoices/blank/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201
        client.force_authenticate(user=users["finance_officer"])
        res = client.post("/api/v1/billing/invoices/blank/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_invoice_from_jobs_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        customer = billing_api_setup["customer"]
        job = billing_api_setup["job"]

        payload = {
            "customer_id": str(customer.id),
            "job_ids": [str(job.id)],
            "invoice_date": "2026-03-01",
        }

        # 401
        res = client.post("/api/v1/billing/invoices/from-jobs/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post("/api/v1/billing/invoices/from-jobs/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201
        client.force_authenticate(user=users["finance_officer"])
        res = client.post("/api/v1/billing/invoices/from-jobs/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_invoice_monthly_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        company = billing_api_setup["company"]

        payload = {
            "company_id": str(company.id),
            "period_from": "2026-03-01",
            "period_to": "2026-03-31",
            "invoice_date": "2026-03-31",
        }

        # 401
        res = client.post("/api/v1/billing/invoices/monthly/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post("/api/v1/billing/invoices/monthly/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201 (returns empty list or created invoices)
        client.force_authenticate(user=users["finance_officer"])
        res = client.post("/api/v1/billing/invoices/monthly/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_invoice_rental_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        contract = billing_api_setup["contract"]
        branch = billing_api_setup["branch"]

        payload = {
            "contract_id": str(contract.id),
            "period_from": "2026-04-01",
            "period_to": "2026-04-30",
            "invoice_date": "2026-04-30",
            "branch_id": str(branch.id),
        }

        # 401
        res = client.post("/api/v1/billing/invoices/rental/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post("/api/v1/billing/invoices/rental/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201
        client.force_authenticate(user=users["finance_officer"])
        res = client.post("/api/v1/billing/invoices/rental/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_invoice_add_line_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        inv = billing_api_setup["draft_invoice"]

        payload = {
            "description": "Extra service line",
            "quantity": "1.00",
            "rate": "150.00",
            "charge_type": "other",
            "other_charge_label": "Extra service",
        }

        # 401
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/add-line/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/add-line/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201
        client.force_authenticate(user=users["finance_officer"])
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/add-line/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_invoice_set_discount_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        inv = billing_api_setup["draft_invoice"]
        line = billing_api_setup["invoice_line"]

        payload = {
            "line_id": str(line.id),
            "discount_amount": "25.00",
        }

        # 401
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/set-discount/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/set-discount/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["finance_officer"])
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/set-discount/", payload, format="json")
        assert res.status_code == status.HTTP_200_OK

    def test_invoice_balance_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        inv = billing_api_setup["draft_invoice"]

        # 401
        res = client.get(f"/api/v1/billing/invoices/{inv.id}/balance/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["dispatcher"])
        res = client.get(f"/api/v1/billing/invoices/{inv.id}/balance/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["ops_manager"])
        res = client.get(f"/api/v1/billing/invoices/{inv.id}/balance/")
        assert res.status_code == status.HTTP_200_OK

    def test_invoice_submit_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        inv = billing_api_setup["draft_invoice"]

        # 401
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/submit/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/submit/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["finance_officer"])
        res = client.post(f"/api/v1/billing/invoices/{inv.id}/submit/")
        assert res.status_code == status.HTTP_200_OK

    def test_invoice_cancel_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        customer = billing_api_setup["customer"]
        branch = billing_api_setup["branch"]

        # Create a fresh draft invoice to cancel
        inv_to_cancel = create_blank_invoice(
            customer=customer,
            branch=branch,
            billing_basis=BillingBasis.JOB,
            invoice_date=datetime.date(2026, 3, 1),
            user=users["finance_officer"],
        )

        # 401
        res = client.post(f"/api/v1/billing/invoices/{inv_to_cancel.id}/cancel/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post(f"/api/v1/billing/invoices/{inv_to_cancel.id}/cancel/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["finance_officer"])
        res = client.post(f"/api/v1/billing/invoices/{inv_to_cancel.id}/cancel/")
        assert res.status_code == status.HTTP_200_OK

    def test_notes_list(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]

        # 401
        res = client.get("/api/v1/billing/notes/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["dispatcher"])
        res = client.get("/api/v1/billing/notes/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["ops_manager"])
        res = client.get("/api/v1/billing/notes/")
        assert res.status_code == status.HTTP_200_OK

    def test_notes_retrieve(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        note = billing_api_setup["draft_note"]

        # 401
        res = client.get(f"/api/v1/billing/notes/{note.id}/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["dispatcher"])
        res = client.get(f"/api/v1/billing/notes/{note.id}/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["ops_manager"])
        res = client.get(f"/api/v1/billing/notes/{note.id}/")
        assert res.status_code == status.HTTP_200_OK

    def test_notes_create(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        approved_inv = billing_api_setup["approved_invoice"]

        payload = {
            "invoice_id": str(approved_inv.id),
            "note_type": NoteType.CREDIT,
            "amount": "50.00",
            "reason": "Test note creation",
        }

        # 401
        res = client.post("/api/v1/billing/notes/", payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 (ops_manager lacks notes:write)
        client.force_authenticate(user=users["ops_manager"])
        res = client.post("/api/v1/billing/notes/", payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 201
        client.force_authenticate(user=users["finance_officer"])
        res = client.post("/api/v1/billing/notes/", payload, format="json")
        assert res.status_code == status.HTTP_201_CREATED

    def test_notes_submit_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        note = billing_api_setup["draft_note"]

        # 401
        res = client.post(f"/api/v1/billing/notes/{note.id}/submit/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post(f"/api/v1/billing/notes/{note.id}/submit/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["finance_officer"])
        res = client.post(f"/api/v1/billing/notes/{note.id}/submit/")
        assert res.status_code == status.HTTP_200_OK

    def test_notes_cancel_action(self, billing_api_setup):
        client = APIClient()
        users = billing_api_setup["users"]
        approved_inv = billing_api_setup["approved_invoice"]

        # Fresh note to cancel
        note_to_cancel = create_note(
            invoice_id=approved_inv.id,
            note_type=NoteType.CREDIT,
            amount=Decimal("30.00"),
            reason="Cancel test",
            user=users["finance_officer"],
        )

        # 401
        res = client.post(f"/api/v1/billing/notes/{note_to_cancel.id}/cancel/")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        client.force_authenticate(user=users["ops_manager"])
        res = client.post(f"/api/v1/billing/notes/{note_to_cancel.id}/cancel/")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        client.force_authenticate(user=users["finance_officer"])
        res = client.post(f"/api/v1/billing/notes/{note_to_cancel.id}/cancel/")
        assert res.status_code == status.HTTP_200_OK
