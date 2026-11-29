import io
from decimal import Decimal
import unittest
from unittest.mock import MagicMock

# Import core domain services
from apps.courier.services.tariff import calculate_parcel_quote
from apps.courier.services.label import generate_thermal_label_pdf


class CourierBookingUnitTests(unittest.TestCase):
    """
    Unit test suite verifying Phase 1:
    - Volumetric weight calculation formula (L * W * H / 5000)
    - Chargeable weight resolution
    - Dynamic tariff pricing quote logic
    - 4x6" Thermal Label PDF generation
    """

    def test_volumetric_weight_greater_than_actual(self):
        """
        Verify that when a large lightweight box is shipped, volumetric weight takes precedence.
        Box: 50cm x 40cm x 30cm = 60,000 / 5000 = 12.0 kg
        Actual weight: 3.5 kg
        Expected chargeable weight: 12.0 kg
        """
        quote = calculate_parcel_quote(
            company_id=None,
            origin_city_id=None,
            destination_city_id=None,
            actual_weight_kg=Decimal("3.500"),
            length_cm=Decimal("50.0"),
            width_cm=Decimal("40.0"),
            height_cm=Decimal("30.0"),
            cod_amount=Decimal("0.00"),
        )
        self.assertEqual(quote["volumetric_weight_kg"], 12.0)
        self.assertEqual(quote["chargeable_weight_kg"], 12.0)

    def test_actual_weight_greater_than_volumetric(self):
        """
        Verify that when a compact heavy box is shipped, dead weight takes precedence.
        Box: 10cm x 10cm x 10cm = 1,000 / 5000 = 0.2 kg
        Actual weight: 4.5 kg
        Expected chargeable weight: 4.5 kg
        """
        quote = calculate_parcel_quote(
            company_id=None,
            origin_city_id=None,
            destination_city_id=None,
            actual_weight_kg=Decimal("4.500"),
            length_cm=Decimal("10.0"),
            width_cm=Decimal("10.0"),
            height_cm=Decimal("10.0"),
            cod_amount=Decimal("0.00"),
        )
        self.assertEqual(quote["volumetric_weight_kg"], 0.2)
        self.assertEqual(quote["chargeable_weight_kg"], 4.5)

    def test_tariff_pricing_and_cod_fee_calculation(self):
        """
        Verify standard pricing tiers:
        Base delivery fee (up to 0.5kg) = PKR 220
        Incremental rate = PKR 80 per kg
        Package: 1.8 kg chargeable weight -> Extra = 1.3 kg -> Ceil = 2 kg -> 220 + (2 * 80) = PKR 380
        COD: PKR 5,000 * 2% = PKR 100
        Total: 380 + 100 = PKR 480
        """
        quote = calculate_parcel_quote(
            company_id=None,
            origin_city_id="city-1",
            destination_city_id="city-2",  # Inter-city
            actual_weight_kg=Decimal("1.800"),
            length_cm=Decimal("15.0"),
            width_cm=Decimal("15.0"),
            height_cm=Decimal("10.0"),
            cod_amount=Decimal("5000.00"),
        )
        self.assertEqual(quote["delivery_fee"], 380.0)
        self.assertEqual(quote["cod_fee"], 100.0)
        self.assertEqual(quote["total_charges"], 480.0)

    def test_thermal_shipping_label_pdf_stream(self):
        """
        Verify that the label generator creates a valid 4x6 inch PDF byte stream.
        """
        # Mock parcel instance
        mock_parcel = MagicMock()
        mock_parcel.tracking_number = "CN-2026-984210"
        mock_parcel.origin_branch.name = "Lahore Main Hub"
        mock_parcel.destination_city.name = "Karachi"
        mock_parcel.cod_amount = Decimal("3500.00")
        mock_parcel.consignee_name = "Tariq Mahmood"
        mock_parcel.consignee_phone = "03001234567"
        mock_parcel.consignee_address = "House 14, Street 2, Gulshan-e-Iqbal Block 13-D"
        mock_parcel.shipper.name = "Outfitters Express"
        mock_parcel.pieces = 1
        mock_parcel.chargeable_weight_kg = Decimal("1.200")
        mock_parcel.merchant_reference_no = "ORD-7894"
        mock_parcel.special_instructions = "Handle with Care"

        pdf_bytes = generate_thermal_label_pdf(mock_parcel)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(len(pdf_bytes) > 500)
        # PDF files always start with %PDF
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
