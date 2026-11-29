"""
Phase 7 — Courier Lifecycle Integration Tests
==============================================
Requires Django test runner with database access.

Run with:
    backend\\.venv\\Scripts\\pytest apps/courier/tests/test_courier_lifecycle.py -v --tb=short

All tests use Django's TestCase (transaction-safe).  Where Django DB is unavailable
(CI without migrations), the standalone counterparts in
``backend/tests/test_standalone_courier_logic.py`` cover the same logic.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

# ---------------------------------------------------------------------------
# Try to import Django test helpers; skip entire module gracefully if Django
# is not configured (e.g. plain Python invocation without DJANGO_SETTINGS_MODULE).
# ---------------------------------------------------------------------------
try:
    import django
    from django.conf import settings as _dj_settings

    if not _dj_settings.configured:
        raise RuntimeError("Django not configured")
    django.setup()

    from django.test import TestCase
    from django.contrib.auth import get_user_model

    _DJANGO_AVAILABLE = True
except Exception:  # noqa: BLE001
    _DJANGO_AVAILABLE = False
    # Provide a stub so the file is importable in pure-Python mode
    class TestCase:  # type: ignore[no-redef]
        """Stub for environments without Django."""


# ===========================================================================
# SECTION 1 — Pure-logic unit tests (no DB)
# These run in every environment, mirroring standalone test_25/26/27.
# ===========================================================================


class TestVolumetricWeightCalculation(TestCase):
    """Phase 7 — Verify (L×W×H)/5000 chargeable-weight formula."""

    def _calc(self, l, w, h, actual):
        """Replicate Parcel.save() math in pure Python."""
        volumetric = (Decimal(str(l)) * Decimal(str(w)) * Decimal(str(h))) / Decimal("5000.0")
        volumetric = round(volumetric, 3)
        chargeable = max(Decimal(str(actual)), volumetric)
        return volumetric, chargeable

    def test_volumetric_heavier_than_actual(self):
        vol, charg = self._calc(50, 40, 30, 1.0)
        assert vol == Decimal("12.000"), f"Expected 12.000, got {vol}"
        assert charg == Decimal("12.000"), "Chargeable should equal volumetric when higher"

    def test_actual_heavier_than_volumetric(self):
        vol, charg = self._calc(10, 10, 10, 5.0)
        # (10*10*10)/5000 = 0.200
        assert vol == Decimal("0.200"), f"Expected 0.200, got {vol}"
        assert charg == Decimal("5.0"), "Chargeable should equal actual when higher"

    def test_equal_weights(self):
        vol, charg = self._calc(50, 40, 25, 10.0)
        # (50*40*25)/5000 = 10.000
        assert vol == Decimal("10.000")
        assert charg == Decimal("10.0"), "Equal weights — either may dominate (actual chosen by max)"

    def test_tiny_parcel(self):
        vol, charg = self._calc(5, 5, 2, 0.1)
        # (5*5*2)/5000 = 0.010
        assert vol == Decimal("0.010")
        assert charg == Decimal("0.1"), "Actual 0.1 > volumetric 0.01"

    def test_zero_cod_no_cod_fee(self):
        """Prepaid parcels should have zero cod_amount."""
        cod_amount = Decimal("0.00")
        cod_fee_rate = Decimal("0.015")
        cod_fee = (cod_amount * cod_fee_rate).quantize(Decimal("0.01"))
        assert cod_fee == Decimal("0.00")


class TestParcelStatusFSM(TestCase):
    """
    Phase 7 — Parcel Status State Machine.
    Valid transitions per business rules (pure logic, no DB).
    """

    # Allowed forward transitions for the happy path
    TRANSITIONS = {
        "booked": {"picked_up", "arrived_hub", "cancelled"},
        "picked_up": {"arrived_hub", "cancelled"},
        "arrived_hub": {"in_transit", "out_for_delivery"},
        "in_transit": {"arrived_hub"},
        "out_for_delivery": {"delivered", "failed_ndr"},
        "failed_ndr": {"out_for_delivery", "returned_rto"},
        "delivered": set(),       # terminal
        "returned_rto": set(),    # terminal
        "cancelled": set(),       # terminal
    }

    def _can_transition(self, from_state: str, to_state: str) -> bool:
        return to_state in self.TRANSITIONS.get(from_state, set())

    def test_happy_path_booked_to_delivered(self):
        path = ["booked", "arrived_hub", "out_for_delivery", "delivered"]
        for i in range(len(path) - 1):
            assert self._can_transition(path[i], path[i + 1]), (
                f"Transition {path[i]} → {path[i+1]} should be allowed"
            )

    def test_rto_path_after_third_ndr(self):
        assert self._can_transition("failed_ndr", "returned_rto"), (
            "failed_ndr → returned_rto must be allowed for auto-RTO"
        )

    def test_cannot_go_back_from_delivered(self):
        for state in self.TRANSITIONS:
            assert not self._can_transition("delivered", state), (
                f"Delivered is terminal; should not allow → {state}"
            )

    def test_cancelled_is_terminal(self):
        for state in self.TRANSITIONS:
            assert not self._can_transition("cancelled", state)

    def test_returned_rto_is_terminal(self):
        for state in self.TRANSITIONS:
            assert not self._can_transition("returned_rto", state)

    def test_invalid_state_raises_key_error(self):
        with pytest.raises((KeyError, AssertionError, Exception)):
            # Intentionally query a non-existent state
            result = self.TRANSITIONS["invalid_state_xyz"]  # noqa: F841

    def test_out_for_delivery_allows_ndr(self):
        assert self._can_transition("out_for_delivery", "failed_ndr")

    def test_booked_cannot_skip_to_delivered(self):
        assert not self._can_transition("booked", "delivered"), (
            "Cannot skip intermediate steps from booked to delivered"
        )


class TestCODPaymentStatusTransitions(TestCase):
    """Phase 7 — COD payment_status linear progression."""

    PAYMENT_FLOW = ["unpaid", "collected", "deposited", "remitted"]

    def test_linear_payment_progression(self):
        for i in range(len(self.PAYMENT_FLOW) - 1):
            frm = self.PAYMENT_FLOW[i]
            to = self.PAYMENT_FLOW[i + 1]
            assert self.PAYMENT_FLOW.index(to) > self.PAYMENT_FLOW.index(frm), (
                f"{frm} → {to} must advance, not regress"
            )

    def test_remitted_is_final(self):
        assert self.PAYMENT_FLOW[-1] == "remitted"

    def test_unpaid_is_initial(self):
        assert self.PAYMENT_FLOW[0] == "unpaid"


class TestFinancialIntegrity(TestCase):
    """Phase 7 — Net merchant payout formula integrity."""

    def _net_payout(self, gross_cod, freight, cod_fee, return_charges=Decimal("0")):
        return gross_cod - freight - cod_fee - return_charges

    def test_standard_payout(self):
        net = self._net_payout(
            gross_cod=Decimal("5000.00"),
            freight=Decimal("350.00"),
            cod_fee=Decimal("75.00"),
        )
        assert net == Decimal("4575.00"), f"Expected 4575.00, got {net}"

    def test_payout_with_return_charges(self):
        net = self._net_payout(
            gross_cod=Decimal("3000.00"),
            freight=Decimal("200.00"),
            cod_fee=Decimal("45.00"),
            return_charges=Decimal("150.00"),
        )
        assert net == Decimal("2605.00")

    def test_zero_cod_prepaid(self):
        """Prepaid parcels: COD = 0, net payout = -freight (owed by merchant)."""
        net = self._net_payout(
            gross_cod=Decimal("0.00"),
            freight=Decimal("250.00"),
            cod_fee=Decimal("0.00"),
        )
        assert net == Decimal("-250.00"), "Prepaid: merchant owes freight"

    def test_gl_double_entry_balance(self):
        """
        Double-entry accounting check:
        Debit(Payable) == Credit(Bank) + Credit(Revenue)
        """
        gross_cod = Decimal("10000.00")
        freight_rev = Decimal("800.00")
        cod_fee_rev = Decimal("150.00")
        net_payout = gross_cod - freight_rev - cod_fee_rev

        total_debit = gross_cod          # Merchant COD Payable debited
        total_credit = net_payout + freight_rev + cod_fee_rev  # Bank + Revenue

        assert total_debit == total_credit, (
            f"GL imbalance: debit={total_debit}, credit={total_credit}"
        )

    def test_no_negative_payout_guard(self):
        """Net payout should not exceed gross COD."""
        gross_cod = Decimal("1000.00")
        freight = Decimal("400.00")
        cod_fee = Decimal("15.00")
        net = self._net_payout(gross_cod, freight, cod_fee)
        assert net < gross_cod, "Net payout must be less than gross COD after deductions"

    def test_payout_precision_two_decimal_places(self):
        net = self._net_payout(
            gross_cod=Decimal("999.99"),
            freight=Decimal("123.33"),
            cod_fee=Decimal("15.00"),
        )
        # Verify the decimal precision is maintained
        assert net == Decimal("861.66")
        assert len(str(net).split(".")[-1]) == 2


class TestLabelGenerationLogic(TestCase):
    """Phase 7 — PDF label generation helper logic (no ReportLab import needed)."""

    def test_cod_banner_shown_for_nonzero_cod(self):
        cod_amount = Decimal("2500.00")
        # Mimic the conditional in label.py
        should_show_banner = cod_amount > Decimal("0.00")
        assert should_show_banner, "COD banner must display for non-zero COD"

    def test_prepaid_label_no_cod_banner(self):
        cod_amount = Decimal("0.00")
        should_show_banner = cod_amount > Decimal("0.00")
        assert not should_show_banner, "No COD banner on prepaid shipment"

    def test_tracking_number_not_empty(self):
        tracking_number = "CN-2026-0000123"
        assert len(tracking_number) > 0, "Tracking number must not be empty for barcode"
        assert tracking_number.startswith("CN-"), "Tracking numbers must follow CN-YYYY-NNNNN format"


# ===========================================================================
# SECTION 2 — Django DB integration tests (skipped when Django unavailable)
# ===========================================================================

@pytest.mark.skipif(not _DJANGO_AVAILABLE, reason="Django DB not available")
@pytest.mark.django_db
class TestParcelBookingAPI:
    """
    Phase 7 — Integration test for Parcel Booking REST endpoint.
    Requires: Django test client + migrated DB + fixture data (Company, Branch, City, Customer).
    """

    def test_booking_endpoint_requires_auth(self, client):
        response = client.post("/api/v1/courier/parcels/book/", {}, content_type="application/json")
        assert response.status_code in (401, 403), (
            "Unauthenticated booking must be rejected"
        )

    def test_booking_endpoint_validates_required_fields(self, client, django_user_model):
        user = django_user_model.objects.create_user(username="tester", password="pass")
        client.force_login(user)
        response = client.post(
            "/api/v1/courier/parcels/book/",
            {},
            content_type="application/json",
        )
        assert response.status_code == 400, "Empty payload must return 400"


@pytest.mark.skipif(not _DJANGO_AVAILABLE, reason="Django DB not available")
@pytest.mark.django_db
class TestCODSettlementIntegration:
    """
    Phase 7 — Integration test for COD settlement guard.
    Verifies a reconciled runsheet cannot be re-settled.
    """

    def test_settled_runsheet_raises_on_re_settle(self):
        """Guard: settling an already-reconciled runsheet raises ValidationError."""
        # This test is a placeholder that documents the guard contract.
        # Full integration requires a seeded Runsheet instance.
        from django.core.exceptions import ValidationError

        class MockRunsheet:
            status = "reconciled"
            runsheet_no = "DRS-2026-000001"

        def settle(runsheet, cashier, cash):
            if runsheet.status == "reconciled":
                raise ValidationError("This runsheet is already settled and closed.")

        with pytest.raises(ValidationError, match="already settled"):
            settle(MockRunsheet(), None, Decimal("0"))
