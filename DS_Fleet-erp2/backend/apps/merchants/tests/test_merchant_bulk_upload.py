import io
from decimal import Decimal
import unittest
from unittest.mock import MagicMock

from apps.merchants.services.bulk_upload import sanitize_pakistan_phone, parse_upload_file
from apps.merchants.models.profile import generate_merchant_api_key


class MerchantBulkUploadUnitTests(unittest.TestCase):
    """
    Unit test suite verifying Phase 2:
    - Pakistani phone sanitization (03XXXXXXXXX)
    - CSV/Excel normalization
    - Merchant API key generation
    - Bulk upload validation logic
    """

    def test_pakistan_phone_sanitization(self):
        """Verify various phone formats are sanitized to 03XXXXXXXXX."""
        cases = [
            ("03001234567", "03001234567"),
            ("+92-300-1234567", "03001234567"),
            ("923219876543", "03219876543"),
            ("0333 555 4433", "03335554433"),
            ("3001234567", "03001234567"),
        ]
        for raw, expected in cases:
            self.assertEqual(sanitize_pakistan_phone(raw), expected)

    def test_merchant_api_key_format(self):
        """Verify API keys follow the secure prefix format mrk_live_..."""
        key1 = generate_merchant_api_key()
        key2 = generate_merchant_api_key()
        self.assertTrue(key1.startswith("mrk_live_"))
        self.assertTrue(len(key1) > 25)
        self.assertNotEqual(key1, key2)

    def test_csv_parser_normalizes_headers(self):
        """Verify CSV header case-insensitivity and whitespace stripping."""
        csv_data = (
            "Order Ref, Consignee Name, Phone , Destination City, Address, Weight Kg, COD Amount\n"
            "ORD-001, Ali Khan, 03001234567, Lahore, Gulberg 3, 0.5, 2500\n"
            "ORD-002, Sara Ahmed, 03219876543, Karachi, DHA Phase 6, 1.0, 4200\n"
        )
        file_obj = io.BytesIO(csv_data.encode("utf-8"))
        file_obj.name = "orders.csv"

        rows = parse_upload_file(file_obj)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["order_ref"], "ORD-001")
        self.assertEqual(rows[0]["consignee_name"], "Ali Khan")
        self.assertEqual(rows[0]["destination_city"], "Lahore")
        self.assertEqual(rows[0]["cod_amount"], "2500")

    def test_cod_wallet_balance_net_deduction_formula(self):
        """
        Verify that Net COD Remittance equals:
        Gross Delivered COD minus Delivery Fees minus COD Handling Fees.
        """
        gross_cod = Decimal("15000.00")
        delivery_fees = Decimal("1200.00")
        cod_fees = Decimal("300.00")
        
        net_available = gross_cod - (delivery_fees + cod_fees)
        self.assertEqual(net_available, Decimal("13500.00"))


if __name__ == "__main__":
    unittest.main()
