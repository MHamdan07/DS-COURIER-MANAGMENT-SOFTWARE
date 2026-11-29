from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError
from apps.platform.models import Branch, Company, Currency, User
from apps.masterdata.models import City, Customer
from apps.courier.models import Parcel, ParcelStatus, PaymentStatus
from apps.lastmile.models import DeliveryRunsheet, RunsheetStatus
from apps.lastmile.services.runsheet_service import create_delivery_runsheet, dispatch_delivery_runsheet, record_item_delivery
from apps.cod.services.settlement import settle_rider_runsheet
from apps.cod.services.payout import generate_merchant_payout
from apps.finance.models import FinancialPosting


@pytest.mark.django_db
class TestCodSettlementAndPayout:

    @pytest.fixture(autouse=True)
    def setup_cod_data(self):
        self.currency = Currency.objects.create(code="PKR", name="Pakistani Rupee", symbol="Rs")
        self.company = Company.objects.create(name="Momentum Logistics", code="ML")
        self.city_lhe = City.objects.create(name="Lahore", code="LHE")
        self.branch = Branch.objects.create(company=self.company, name="Lahore Hub", code="LHE-01", city=self.city_lhe)
        self.rider = User.objects.create_user(username="rider_1", email="r1@momentum.com", branch=self.branch)
        self.cashier = User.objects.create_user(username="cashier_1", email="c1@momentum.com", branch=self.branch)
        self.merchant = Customer.objects.create(name="Sapphire Retail", company=self.company)

        self.p1 = Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch,
            destination_city=self.city_lhe,
            shipper=self.merchant,
            tracking_number="CN-COD-001",
            consignee_name="Amina Bibi",
            consignee_phone="03001112233",
            consignee_address="Johar Town, Lahore",
            actual_weight_kg=Decimal("1.000"),
            cod_amount=Decimal("5000.00"),
            delivery_fee=Decimal("200.00"),
            cod_fee=Decimal("100.00"),
            status=ParcelStatus.ARRIVED_HUB,
        )

    def test_cashier_settlement_and_merchant_gl_payout(self):
        rs = create_delivery_runsheet(self.company, self.branch, self.rider, ["CN-COD-001"])
        dispatch_delivery_runsheet(rs.id, self.rider)
        item = rs.items.get(parcel=self.p1)
        record_item_delivery(
            item.id,
            rider_user=self.rider,
            cash_collected=Decimal("5000.00"),
            receiver_signature="data:image/png;base64,AAAA",
        )

        # Cashier settles runsheet with PKR 500 shortage (received 4500)
        settle_res = settle_rider_runsheet(rs.id, self.cashier, Decimal("4500.00"))
        assert settle_res["expected_cash"] == 5000.0
        assert settle_res["shortage"] == 500.0

        self.p1.refresh_from_db()
        assert self.p1.payment_status == PaymentStatus.DEPOSITED

        # Re-settling must raise ValidationError
        with pytest.raises(ValidationError):
            settle_rider_runsheet(rs.id, self.cashier, Decimal("5000.00"))

        # Generate Merchant Payout & verify double-entry GL FinancialPosting
        payout = generate_merchant_payout(self.company, self.merchant, created_by=self.cashier)
        assert payout.gross_cod_amount == Decimal("5000.00")
        assert payout.net_payable_amount == Decimal("4700.00")
        assert payout.financial_posting_id is not None

        posting = FinancialPosting.objects.get(id=payout.financial_posting_id)
        assert posting.total_debit == Decimal("5000.00")
        assert posting.total_credit == Decimal("5000.00")
        assert posting.lines.count() == 3

        self.p1.refresh_from_db()
        assert self.p1.payment_status == PaymentStatus.REMITTED
