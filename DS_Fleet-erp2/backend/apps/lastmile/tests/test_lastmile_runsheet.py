from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError
from apps.platform.models import Company, Branch, User
from apps.masterdata.models import City, Customer
from apps.courier.models import Parcel, ParcelStatus, PaymentStatus
from apps.lastmile.models import DeliveryRunsheet, NDRReason, RunsheetStatus
from apps.lastmile.services.runsheet_service import (
    create_delivery_runsheet,
    dispatch_delivery_runsheet,
    record_item_delivery,
    record_item_ndr,
)


@pytest.mark.django_db
class TestLastMileRunsheet:

    @pytest.fixture(autouse=True)
    def setup_lastmile_data(self):
        self.company = Company.objects.create(name="Momentum Logistics", code="ML")
        self.city_lhe = City.objects.create(name="Lahore", code="LHE")
        self.branch_lhe = Branch.objects.create(company=self.company, name="Lahore Hub", code="LHE-01", city=self.city_lhe)
        self.rider = User.objects.create_user(username="rider_ali", email="ali@momentum.com", branch=self.branch_lhe)
        self.customer = Customer.objects.create(name="Khaadi Online", company=self.company)

        self.parcel_cod = Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch_lhe,
            destination_city=self.city_lhe,
            shipper=self.customer,
            tracking_number="CN-DRS-001",
            consignee_name="Zainab Raza",
            consignee_phone="03001112233",
            consignee_address="Gulberg III, Lahore",
            actual_weight_kg=Decimal("0.500"),
            cod_amount=Decimal("3500.00"),
            status=ParcelStatus.ARRIVED_HUB,
        )

        self.parcel_ndr = Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch_lhe,
            destination_city=self.city_lhe,
            shipper=self.customer,
            tracking_number="CN-DRS-002",
            consignee_name="Usman Tariq",
            consignee_phone="03214445566",
            consignee_address="DHA Phase 4, Lahore",
            actual_weight_kg=Decimal("1.000"),
            cod_amount=Decimal("2000.00"),
            status=ParcelStatus.ARRIVED_HUB,
            delivery_attempts=2,
        )

    def test_runsheet_create_dispatch_and_deliver_with_pod(self):
        runsheet = create_delivery_runsheet(
            company=self.company,
            branch=self.branch_lhe,
            rider=self.rider,
            tracking_numbers=["CN-DRS-001", "CN-DRS-002"],
            created_by=self.rider,
        )
        assert runsheet.total_assigned == 2
        assert runsheet.total_expected_cash == Decimal("5500.00")
        assert runsheet.status == RunsheetStatus.DRAFT

        dispatch_res = dispatch_delivery_runsheet(runsheet.id, dispatched_by=self.rider)
        assert dispatch_res["status"] == RunsheetStatus.DISPATCHED

        self.parcel_cod.refresh_from_db()
        assert self.parcel_cod.status == ParcelStatus.OUT_FOR_DELIVERY

        item_cod = runsheet.items.get(parcel=self.parcel_cod)
        del_res = record_item_delivery(
            item_id=item_cod.id,
            rider_user=self.rider,
            cash_collected=Decimal("3500.00"),
            receiver_name="Zainab Raza",
            receiver_signature="data:image/png;base64,iVBORw0KGgoAAAANSUhEUg==",
            latitude=Decimal("31.5203700"),
            longitude=Decimal("74.3587470"),
        )
        assert del_res["success"] is True
        self.parcel_cod.refresh_from_db()
        assert self.parcel_cod.status == ParcelStatus.DELIVERED
        assert self.parcel_cod.payment_status == PaymentStatus.COLLECTED

    def test_ndr_triggers_rto_on_third_attempt(self):
        runsheet = create_delivery_runsheet(
            company=self.company,
            branch=self.branch_lhe,
            rider=self.rider,
            tracking_numbers=["CN-DRS-002"],
            created_by=self.rider,
        )
        dispatch_delivery_runsheet(runsheet.id, dispatched_by=self.rider)
        item_ndr = runsheet.items.get(parcel=self.parcel_ndr)

        ndr_res = record_item_ndr(
            item_id=item_ndr.id,
            rider_user=self.rider,
            ndr_reason=NDRReason.CUSTOMER_UNAVAILABLE,
            ndr_notes="Phone switched off at gate",
            latitude=Decimal("31.4700000"),
            longitude=Decimal("74.3700000"),
        )
        assert ndr_res["rto_triggered"] is True
        self.parcel_ndr.refresh_from_db()
        assert self.parcel_ndr.status == ParcelStatus.RETURNED_RTO
        assert self.parcel_ndr.delivery_attempts == 3

    def test_cash_shortage_at_delivery_rejected(self):
        runsheet = create_delivery_runsheet(
            company=self.company,
            branch=self.branch_lhe,
            rider=self.rider,
            tracking_numbers=["CN-DRS-001"],
        )
        dispatch_delivery_runsheet(runsheet.id)
        item_cod = runsheet.items.get(parcel=self.parcel_cod)

        with pytest.raises(ValidationError):
            record_item_delivery(
                item_id=item_cod.id,
                cash_collected=Decimal("1000.00"),
                receiver_signature="data:image/png;base64,AAAA",
            )
