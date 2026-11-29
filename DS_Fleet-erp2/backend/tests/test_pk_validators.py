"""Tests for Pakistan localization validators and invoice line other_charge_label."""
import pytest
from rest_framework.exceptions import ValidationError

from core.validators import (
    validate_phone_number,
    validate_ntn,
    validate_strn,
    validate_cnic,
)
from apps.billing.api.serializers import AddInvoiceLineSerializer, InvoiceLineSerializer
from apps.billing.services import add_invoice_line
from core.exceptions import BusinessRuleViolation
from apps.billing.models import InvoiceLine
from apps.platform.tests.factories import CompanyFactory, BranchFactory
from apps.masterdata.tests.factories import CustomerFactory
from apps.billing.tests.factories import InvoiceFactory


class TestPhoneValidator:
    """Test Pakistan phone validation (+92 with 9-10 digits)."""

    def test_valid_pakistan_mobile(self):
        # 10 digits after +92
        assert validate_phone_number("+92 300 1234567") == "+923001234567"
        assert validate_phone_number("+92-321-9876543") == "+923219876543"
        assert validate_phone_number("+923331112233") == "+923331112233"

    def test_valid_pakistan_landline(self):
        # 9 digits after +92 (e.g. Lahore 042-35870000)
        assert validate_phone_number("+92 42 3587000") == "+92423587000"
        # 10 digits landline
        assert validate_phone_number("+92 42 35870000") == "+924235870000"

    def test_invalid_pakistan_phone_too_short(self):
        # 8 digits after +92 -> invalid
        with pytest.raises(ValidationError):
            validate_phone_number("+92 42 123456")

    def test_invalid_pakistan_phone_too_long(self):
        # 11 digits after +92 -> invalid
        with pytest.raises(ValidationError):
            validate_phone_number("+92 300 12345678")

    def test_invalid_phone_characters(self):
        with pytest.raises(ValidationError):
            validate_phone_number("+92 300 ABCDEFG")


class TestTaxValidators:
    """Test NTN, STRN, and CNIC validators."""

    def test_valid_ntn(self):
        assert validate_ntn("1234567-8") == "1234567-8"
        assert validate_ntn(" 9876543-2 ") == "9876543-2"
        # Also auto-formats raw 8 digits
        assert validate_ntn("12345678") == "1234567-8"

    def test_invalid_ntn_formats(self):
        # Too short
        with pytest.raises(ValidationError):
            validate_ntn("123456-8")
        # Too long
        with pytest.raises(ValidationError):
            validate_ntn("123456789")
        # Letters
        with pytest.raises(ValidationError):
            validate_ntn("ABCDEFG-1")

    def test_valid_strn(self):
        assert validate_strn("1234567890123") == "1234567890123"
        assert validate_strn(" 12-34-5678901-23 ") == "1234567890123"

    def test_invalid_strn_formats(self):
        # 12 digits (too short)
        with pytest.raises(ValidationError):
            validate_strn("123456789012")
        # 14 digits (too long)
        with pytest.raises(ValidationError):
            validate_strn("12345678901234")
        # Letters
        with pytest.raises(ValidationError):
            validate_strn("123456789012A")

    def test_valid_cnic(self):
        assert validate_cnic("12345-1234567-1") == "12345-1234567-1"
        assert validate_cnic(" 35201-1234567-1 ") == "35201-1234567-1"
        # Auto-formats raw 13 digits
        assert validate_cnic("1234512345671") == "12345-1234567-1"

    def test_invalid_cnic_formats(self):
        # Too short
        with pytest.raises(ValidationError):
            validate_cnic("1234-1234567-1")
        # Too long
        with pytest.raises(ValidationError):
            validate_cnic("12345-12345678-1")
        # Letters
        with pytest.raises(ValidationError):
            validate_cnic("12345-123456A-1")


@pytest.mark.django_db
class TestInvoiceLineOtherCharge:
    """Test Item 11: Charge type 'other' requires other_charge_label; other types do not."""

    def test_serializer_other_charge_requires_label(self):
        # other without label -> validation error
        serializer = AddInvoiceLineSerializer(
            data={
                "description": "Labour handling",
                "quantity": 1,
                "rate": "1500.00",
                "charge_type": "other",
                "other_charge_label": "",
            }
        )
        assert not serializer.is_valid()
        assert "other_charge_label" in serializer.errors

    def test_serializer_other_charge_with_valid_label(self):
        # other with label -> valid
        serializer = AddInvoiceLineSerializer(
            data={
                "description": "Special crane fee",
                "quantity": 1,
                "rate": "2500.00",
                "charge_type": "other",
                "other_charge_label": "Crane offloading",
            }
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.validated_data["other_charge_label"] == "Crane offloading"

    def test_serializer_non_other_charge_does_not_require_label(self):
        # freight without other_charge_label -> valid
        serializer = AddInvoiceLineSerializer(
            data={
                "description": "Standard freight route",
                "quantity": 2,
                "rate": "5000.00",
                "charge_type": "freight",
            }
        )
        assert serializer.is_valid(), serializer.errors
        assert serializer.validated_data.get("other_charge_label") is None

    def test_service_add_invoice_line_saves_other_charge_label(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        customer = CustomerFactory(company=company, owner_branch=branch)
        invoice = InvoiceFactory(company=company, branch=branch, customer=customer, status="draft")

        from decimal import Decimal
        # Calling without label for 'other' raises BusinessRuleViolation
        with pytest.raises(BusinessRuleViolation, match="Specify charge is required"):
            add_invoice_line(
                invoice_id=invoice.id,
                description="Detention charge at port",
                quantity=Decimal("1"),
                rate=Decimal("3500.00"),
                charge_type="other",
                other_charge_label="",
            )

        line = add_invoice_line(
            invoice_id=invoice.id,
            description="Detention charge at port",
            quantity=Decimal("1"),
            rate=Decimal("3500.00"),
            charge_type="other",
            other_charge_label="Port detention",
        )
        assert line.charge_type == "other"
        assert line.other_charge_label == "Port detention"

        # Verify persisted to DB
        line.refresh_from_db()
        assert line.other_charge_label == "Port detention"
