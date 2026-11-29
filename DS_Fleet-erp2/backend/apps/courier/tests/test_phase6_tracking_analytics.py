from decimal import Decimal
import pytest
from rest_framework.test import APIClient
from apps.platform.models import Branch, Company, User
from apps.masterdata.models import City, Customer
from apps.courier.models import Parcel, ParcelStatus
from apps.courier.tasks.notifications import build_out_for_delivery_message


@pytest.mark.django_db
class TestPhase6PublicTrackingAndAnalytics:

    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.client = APIClient()
        self.company = Company.objects.create(name="Momentum Logistics", code="ML")
        self.city = City.objects.create(name="Lahore", code="LHE")
        self.branch = Branch.objects.create(company=self.company, name="Lahore Hub", code="LHE-01", city=self.city)
        self.user = User.objects.create_user(username="ops_mgr", email="ops@momentum.com", branch=self.branch)
        self.customer = Customer.objects.create(name="J. Fragrances", company=self.company)

        Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch,
            destination_city=self.city,
            shipper=self.customer,
            tracking_number="CN-PUB-001",
            consignee_name="Hassan Ali",
            consignee_phone="03001234567",
            consignee_address="DHA Phase 2, Lahore",
            actual_weight_kg=Decimal("0.500"),
            cod_amount=Decimal("4200.00"),
            status=ParcelStatus.DELIVERED,
            delivery_attempts=1,
        )
        Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch,
            destination_city=self.city,
            shipper=self.customer,
            tracking_number="CN-PUB-002",
            consignee_name="Nadia Khan",
            consignee_phone="03219876543",
            consignee_address="Model Town, Lahore",
            actual_weight_kg=Decimal("0.500"),
            cod_amount=Decimal("1800.00"),
            status=ParcelStatus.RETURNED_RTO,
            delivery_attempts=3,
        )

    def test_public_tracking_without_auth(self):
        """Unauthenticated user can track parcel by CN number."""
        resp = self.client.get("/api/v1/courier/track/CN-PUB-001/")
        assert resp.status_code == 200
        assert resp.data["tracking_number"] == "CN-PUB-001"
        assert resp.data["status"] == ParcelStatus.DELIVERED

    def test_courier_analytics_kpis(self):
        """Analytics endpoint returns accurate DSR%, FADR%, and RTO%."""
        self.client.force_authenticate(user=self.user)
        resp = self.client.get("/api/v1/courier/analytics/")
        assert resp.status_code == 200
        assert resp.data["total_dispatched"] == 2
        assert resp.data["total_delivered"] == 1
        assert resp.data["dsr_percent"] == 50.0
        assert resp.data["fadr_percent"] == 50.0
        assert resp.data["rto_percent"] == 50.0

    def test_notification_message_format(self):
        msg = build_out_for_delivery_message(
            tracking_number="CN-PUB-001",
            consignee_name="Hassan Ali",
            merchant_name="J. Fragrances",
            rider_name="Kamran",
            rider_phone="03005556677",
            cod_amount=Decimal("4200.00"),
        )
        assert "CN-PUB-001" in msg
        assert "Kamran" in msg
        assert "PKR 4,200" in msg
