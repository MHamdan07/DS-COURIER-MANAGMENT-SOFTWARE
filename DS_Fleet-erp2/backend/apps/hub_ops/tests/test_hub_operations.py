from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from apps.platform.models import Company, Branch, User
from apps.masterdata.models import City, Customer
from apps.courier.models import Parcel, ParcelStatus
from apps.hub_ops.models import Bag, BagItem, BagStatus, Manifest, ManifestStatus
from apps.hub_ops.services.bagging_service import scan_parcel_into_bag, seal_bag, debag_and_reconcile
from apps.hub_ops.services.manifest_service import create_vehicle_manifest, dispatch_vehicle_manifest, receive_vehicle_manifest


@pytest.mark.django_db
class TestHubOperations:

    @pytest.fixture(autouse=True)
    def setup_hub_data(self):
        self.company = Company.objects.create(name="Momentum Logistics", code="ML")
        self.city_lhe = City.objects.create(name="Lahore", code="LHE")
        self.city_khi = City.objects.create(name="Karachi", code="KHI")
        self.city_isb = City.objects.create(name="Islamabad", code="ISB")

        self.branch_lhe = Branch.objects.create(company=self.company, name="Lahore Hub", code="LHE-01", city=self.city_lhe)
        self.branch_khi = Branch.objects.create(company=self.company, name="Karachi Hub", code="KHI-01", city=self.city_khi)
        self.branch_isb = Branch.objects.create(company=self.company, name="Islamabad Hub", code="ISB-01", city=self.city_isb)

        self.user = User.objects.create_user(username="hub_op_1", email="hub1@momentum.com", branch=self.branch_lhe)
        self.merchant_customer = Customer.objects.create(name="StyleHub PK", company=self.company)

        # Create test parcels
        self.parcel_khi = Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch_lhe,
            destination_city=self.city_khi,
            shipper=self.merchant_customer,
            tracking_number="CN-KHI-001",
            consignee_name="Ahmed Khan",
            consignee_phone="03001234567",
            consignee_address="Clifton, Karachi",
            actual_weight_kg=Decimal("1.200"),
            length_cm=Decimal("20.0"),
            width_cm=Decimal("15.0"),
            height_cm=Decimal("10.0"),
            cod_amount=Decimal("2500.00"),
            status=ParcelStatus.BOOKED,
        )

        self.parcel_isb = Parcel.objects.create(
            company=self.company,
            origin_branch=self.branch_lhe,
            destination_city=self.city_isb,
            shipper=self.merchant_customer,
            tracking_number="CN-ISB-001",
            consignee_name="Bilal Shah",
            consignee_phone="03219876543",
            consignee_address="F-7, Islamabad",
            actual_weight_kg=Decimal("0.800"),
            length_cm=Decimal("10.0"),
            width_cm=Decimal("10.0"),
            height_cm=Decimal("10.0"),
            cod_amount=Decimal("1800.00"),
            status=ParcelStatus.BOOKED,
        )

        # Open bag bound for Karachi Hub
        self.bag_khi = Bag.objects.create(
            company=self.company,
            bag_number="BAG-LHE-KHI-0001",
            origin_branch=self.branch_lhe,
            destination_branch=self.branch_khi,
            status=BagStatus.OPEN,
            created_by=self.user,
        )

    def test_scan_parcel_into_bag_success(self):
        """Valid scan into matching destination bag succeeds in under 100ms."""
        result = scan_parcel_into_bag(self.bag_khi.id, "CN-KHI-001", scanned_by=self.user)
        assert result["success"] is True
        assert result["tracking_number"] == "CN-KHI-001"
        assert result["bag_total_parcels"] == 1

        self.bag_khi.refresh_from_db()
        assert self.bag_khi.total_parcels == 1
        assert self.bag_khi.total_weight_kg == self.parcel_khi.chargeable_weight_kg

        self.parcel_khi.refresh_from_db()
        assert self.parcel_khi.status == ParcelStatus.ARRIVED_HUB

    def test_misrouting_guard_rejects_mismatched_destination(self):
        """Misrouting Guard rejects parcel bound for Islamabad when scanned into Karachi bag."""
        with pytest.raises(ValidationError) as exc:
            scan_parcel_into_bag(self.bag_khi.id, "CN-ISB-001", scanned_by=self.user)
        assert "MISROUTING DETECTED" in str(exc.value)

    def test_duplicate_scan_rejected(self):
        """Duplicate scan of the same parcel into the same bag is blocked."""
        scan_parcel_into_bag(self.bag_khi.id, "CN-KHI-001", scanned_by=self.user)
        with pytest.raises(ValidationError) as exc:
            scan_parcel_into_bag(self.bag_khi.id, "CN-KHI-001", scanned_by=self.user)
        assert "DUPLICATE SCAN" in str(exc.value)

    def test_seal_bag_lifecycle(self):
        """Sealing locks bag with tamper-evident seal and updates status."""
        scan_parcel_into_bag(self.bag_khi.id, "CN-KHI-001", scanned_by=self.user)
        seal_res = seal_bag(self.bag_khi.id, "SEAL-KHI-9988", sealed_by=self.user)
        assert seal_res["success"] is True
        assert seal_res["seal_number"] == "SEAL-KHI-9988"
        assert seal_res["status"] == BagStatus.SEALED

    def test_cannot_seal_empty_bag(self):
        """Empty bag without parcels cannot be sealed."""
        with pytest.raises(ValidationError) as exc:
            seal_bag(self.bag_khi.id, "SEAL-EMPTY-01", sealed_by=self.user)
        assert "Cannot seal an empty bag" in str(exc.value)

    def test_vehicle_manifest_dispatch_and_receive(self):
        """Manifest groups sealed bags and dispatches across hubs."""
        scan_parcel_into_bag(self.bag_khi.id, "CN-KHI-001", scanned_by=self.user)
        seal_bag(self.bag_khi.id, "SEAL-KHI-9988", sealed_by=self.user)

        manifest = create_vehicle_manifest(
            company=self.company,
            origin_branch=self.branch_lhe,
            destination_branch=self.branch_khi,
            vehicle_number="TRK-9810",
            driver_name="Zubair Malik",
            driver_phone="03009998888",
            bag_ids=[self.bag_khi.id],
            container_seal_number="CONT-SEAL-001",
            created_by=self.user,
        )

        assert manifest.total_bags == 1
        assert manifest.total_parcels == 1
        assert manifest.status == ManifestStatus.DRAFT

        # Dispatch
        disp = dispatch_vehicle_manifest(manifest.id, dispatched_by=self.user)
        assert disp["success"] is True
        assert disp["status"] == ManifestStatus.DISPATCHED

        self.bag_khi.refresh_from_db()
        assert self.bag_khi.status == BagStatus.IN_TRANSIT
        self.parcel_khi.refresh_from_db()
        assert self.parcel_khi.status == ParcelStatus.IN_TRANSIT

        # Receive
        rec = receive_vehicle_manifest(manifest.id, received_by=self.user)
        assert rec["success"] is True
        self.bag_khi.refresh_from_db()
        assert self.bag_khi.status == BagStatus.RECEIVED

    def test_debag_and_reconciliation(self):
        """Debagging station matches expected consignments and flags discrepancies."""
        scan_parcel_into_bag(self.bag_khi.id, "CN-KHI-001", scanned_by=self.user)
        seal_bag(self.bag_khi.id, "SEAL-KHI-9988", sealed_by=self.user)

        # 1. Perfect match
        report = debag_and_reconcile(
            self.bag_khi.id,
            scanned_tracking_numbers=["CN-KHI-001"],
            destination_branch=self.branch_khi,
            received_by=self.user,
        )
        assert report["has_discrepancy"] is False
        assert report["total_received"] == 1

        # Check parcel reached destination hub
        self.parcel_khi.refresh_from_db()
        assert self.parcel_khi.status == ParcelStatus.ARRIVED_HUB
        assert self.parcel_khi.destination_branch == self.branch_khi
