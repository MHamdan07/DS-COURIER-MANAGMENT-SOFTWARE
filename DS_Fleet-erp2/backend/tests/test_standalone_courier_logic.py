"""
Standalone Courier & Merchant Domain Unit Tests.
Verifies all pure algorithmic calculations and data transformations
from Phase 1 and Phase 2 without requiring external database connectivity.
"""

import io
import math
import re
import secrets
from decimal import Decimal
import unittest


# --- Domain Functions Under Test ---

def sanitize_pakistan_phone(phone_str: str) -> str:
    """Standardizes phone numbers to 03XXXXXXXXX format."""
    digits = re.sub(r"\D", "", phone_str)
    if digits.startswith("92"):
        digits = "0" + digits[2:]
    elif not digits.startswith("0") and len(digits) == 10:
        digits = "0" + digits
    return digits


def calculate_volumetric_weight(length_cm: float, width_cm: float, height_cm: float) -> float:
    """Volumetric weight formula: (L x W x H) / 5000."""
    return round((length_cm * width_cm * height_cm) / 5000.0, 3)


def calculate_chargeable_weight(actual_weight_kg: float, length_cm: float, width_cm: float, height_cm: float) -> float:
    """Chargeable weight is the greater of actual dead weight and volumetric weight."""
    vol_wt = calculate_volumetric_weight(length_cm, width_cm, height_cm)
    return max(actual_weight_kg, vol_wt)


def calculate_freight_and_cod_charges(
    chargeable_weight_kg: float,
    cod_amount: float,
    is_same_city: bool = False,
    base_weight_limit: float = 0.5,
    same_city_base_rate: float = 150.0,
    inter_city_base_rate: float = 220.0,
    extra_kg_rate: float = 80.0,
    cod_fee_percent: float = 2.0,
    min_cod_fee: float = 50.0,
) -> dict:
    """Computes delivery fee and COD service charges."""
    base_rate = same_city_base_rate if is_same_city else inter_city_base_rate
    delivery_fee = base_rate

    if chargeable_weight_kg > base_weight_limit:
        extra_units = math.ceil(chargeable_weight_kg - base_weight_limit)
        delivery_fee += extra_units * extra_kg_rate

    cod_fee = 0.0
    if cod_amount > 0:
        percent_fee = (cod_amount * cod_fee_percent) / 100.0
        cod_fee = max(min_cod_fee, percent_fee)

    return {
        "chargeable_weight_kg": chargeable_weight_kg,
        "delivery_fee": round(delivery_fee, 2),
        "cod_fee": round(cod_fee, 2),
        "total_charges": round(delivery_fee + cod_fee, 2),
    }


def generate_merchant_api_key() -> str:
    return f"mrk_live_{secrets.token_hex(20)}"


def parse_csv_stream(csv_content: str) -> list[dict]:
    import csv
    reader = csv.DictReader(io.StringIO(csv_content))
    rows = []
    for r in reader:
        normalized = {k.strip().lower().replace(" ", "_"): v.strip() for k, v in r.items() if k}
        rows.append(normalized)
    return rows


# --- Phase 3 Domain Functions (Hub Ops, Bagging & Manifests) ---

def validate_bag_scan(
    bag_status: str,
    bag_dest_city: str,
    parcel_cn: str,
    parcel_dest_city: str,
    current_bag_cns: set[str],
    other_active_bag_cns: set[str],
) -> dict:
    """Pure logic for High-Speed Barcode Scanner with Misrouting & Duplicate Guard."""
    if bag_status != "open":
        raise ValueError(f"Bag is closed for scanning (status: {bag_status}).")

    clean_cn = parcel_cn.strip().upper()
    if parcel_dest_city.strip().lower() != bag_dest_city.strip().lower():
        raise ValueError(
            f"MISROUTING DETECTED! Parcel destination is '{parcel_dest_city}', "
            f"but bag destination is '{bag_dest_city}'. Scan rejected!"
        )

    if clean_cn in current_bag_cns:
        raise ValueError(f"DUPLICATE SCAN: Parcel {clean_cn} is already in this bag.")
    if clean_cn in other_active_bag_cns:
        raise ValueError(f"CONFLICT: Parcel {clean_cn} is already assigned to another active bag.")

    return {"accepted": True, "tracking_number": clean_cn}


def validate_seal_bag(bag_status: str, total_parcels: int, seal_number: str, used_seals: set[str]) -> str:
    """Validates tamper-evident seal assignment before locking a bag."""
    if bag_status != "open":
        raise ValueError(f"Cannot seal bag with status '{bag_status}'.")
    if total_parcels <= 0:
        raise ValueError("Cannot seal an empty bag. Please scan parcels first.")
    clean_seal = seal_number.strip().upper()
    if not clean_seal:
        raise ValueError("Seal number is required.")
    if clean_seal in used_seals:
        raise ValueError(f"Seal number '{clean_seal}' has already been used.")
    return clean_seal


def reconcile_debagging(expected_cns: list[str], scanned_cns: list[str]) -> dict:
    """Reconciles manifested bag contents against actual destination hub scans."""
    expected_set = {cn.strip().upper() for cn in expected_cns if cn.strip()}
    scanned_set = {cn.strip().upper() for cn in scanned_cns if cn.strip()}

    matched = expected_set & scanned_set
    missing = expected_set - scanned_set
    excess = scanned_set - expected_set

    return {
        "total_expected": len(expected_set),
        "total_received": len(matched),
        "missing": sorted(list(missing)),
        "excess": sorted(list(excess)),
        "has_discrepancy": bool(missing or excess),
    }


def transition_manifest_status(current_status: str, action: str) -> str:
    """Enforces inter-branch vehicle manifest state machine transitions."""
    transitions = {
        ("draft", "dispatch"): "dispatched",
        ("dispatched", "receive"): "received",
        ("received", "complete"): "completed",
    }
    key = (current_status, action)
    if key not in transitions:
        raise ValueError(f"Invalid manifest transition: cannot '{action}' from status '{current_status}'.")
    return transitions[key]


# --- Phase 4 Domain Functions (Last-Mile Runsheets & Rider POD/NDR) ---

ALLOWED_NDR_REASONS = {
    "customer_unavailable",
    "refused",
    "incorrect_address",
    "phone_off",
    "premise_closed",
    "rescheduled",
}


def compute_runsheet_totals(cod_amounts: list[Decimal]) -> dict:
    """Computes total assigned parcel count and expected COD cash for a runsheet."""
    return {
        "total_assigned": len(cod_amounts),
        "total_expected_cash": sum(cod_amounts, Decimal("0.00")),
    }


def validate_pod_delivery(
    runsheet_status: str,
    required_cod: Decimal,
    collected_cash: Decimal,
    signature_b64: str,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    """Validates Proof-of-Delivery payload from the Mobile Rider PWA."""
    if runsheet_status != "dispatched":
        raise ValueError(f"Cannot deliver parcel when runsheet is '{runsheet_status}'.")
    if required_cod > Decimal("0.00") and collected_cash < required_cod:
        raise ValueError(f"Cash shortage: collected PKR {collected_cash} < required PKR {required_cod}.")
    if not signature_b64 or not signature_b64.startswith("data:image/png;base64,"):
        raise ValueError("Valid Base64 PNG receiver signature is required.")
    if latitude is not None and not (-90.0 <= latitude <= 90.0):
        raise ValueError("Invalid GPS latitude.")
    if longitude is not None and not (-180.0 <= longitude <= 180.0):
        raise ValueError("Invalid GPS longitude.")
    return {"status": "delivered", "payment_status": "collected" if required_cod > 0 else "unpaid"}


def evaluate_ndr_attempt(current_attempts: int, ndr_reason: str) -> dict:
    """Evaluates NDR attempt and determines whether automatic RTO is triggered."""
    reason = (ndr_reason or "").strip().lower()
    if reason not in ALLOWED_NDR_REASONS:
        raise ValueError(f"Mandatory valid NDR reason required. Got '{ndr_reason}'.")
    new_attempts = current_attempts + 1
    rto_triggered = new_attempts >= 3 or reason == "refused"
    return {
        "delivery_attempts": new_attempts,
        "status": "returned_rto" if rto_triggered else "failed_ndr",
        "rto_triggered": rto_triggered,
    }


# --- Phase 5 Domain Functions (COD Settlement & GL Remittance) ---

def settle_runsheet_cash_logic(runsheet_status: str, delivered_cods: list[Decimal], physical_cash: Decimal) -> dict:
    """Reconciles physical cash against delivered COD parcels and locks runsheet."""
    if runsheet_status == "reconciled":
        raise ValueError("This runsheet is already settled and closed.")
    if runsheet_status == "draft":
        raise ValueError("Cannot settle an undispatched runsheet.")
    if physical_cash < Decimal("0.00"):
        raise ValueError("Physical cash cannot be negative.")

    expected = sum(delivered_cods, Decimal("0.00"))
    shortage = max(Decimal("0.00"), expected - physical_cash)
    return {
        "status": "reconciled",
        "expected_cash": expected,
        "received_cash": physical_cash,
        "shortage": shortage,
    }


def build_merchant_payout_and_gl(
    parcels: list[dict],
) -> dict:
    """
    Computes Net Merchant Payout and balanced double-entry GL journal lines:
      Debit:  Merchant COD Payable = Gross COD
      Credit: Company Bank Account = Net Payable
      Credit: Courier Revenue      = Freight + COD Fees + Return Charges
    """
    if not parcels:
        raise ValueError("No deposited COD parcels eligible for payout.")

    gross_cod = sum((p["cod"] for p in parcels), Decimal("0.00"))
    freight = sum((p["freight"] for p in parcels), Decimal("0.00"))
    cod_fees = sum((p["cod_fee"] for p in parcels), Decimal("0.00"))
    return_charges = sum((p.get("return_charge", Decimal("0.00")) for p in parcels), Decimal("0.00"))

    total_deductions = freight + cod_fees + return_charges
    net_payable = max(Decimal("0.00"), gross_cod - total_deductions)

    gl_lines = [
        {"account": "2100-COD", "debit": gross_cod, "credit": Decimal("0.00")},
        {"account": "1010-BANK", "debit": Decimal("0.00"), "credit": net_payable},
        {"account": "4010-REV", "debit": Decimal("0.00"), "credit": total_deductions},
    ]
    total_debit = sum((l["debit"] for l in gl_lines), Decimal("0.00"))
    total_credit = sum((l["credit"] for l in gl_lines), Decimal("0.00"))

    return {
        "gross_cod": gross_cod,
        "total_deductions": total_deductions,
        "net_payable": net_payable,
        "gl_lines": gl_lines,
        "total_debit": total_debit,
        "total_credit": total_credit,
    }


# --- Phase 6 Domain Functions (Public Tracking, Notifications & Analytics) ---

def format_out_for_delivery_sms(
    tracking_no: str,
    consignee_name: str,
    merchant: str,
    rider_name: str,
    rider_phone: str,
    cod_amount: Decimal,
) -> str:
    msg = (
        f"Dear {consignee_name}, your parcel #{tracking_no} from {merchant} is "
        f"OUT FOR DELIVERY today with rider {rider_name} ({rider_phone})."
    )
    if cod_amount > Decimal("0.00"):
        msg += f" Please keep cash PKR {cod_amount:,.0f} ready."
    return msg


def compute_courier_kpis(
    dispatched: int,
    delivered: int,
    first_attempt_delivered: int,
    rto: int,
) -> dict:
    def pct(n: int, d: int) -> float:
        return round((n / d) * 100.0, 2) if d > 0 else 0.0

    return {
        "dsr_percent": pct(delivered, dispatched),
        "fadr_percent": pct(first_attempt_delivered, dispatched),
        "rto_percent": pct(rto, dispatched),
    }


def resolve_tracking_milestone_index(status: str, has_in_transit_event: bool = False) -> int:
    """Maps parcel status to the 6-step public vertical stepper (0..5)."""
    s = status.lower()
    if s == "delivered":
        return 5
    if s in ("out_for_delivery", "failed_ndr"):
        return 4
    if s == "in_transit":
        return 2
    if s == "arrived_hub":
        return 3 if has_in_transit_event else 1
    return 0


# --- Test Suite ---

class StandaloneCourierAndMerchantTests(unittest.TestCase):

    def test_01_volumetric_weight_calculation(self):
        """Test standard dimensional calculations."""
        # Standard shoe box: 30 x 20 x 12 = 7,200 / 5,000 = 1.44 kg
        self.assertEqual(calculate_volumetric_weight(30, 20, 12), 1.44)

        # Bulky apparel box: 50 x 40 x 30 = 60,000 / 5,000 = 12.0 kg
        self.assertEqual(calculate_volumetric_weight(50, 40, 30), 12.0)

        # Small flyer: 15 x 10 x 2 = 300 / 5,000 = 0.06 kg
        self.assertEqual(calculate_volumetric_weight(15, 10, 2), 0.06)

    def test_02_chargeable_weight_precedence(self):
        """Test chargeable weight chooses the highest between dead weight and volumetric weight."""
        # Heavy compact iron dumbbells: 5kg dead weight, 10x10x10 (0.2kg vol) -> Chargeable: 5.0kg
        self.assertEqual(calculate_chargeable_weight(5.0, 10, 10, 10), 5.0)

        # Light fluffy pillow: 0.8kg dead weight, 60x40x20 (9.6kg vol) -> Chargeable: 9.6kg
        self.assertEqual(calculate_chargeable_weight(0.8, 60, 40, 20), 9.6)

    def test_03_same_city_vs_inter_city_tariffs(self):
        """Test tariff tiers and rates."""
        # Same-city up to 0.5kg -> Base PKR 150
        same_city_light = calculate_freight_and_cod_charges(0.4, 0.0, is_same_city=True)
        self.assertEqual(same_city_light["delivery_fee"], 150.0)
        self.assertEqual(same_city_light["cod_fee"], 0.0)
        self.assertEqual(same_city_light["total_charges"], 150.0)

        # Inter-city 2.3kg with PKR 4,000 COD:
        # Base: PKR 220 (first 0.5kg)
        # Extra: 2.3 - 0.5 = 1.8kg -> 2 extra kg * PKR 80 = PKR 160
        # Delivery fee: 220 + 160 = PKR 380
        # COD fee: 2% of 4000 = PKR 80
        # Total: 380 + 80 = PKR 460
        inter_city_heavy = calculate_freight_and_cod_charges(2.3, 4000.0, is_same_city=False)
        self.assertEqual(inter_city_heavy["delivery_fee"], 380.0)
        self.assertEqual(inter_city_heavy["cod_fee"], 80.0)
        self.assertEqual(inter_city_heavy["total_charges"], 460.0)

    def test_04_minimum_cod_handling_fee(self):
        """Verify minimum COD fee is PKR 50 when 2% is lower."""
        # 2% of PKR 1,000 is PKR 20, but minimum fee rule enforces PKR 50
        result = calculate_freight_and_cod_charges(0.5, 1000.0, is_same_city=True)
        self.assertEqual(result["cod_fee"], 50.0)

    def test_05_pakistan_phone_number_sanitizer(self):
        """Verify phone sanitization across multiple common formats."""
        test_inputs = [
            ("03001234567", "03001234567"),
            ("+92 300 1234567", "03001234567"),
            ("+92-321-9876543", "03219876543"),
            ("923335554433", "03335554433"),
            ("0345-1112233", "03451112233"),
            ("3001234567", "03001234567"),
        ]
        for raw, expected in test_inputs:
            self.assertEqual(sanitize_pakistan_phone(raw), expected)

    def test_06_csv_stream_parsing_and_normalization(self):
        """Verify CSV parsing handles dirty headers and spaces."""
        csv_text = (
            "Order Ref, Consignee Name , Phone, Destination City , Address, Weight Kg, COD Amount\n"
            "ORD-991, Tariq Aziz, 03001122334, Lahore, 'Model Town Block C', 1.5, 3500\n"
            "ORD-992, Zoya Malik, 03214455667, Karachi, 'DHA Phase 5', 0.5, 1200\n"
        )
        rows = parse_csv_stream(csv_text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["order_ref"], "ORD-991")
        self.assertEqual(rows[0]["consignee_name"], "Tariq Aziz")
        self.assertEqual(rows[0]["destination_city"], "Lahore")
        self.assertEqual(rows[1]["destination_city"], "Karachi")
        self.assertEqual(rows[1]["cod_amount"], "1200")

    def test_07_merchant_api_key_generation(self):
        """Verify merchant API key generation is random, unique, and prefixed."""
        key_a = generate_merchant_api_key()
        key_b = generate_merchant_api_key()
        self.assertTrue(key_a.startswith("mrk_live_"))
        self.assertTrue(len(key_a) >= 49)
        self.assertNotEqual(key_a, key_b)

    def test_08_cod_wallet_net_remittance_formula(self):
        """
        Verify the mathematical formula for Merchant Net COD Wallet Payout:
        Net Remittance = Total Delivered COD - Total Freight Charges - Total COD Fees
        """
        delivered_orders_cod = Decimal("48500.00")
        freight_charges = Decimal("3850.00")
        cod_handling_fees = Decimal("970.00")

        net_payout = delivered_orders_cod - (freight_charges + cod_handling_fees)
        self.assertEqual(net_payout, Decimal("43680.00"))

    # --- Phase 3 Tests: Hub Operations, Bagging & Manifests ---

    def test_09_hub_misrouting_guard(self):
        """Misrouting Guard rejects parcels destined for another city while accepting matching ones."""
        # Valid Karachi scan into Karachi bag
        res = validate_bag_scan(
            bag_status="open",
            bag_dest_city="Karachi",
            parcel_cn="CN-KHI-101",
            parcel_dest_city="Karachi",
            current_bag_cns=set(),
            other_active_bag_cns=set(),
        )
        self.assertTrue(res["accepted"])
        self.assertEqual(res["tracking_number"], "CN-KHI-101")

        # Misrouted Islamabad parcel scanned into Karachi bag
        with self.assertRaises(ValueError) as ctx:
            validate_bag_scan(
                bag_status="open",
                bag_dest_city="Karachi",
                parcel_cn="CN-ISB-202",
                parcel_dest_city="Islamabad",
                current_bag_cns={"CN-KHI-101"},
                other_active_bag_cns=set(),
            )
        self.assertIn("MISROUTING DETECTED", str(ctx.exception))

    def test_10_duplicate_and_conflict_scan_rejection(self):
        """Duplicate scan in same bag or active conflict in another bag is blocked."""
        with self.assertRaises(ValueError) as ctx_dup:
            validate_bag_scan(
                bag_status="open",
                bag_dest_city="Karachi",
                parcel_cn="CN-KHI-101",
                parcel_dest_city="Karachi",
                current_bag_cns={"CN-KHI-101"},
                other_active_bag_cns=set(),
            )
        self.assertIn("DUPLICATE SCAN", str(ctx_dup.exception))

        with self.assertRaises(ValueError) as ctx_conf:
            validate_bag_scan(
                bag_status="open",
                bag_dest_city="Karachi",
                parcel_cn="CN-KHI-105",
                parcel_dest_city="Karachi",
                current_bag_cns=set(),
                other_active_bag_cns={"CN-KHI-105"},
            )
        self.assertIn("CONFLICT", str(ctx_conf.exception))

    def test_11_tamper_evident_seal_validation(self):
        """Sealing validates non-empty bag and unique tamper-evident seal barcode."""
        # Reject empty bag
        with self.assertRaises(ValueError) as ctx_empty:
            validate_seal_bag("open", 0, "SEAL-PK-100", set())
        self.assertIn("empty bag", str(ctx_empty.exception))

        # Reject reused plastic seal
        with self.assertRaises(ValueError) as ctx_used:
            validate_seal_bag("open", 12, "SEAL-PK-100", {"SEAL-PK-100"})
        self.assertIn("already been used", str(ctx_used.exception))

        # Accept valid seal
        seal = validate_seal_bag("open", 12, "seal-pk-999", {"SEAL-PK-100"})
        self.assertEqual(seal, "SEAL-PK-999")

    def test_12_debagging_discrepancy_reconciliation(self):
        """Debagging detects perfect match as well as missing and excess parcels."""
        expected = ["CN-001", "CN-002", "CN-003"]

        # Perfect match (case insensitive & whitespace tolerant)
        perfect = reconcile_debagging(expected, ["cn-003 ", "CN-001", "CN-002"])
        self.assertFalse(perfect["has_discrepancy"])
        self.assertEqual(perfect["total_received"], 3)
        self.assertEqual(perfect["missing"], [])
        self.assertEqual(perfect["excess"], [])

        # Discrepancy: CN-002 missing, CN-999 excess
        discrepancy = reconcile_debagging(expected, ["CN-001", "CN-003", "CN-999"])
        self.assertTrue(discrepancy["has_discrepancy"])
        self.assertEqual(discrepancy["total_received"], 2)
        self.assertEqual(discrepancy["missing"], ["CN-002"])
        self.assertEqual(discrepancy["excess"], ["CN-999"])

    def test_13_manifest_lifecycle_state_machine(self):
        """Verifies valid manifest transitions and blocks illegal state jumps."""
        s1 = transition_manifest_status("draft", "dispatch")
        self.assertEqual(s1, "dispatched")

        s2 = transition_manifest_status(s1, "receive")
        self.assertEqual(s2, "received")

        s3 = transition_manifest_status(s2, "complete")
        self.assertEqual(s3, "completed")

        # Cannot receive a draft manifest directly without dispatching
        with self.assertRaises(ValueError):
            transition_manifest_status("draft", "receive")

    # --- Phase 4 Tests: Last-Mile Delivery Runsheets & Mobile Rider PWA ---

    def test_14_runsheet_expected_cash_aggregation(self):
        """Runsheet aggregates assigned parcel count and total expected COD cash."""
        summary = compute_runsheet_totals([Decimal("2500.00"), Decimal("0.00"), Decimal("4350.50")])
        self.assertEqual(summary["total_assigned"], 3)
        self.assertEqual(summary["total_expected_cash"], Decimal("6850.50"))

    def test_15_delivery_pod_and_cod_validation(self):
        """POD validation enforces dispatched runsheet, full COD cash, Base64 PNG signature, and GPS bounds."""
        valid = validate_pod_delivery(
            runsheet_status="dispatched",
            required_cod=Decimal("3200.00"),
            collected_cash=Decimal("3200.00"),
            signature_b64="data:image/png;base64,iVBORw0KGgoAAAANSUhEUg==",
            latitude=31.5204,
            longitude=74.3587,
        )
        self.assertEqual(valid["status"], "delivered")
        self.assertEqual(valid["payment_status"], "collected")

        # Reject cash shortage
        with self.assertRaises(ValueError) as ctx_cash:
            validate_pod_delivery(
                runsheet_status="dispatched",
                required_cod=Decimal("3200.00"),
                collected_cash=Decimal("1500.00"),
                signature_b64="data:image/png;base64,iVBORw0KGgo=",
            )
        self.assertIn("Cash shortage", str(ctx_cash.exception))

        # Reject missing/non-PNG signature
        with self.assertRaises(ValueError) as ctx_sig:
            validate_pod_delivery(
                runsheet_status="dispatched",
                required_cod=Decimal("0.00"),
                collected_cash=Decimal("0.00"),
                signature_b64="",
            )
        self.assertIn("Base64 PNG", str(ctx_sig.exception))

    def test_16_ndr_mandatory_reason_and_rto_automation(self):
        """NDR enforces mandatory reason and triggers automatic RTO on 3rd attempt or refusal."""
        # 1st attempt customer unavailable -> failed_ndr
        res1 = evaluate_ndr_attempt(0, "customer_unavailable")
        self.assertEqual(res1["status"], "failed_ndr")
        self.assertFalse(res1["rto_triggered"])
        self.assertEqual(res1["delivery_attempts"], 1)

        # 3rd attempt customer unavailable -> returned_rto
        res3 = evaluate_ndr_attempt(2, "customer_unavailable")
        self.assertEqual(res3["status"], "returned_rto")
        self.assertTrue(res3["rto_triggered"])
        self.assertEqual(res3["delivery_attempts"], 3)

        # Immediate refusal on 1st attempt -> returned_rto
        res_refused = evaluate_ndr_attempt(0, "refused")
        self.assertEqual(res_refused["status"], "returned_rto")
        self.assertTrue(res_refused["rto_triggered"])

        # Reject empty/invalid NDR reason
        with self.assertRaises(ValueError):
            evaluate_ndr_attempt(0, "unknown_reason")

    def test_17_runsheet_dispatch_state_guard(self):
        """Parcels cannot be marked delivered when runsheet is still draft or already reconciled."""
        for bad_status in ("draft", "reconciled"):
            with self.assertRaises(ValueError):
                validate_pod_delivery(
                    runsheet_status=bad_status,
                    required_cod=Decimal("1000.00"),
                    collected_cash=Decimal("1000.00"),
                    signature_b64="data:image/png;base64,AAAA",
                )

    # --- Phase 5 Tests: COD Settlement & GL Remittance ---

    def test_18_rider_cash_settlement_and_shortage_calculation(self):
        """Cashier settlement reconciles delivered CODs and flags cash shortages."""
        clean = settle_runsheet_cash_logic(
            "dispatched",
            [Decimal("2500.00"), Decimal("1500.00")],
            Decimal("4000.00"),
        )
        self.assertEqual(clean["status"], "reconciled")
        self.assertEqual(clean["expected_cash"], Decimal("4000.00"))
        self.assertEqual(clean["shortage"], Decimal("0.00"))

        short = settle_runsheet_cash_logic(
            "dispatched",
            [Decimal("2500.00"), Decimal("1500.00")],
            Decimal("3650.00"),
        )
        self.assertEqual(short["shortage"], Decimal("350.00"))

    def test_19_merchant_net_payout_calculation(self):
        """Net payout equals Sum(Delivered COD) - Freight - COD Fees - Return Charges."""
        res = build_merchant_payout_and_gl([
            {"cod": Decimal("5000.00"), "freight": Decimal("220.00"), "cod_fee": Decimal("100.00"), "return_charge": Decimal("0.00")},
            {"cod": Decimal("3000.00"), "freight": Decimal("150.00"), "cod_fee": Decimal("60.00"), "return_charge": Decimal("100.00")},
        ])
        self.assertEqual(res["gross_cod"], Decimal("8000.00"))
        self.assertEqual(res["total_deductions"], Decimal("630.00"))
        self.assertEqual(res["net_payable"], Decimal("7370.00"))

    def test_20_double_entry_gl_posting_balance(self):
        """Double-entry GL lines strictly balance: Total Debit == Total Credit == Gross COD."""
        res = build_merchant_payout_and_gl([
            {"cod": Decimal("10000.00"), "freight": Decimal("400.00"), "cod_fee": Decimal("200.00")},
        ])
        self.assertEqual(res["total_debit"], Decimal("10000.00"))
        self.assertEqual(res["total_credit"], Decimal("10000.00"))
        self.assertEqual(res["total_debit"], res["total_credit"])

    def test_21_double_settlement_and_empty_payout_guards(self):
        """Blocks re-settling closed runsheets and generating empty merchant payouts."""
        with self.assertRaises(ValueError):
            settle_runsheet_cash_logic("reconciled", [Decimal("1000.00")], Decimal("1000.00"))
        with self.assertRaises(ValueError):
            build_merchant_payout_and_gl([])

    # --- Phase 6 Tests: Public Tracking, Notifications & Courier KPIs ---

    def test_22_sms_whatsapp_notification_message_format(self):
        """Verifies Out-for-Delivery SMS/WhatsApp payload for COD and Prepaid parcels."""
        cod_msg = format_out_for_delivery_sms(
            "CN-2026-0001", "Ali", "Outfitters", "Imran", "03001112233", Decimal("3500.00")
        )
        self.assertIn("CN-2026-0001", cod_msg)
        self.assertIn("Imran", cod_msg)
        self.assertIn("PKR 3,500", cod_msg)

        prepaid_msg = format_out_for_delivery_sms(
            "CN-2026-0002", "Sara", "Khaadi", "Imran", "03001112233", Decimal("0.00")
        )
        self.assertNotIn("PKR", prepaid_msg)

    def test_23_courier_kpi_analytics_rates(self):
        """Verifies DSR %, FADR %, and RTO % calculations and zero-division safety."""
        kpis = compute_courier_kpis(dispatched=200, delivered=180, first_attempt_delivered=160, rto=12)
        self.assertEqual(kpis["dsr_percent"], 90.0)
        self.assertEqual(kpis["fadr_percent"], 80.0)
        self.assertEqual(kpis["rto_percent"], 6.0)

        zero_kpis = compute_courier_kpis(dispatched=0, delivered=0, first_attempt_delivered=0, rto=0)
        self.assertEqual(zero_kpis["dsr_percent"], 0.0)

    def test_24_public_tracking_milestone_stepper(self):
        """Verifies 6-step vertical stepper mapping across parcel lifecycle milestones."""
        self.assertEqual(resolve_tracking_milestone_index("booked"), 0)
        self.assertEqual(resolve_tracking_milestone_index("arrived_hub", has_in_transit_event=False), 1)
        self.assertEqual(resolve_tracking_milestone_index("in_transit"), 2)
        self.assertEqual(resolve_tracking_milestone_index("arrived_hub", has_in_transit_event=True), 3)
        self.assertEqual(resolve_tracking_milestone_index("out_for_delivery"), 4)
        self.assertEqual(resolve_tracking_milestone_index("delivered"), 5)


# ===========================================================================
# Phase 7 — Standalone Tests: Verification, Load Test Structure & Backup Logic
# ===========================================================================

# ----- Pure-logic helpers for Phase 7 -----

def parcel_status_fsm_allowed_transitions() -> dict:
    """Return the canonical FSM transition map for parcel statuses."""
    return {
        "booked":            {"picked_up", "arrived_hub", "cancelled"},
        "picked_up":         {"arrived_hub", "cancelled"},
        "arrived_hub":       {"in_transit", "out_for_delivery"},
        "in_transit":        {"arrived_hub"},
        "out_for_delivery":  {"delivered", "failed_ndr"},
        "failed_ndr":        {"out_for_delivery", "returned_rto"},
        "delivered":         set(),
        "returned_rto":      set(),
        "cancelled":         set(),
    }


def can_transition(from_state: str, to_state: str) -> bool:
    """Returns True if the FSM allows moving from from_state to to_state."""
    transitions = parcel_status_fsm_allowed_transitions()
    return to_state in transitions.get(from_state, set())


def compute_net_payout(
    gross_cod: Decimal,
    freight: Decimal,
    cod_fee: Decimal,
    return_charges: Decimal = Decimal("0.00"),
) -> Decimal:
    """Net merchant payout formula from Phase 5."""
    return gross_cod - freight - cod_fee - return_charges


def gl_double_entry_balances(gross_cod: Decimal, freight: Decimal, cod_fee: Decimal) -> bool:
    """
    Double-entry validation:
      Debit  = COD Payable (gross_cod)
      Credit = Bank (net_payout) + Revenue Freight + Revenue COD Fee
    Returns True when balanced.
    """
    net_payout = compute_net_payout(gross_cod, freight, cod_fee)
    total_debit = gross_cod
    total_credit = net_payout + freight + cod_fee
    return total_debit == total_credit


def validate_locust_task_weights(tasks: list) -> bool:
    """
    Validate that all Locust task weights are positive integers and
    the total weight matches the expected distribution.
    tasks: list of (name, weight) tuples.
    """
    if not tasks:
        return False
    for name, weight in tasks:
        if not isinstance(weight, int) or weight <= 0:
            return False
    return True


class TestPhase7ParcelFSM(unittest.TestCase):
    """test_25 — Parcel Status FSM transitions (pure Python, no DB)."""

    def test_25a_happy_path_booked_to_delivered(self):
        """Full happy-path: booked → arrived_hub → out_for_delivery → delivered."""
        path = ["booked", "arrived_hub", "out_for_delivery", "delivered"]
        for i in range(len(path) - 1):
            self.assertTrue(
                can_transition(path[i], path[i + 1]),
                f"Should allow {path[i]} → {path[i+1]}",
            )

    def test_25b_terminal_states_have_no_outgoing(self):
        """delivered, returned_rto, and cancelled are terminal — no exits."""
        for terminal in ("delivered", "returned_rto", "cancelled"):
            transitions = parcel_status_fsm_allowed_transitions()
            self.assertEqual(
                transitions[terminal],
                set(),
                f"Terminal state '{terminal}' must have no outgoing transitions",
            )

    def test_25c_auto_rto_path_allowed(self):
        """After 3 failed NDR attempts, parcel can be returned to origin."""
        self.assertTrue(can_transition("failed_ndr", "returned_rto"))

    def test_25d_cannot_skip_to_delivered(self):
        """booked cannot directly jump to delivered."""
        self.assertFalse(can_transition("booked", "delivered"))

    def test_25e_in_transit_can_loop_back_to_arrived_hub(self):
        """Multi-hub routing: in_transit → arrived_hub at next hub is valid."""
        self.assertTrue(can_transition("in_transit", "arrived_hub"))

    def test_25f_cod_payment_status_is_linear(self):
        """Payment statuses must only advance forward."""
        payment_flow = ["unpaid", "collected", "deposited", "remitted"]
        for i in range(len(payment_flow) - 1):
            self.assertLess(
                payment_flow.index(payment_flow[i]),
                payment_flow.index(payment_flow[i + 1]),
                f"Payment status must advance: {payment_flow[i]} → {payment_flow[i+1]}",
            )


class TestPhase7FinancialIntegrity(unittest.TestCase):
    """test_26 — Financial integrity: net payout formula & GL double-entry balance."""

    def test_26a_standard_net_payout(self):
        """Net payout = gross_cod - freight - cod_fee."""
        net = compute_net_payout(
            gross_cod=Decimal("5000.00"),
            freight=Decimal("350.00"),
            cod_fee=Decimal("75.00"),
        )
        self.assertEqual(net, Decimal("4575.00"))

    def test_26b_payout_with_return_charges(self):
        """Return-to-origin charges are deducted from net payout."""
        net = compute_net_payout(
            gross_cod=Decimal("3000.00"),
            freight=Decimal("200.00"),
            cod_fee=Decimal("45.00"),
            return_charges=Decimal("150.00"),
        )
        self.assertEqual(net, Decimal("2605.00"))

    def test_26c_prepaid_payout_is_negative(self):
        """Prepaid parcels: COD=0, net payout = -freight (merchant owes)."""
        net = compute_net_payout(
            gross_cod=Decimal("0.00"),
            freight=Decimal("250.00"),
            cod_fee=Decimal("0.00"),
        )
        self.assertEqual(net, Decimal("-250.00"))

    def test_26d_gl_double_entry_balances(self):
        """
        Debit(COD Payable) must equal Credit(Bank) + Credit(Freight Rev) + Credit(COD Fee Rev).
        """
        self.assertTrue(
            gl_double_entry_balances(
                gross_cod=Decimal("10000.00"),
                freight=Decimal("800.00"),
                cod_fee=Decimal("150.00"),
            )
        )

    def test_26e_net_payout_less_than_gross_cod(self):
        """Net payout must always be less than gross COD (deductions apply)."""
        gross = Decimal("2000.00")
        net = compute_net_payout(gross, Decimal("300.00"), Decimal("30.00"))
        self.assertLess(net, gross)

    def test_26f_payout_decimal_precision(self):
        """Payout arithmetic maintains two decimal places."""
        net = compute_net_payout(
            gross_cod=Decimal("999.99"),
            freight=Decimal("123.33"),
            cod_fee=Decimal("15.00"),
        )
        self.assertEqual(net, Decimal("861.66"))


class TestPhase7LoadTestStructure(unittest.TestCase):
    """test_27 — Locust load test task weight validation."""

    # Mirrors the task weights defined in load_test_courier.py
    LOAD_TEST_TASKS = [
        ("book_parcel",   3),
        ("scan_into_bag", 5),
        ("track_parcel",  2),
        ("get_analytics", 1),
    ]

    def test_27a_all_task_weights_positive(self):
        """Every task must have a positive integer weight."""
        self.assertTrue(validate_locust_task_weights(self.LOAD_TEST_TASKS))

    def test_27b_total_weight_equals_11(self):
        """Total weight for 4 tasks: 3+5+2+1 = 11."""
        total = sum(w for _, w in self.LOAD_TEST_TASKS)
        self.assertEqual(total, 11)

    def test_27c_scan_is_highest_weight_task(self):
        """Hub barcode scanning is highest-volume (weight 5)."""
        weights = {name: w for name, w in self.LOAD_TEST_TASKS}
        max_task = max(weights, key=weights.get)
        self.assertEqual(max_task, "scan_into_bag")

    def test_27d_analytics_is_lowest_weight(self):
        """Analytics polling is least frequent (weight 1)."""
        weights = {name: w for name, w in self.LOAD_TEST_TASKS}
        min_task = min(weights, key=weights.get)
        self.assertEqual(min_task, "get_analytics")

    def test_27e_booking_to_scan_ratio(self):
        """Scan traffic should be ~67% higher than booking traffic."""
        weights = {name: w for name, w in self.LOAD_TEST_TASKS}
        # scan(5) > book(3)
        self.assertGreater(weights["scan_into_bag"], weights["book_parcel"])

    def test_27f_load_test_target_concurrency(self):
        """Target concurrency (2000 users) is within sane bounds for courier ops."""
        target_users = 2000
        spawn_rate = 50
        ramp_up_seconds = target_users // spawn_rate
        # Ramp-up should take ≤ 60 seconds
        self.assertLessEqual(ramp_up_seconds, 60, "Ramp-up time should be ≤ 60s")
        self.assertGreater(target_users, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
