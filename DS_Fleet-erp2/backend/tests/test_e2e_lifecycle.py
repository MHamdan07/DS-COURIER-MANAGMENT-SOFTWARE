import datetime
from decimal import Decimal
import pytest
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.analytics.services import get_vehicle_pnl, refresh_analytics
from apps.billing.models import InvoiceStatus
from apps.billing.services import create_invoice_from_jobs, submit_invoice
from apps.costs.models import ExpenseCategory, ExpenseStatus, FuelStatus
from apps.costs.services import (
    create_expense,
    create_fuel_transaction,
    submit_expense,
    submit_fuel_transaction,
)
from apps.finance.models import (
    FinancialPosting,
    FinancialPostingStatus,
    GLAccount,
    GLAccountType,
    PostingRule,
)
from apps.finance.services import generate_posting
from apps.masterdata.models import Location, Route, VehicleType
from apps.masterdata.tests.factories import (
    CustomerFactory,
    DriverFactory,
    LocationFactory,
    RouteFactory,
    VehicleFactory,
    VendorFactory,
)
from apps.operations.models import (
    JobCharge,
    ReadingSource,
    Trip,
    TripReading,
    TripReadingType,
    TripStatus,
)
from apps.operations.services import (
    confirm_dispatch,
    create_rrr,
    mark_job_ready,
    plan_dispatch,
    record_trip_reading,
    submit_rrr,
    transition_trip_status,
)
from apps.platform.models import (
    Branch,
    Company,
    Currency,
    FinancialPeriod,
    NumberSequence,
    User,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, CurrencyFactory, UserFactory


@pytest.mark.django_db
class TestEndToEndLifecycle(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory(code="MOM")
        cls.branch = BranchFactory(company=cls.company, code="DXB")
        cls.currency = cls.company.base_currency or CurrencyFactory(code="AED")

        cls.admin_user = UserFactory()
        cls.admin_user.is_superuser = True
        cls.admin_user.save()

        cls.regular_user = UserFactory()
        cls.regular_user.is_superuser = False
        cls.regular_user.save()

        today = timezone.now().date()
        cls.today = today
        cls.period = FinancialPeriod.objects.create(
            company=cls.company,
            fiscal_year=today.year,
            period_no=today.month,
            start_date=datetime.date(today.year, 1, 1),
            end_date=datetime.date(today.year, 12, 31),
            status="open",
        )

        cls.customer = CustomerFactory(
            company=cls.company,
            owner_branch=cls.branch,
            currency=cls.currency,
            credit_limit=Decimal("100000.00"),
            oracle_customer_ref="ORA-CUST-E2E",
        )

        cls.fuel_vendor = VendorFactory(
            company=cls.company,
            vendor_type="fuel",
            oracle_vendor_ref="ORA-FUEL-E2E",
        )

        cls.loc_pickup = LocationFactory(
            company=cls.company,
            branch=cls.branch,
            name="Jebel Ali Port",
            location_type="pickup",
        )
        cls.loc_dest = LocationFactory(
            company=cls.company,
            branch=cls.branch,
            name="Al Quoz Warehouse",
            location_type="delivery",
        )
        cls.route = RouteFactory(
            company=cls.company,
            route_code="RT-JA-AQ",
            name="Jebel Ali to Al Quoz",
            origin_location=cls.loc_pickup,
            destination_location=cls.loc_dest,
            standard_distance_km=Decimal("45.0"),
            standard_duration_hours=Decimal("1.5"),
        )

        cls.vtype = VehicleType.objects.create(
            code="FLATBED",
            name="Flatbed Trailer",
            category="trailer",
        )
        cls.vehicle = VehicleFactory(
            company=cls.company,
            home_branch=cls.branch,
            unit_no="TRK-101",
            current_status="available",
            current_odometer_km=Decimal("10000.0"),
        )
        cls.driver = DriverFactory(
            company=cls.company,
            home_branch=cls.branch,
            status="active",
        )

        cls.expense_cat = ExpenseCategory.objects.create(
            company=cls.company,
            code="TOLL",
            name="Tolls & Motorway Fees",
            requires_receipt=False,
            is_approved_category=True,
            status="active",
        )

        # Number Sequences
        NumberSequence.objects.create(
            company=cls.company,
            branch=None,
            document_type="posting",
            fiscal_year=today.year,
            prefix="JV",
            padding=6,
            reset_policy="yearly",
            next_number=1,
        )
        for doc_type in ["rrr", "job", "dispatch", "trip", "invoice", "expense", "fuel", "advance"]:
            NumberSequence.objects.create(
                company=cls.company,
                branch=cls.branch,
                document_type=doc_type,
                fiscal_year=today.year,
                prefix=f"DXB-{doc_type.upper()[:3]}",
                padding=4,
                reset_policy="yearly",
                next_number=1,
            )

        # GL Accounts and Posting Rules
        cls.gl_ar = GLAccount.objects.create(company=cls.company, account_code="1100", name="AR", account_type=GLAccountType.ASSET, oracle_ref="GL-1100")
        cls.gl_ap = GLAccount.objects.create(company=cls.company, account_code="2100", name="AP", account_type=GLAccountType.LIABILITY, oracle_ref="GL-2100")
        cls.gl_rev = GLAccount.objects.create(company=cls.company, account_code="4100", name="Freight Rev", account_type=GLAccountType.REVENUE, oracle_ref="GL-4100")
        cls.gl_fuel = GLAccount.objects.create(company=cls.company, account_code="5100", name="Fuel Exp", account_type=GLAccountType.EXPENSE, oracle_ref="GL-5100")
        cls.gl_exp = GLAccount.objects.create(company=cls.company, account_code="5200", name="Trip Exp", account_type=GLAccountType.EXPENSE, oracle_ref="GL-5200")

        PostingRule.objects.create(company=cls.company, event_type="invoice_revenue", charge_type="freight", debit_gl_account=cls.gl_ar, credit_gl_account=cls.gl_rev)
        PostingRule.objects.create(company=cls.company, event_type="fuel", debit_gl_account=cls.gl_fuel, credit_gl_account=cls.gl_ap)
        PostingRule.objects.create(company=cls.company, event_type="expense", debit_gl_account=cls.gl_exp, credit_gl_account=cls.gl_ap)

    def test_full_business_lifecycle(self):
        """
        Full lifecycle test:
        RRR -> auto-approve -> Job with rate charge -> Dispatch -> Confirm
        -> Trip readings and all statuses -> Fuel + Expense approved
        -> Invoice approved -> Postings pending and balanced
        -> Trip financially closed -> Analytics refresh updates Vehicle P&L
        -> fuel_cost matches manual sum
        -> Executive dashboard permissions enforced.
        """
        # 1. RRR Creation & Submission (Auto-approved -> Job Created)
        rrr = create_rrr(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            pickup_location=self.loc_pickup,
            destination_location=self.loc_dest,
            required_at=timezone.now() + datetime.timedelta(days=1),
            lines_data=[{"vehicle_type_id": str(self.vtype.id), "quantity": 1}],
            user=self.admin_user,
        )
        assert rrr.lines.count() == 1

        submit_rrr(rrr, user=self.admin_user)
        rrr.refresh_from_db()
        assert rrr.jobs.count() == 1
        job = rrr.jobs.first()

        # 2. Add rate charge to Job
        JobCharge.objects.create(
            job=job,
            charge_type="freight",
            rate=Decimal("4500.00"),
            quantity=Decimal("1.00"),
            amount=Decimal("4500.00"),
        )
        job = mark_job_ready(job.id, user=self.admin_user)
        assert job.status == "ready"

        # 3. Plan & Confirm Dispatch -> Trip created
        dispatch = plan_dispatch(
            job=job,
            vehicle=self.vehicle,
            driver=self.driver,
            planned_departure_at=timezone.now(),
            user=self.admin_user,
        )
        trip = confirm_dispatch(dispatch, user=self.admin_user)
        assert trip.status == TripStatus.DISPATCHED

        # 4. Trip readings & transitions
        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.START_ODOMETER,
            value=Decimal("10000.00"),
            source=ReadingSource.MANUAL,
            user=self.admin_user,
        )
        now = timezone.now()
        trip = transition_trip_status(trip, TripStatus.STARTED, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.STARTED

        trip = transition_trip_status(trip, TripStatus.IN_TRANSIT, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.IN_TRANSIT

        trip = transition_trip_status(trip, TripStatus.ARRIVED, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.ARRIVED

        trip = transition_trip_status(trip, TripStatus.DELIVERED, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.DELIVERED

        record_trip_reading(
            trip=trip,
            reading_type=TripReadingType.END_ODOMETER,
            value=Decimal("10500.00"),
            source=ReadingSource.MANUAL,
            user=self.admin_user,
        )
        trip = transition_trip_status(trip, TripStatus.RETURN_CLOSED, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.RETURN_CLOSED

        trip = transition_trip_status(trip, TripStatus.VERIFIED, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.VERIFIED

        # 5. Fuel & Expense approval
        fuel_tx = create_fuel_transaction(
            company_id=self.company.id,
            branch_id=self.branch.id,
            vehicle_id=self.vehicle.id,
            driver_id=self.driver.id,
            trip_id=trip.id,
            vendor_id=self.fuel_vendor.id,
            transacted_at=now,
            litres=Decimal("150.00"),
            rate_per_litre=Decimal("3.00"),
            user=self.admin_user,
        )
        submit_fuel_transaction(fuel_tx.id, user=self.admin_user)
        fuel_tx.refresh_from_db()
        assert fuel_tx.status == FuelStatus.APPROVED

        exp = create_expense(
            company_id=self.company.id,
            branch_id=self.branch.id,
            expense_category_id=self.expense_cat.id,
            vehicle_id=self.vehicle.id,
            driver_id=self.driver.id,
            trip_id=trip.id,
            expense_date=self.today,
            amount=Decimal("200.00"),
            user=self.admin_user,
        )
        submit_expense(exp.id, user=self.admin_user)
        exp.refresh_from_db()
        assert exp.status == ExpenseStatus.APPROVED

        # 6. Invoice from Job & Approval
        job.refresh_from_db()
        invoice = create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job.id],
            user=self.admin_user,
        )
        submit_invoice(invoice.id, user=self.admin_user)
        invoice.refresh_from_db()
        assert invoice.status == InvoiceStatus.APPROVED

        # 7. Verify Financial Postings (pending & balanced)
        generate_posting("invoice", invoice.id)
        generate_posting("fuel", fuel_tx.id)
        generate_posting("expense", exp.id)

        postings = FinancialPosting.objects.filter(company=self.company)
        assert postings.filter(source_type="invoice").exists()
        assert postings.filter(source_type="fuel").exists()
        assert postings.filter(source_type="expense").exists()

        for p in postings:
            assert p.status == FinancialPostingStatus.PENDING
            lines = p.lines.all()
            assert lines.count() > 0
            debits = sum(line.debit for line in lines)
            credits = sum(line.credit for line in lines)
            assert debits == credits, f"Posting {p.posting_no} unbalanced: Dr {debits} != Cr {credits}"

        # 8. Trip Financially Closed
        trip = Trip.objects.select_related("job").get(id=trip.id)
        trip = transition_trip_status(trip, TripStatus.FINANCIALLY_CLOSED, occurred_at=now, user=self.admin_user)
        assert trip.status == TripStatus.FINANCIALLY_CLOSED

        # 9. Analytics Refresh & Vehicle P&L Verification
        refresh_analytics(self.company, self.period)
        pnl = get_vehicle_pnl(self.company, self.period, vehicle=self.vehicle)
        assert len(pnl) == 1
        pnl_row = pnl[0]

        # Revenue matches invoice line charge
        assert pnl_row["total_revenue"] == Decimal("4500.00")

        # fuel_cost on vehicle P&L equals manual sum of approved fuel (150 * 3.00 = 450.00)
        expected_fuel_sum = Decimal("150.00") * Decimal("3.00")
        assert pnl_row["fuel_cost"] == expected_fuel_sum
        assert pnl_row["fuel_cost"] == Decimal("450.00")

        # 10. Executive Dashboard Security (403 without analytics:executive)
        client = APIClient()
        url = f"/api/v1/analytics/executive-dashboard/?financial_period_id={self.period.id}"

        # Unauthorized user
        client.force_authenticate(user=self.regular_user)
        res_unauth = client.get(url)
        assert res_unauth.status_code == 403

        # Authorized user
        client.force_authenticate(user=self.admin_user)
        res_auth = client.get(url)
        assert res_auth.status_code == 200
        assert "revenue" in res_auth.data
        assert "vehicle_pnl_totals" in res_auth.data
        assert "fuel_consumption" in res_auth.data
