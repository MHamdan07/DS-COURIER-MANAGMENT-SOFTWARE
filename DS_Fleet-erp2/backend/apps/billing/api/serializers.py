from decimal import Decimal
from rest_framework import serializers
from apps.billing.models import (
    BillingBasis,
    ChargeType,
    CreditDebitNote,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    NoteStatus,
    NoteType,
)


class InvoiceLineSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    line_total = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    tax_rate = serializers.DecimalField(max_digits=7, decimal_places=4, coerce_to_string=True, read_only=True, source="effective_tax_rate")
    tax_code_name = serializers.CharField(source="tax_code.name", read_only=True, default="")
    tax_code_code = serializers.CharField(source="tax_code.code", read_only=True, default="")
    job_no = serializers.CharField(source="job.job_no", read_only=True)
    trip_no = serializers.CharField(source="trip.trip_no", read_only=True)
    job_po_reference = serializers.CharField(source="job.rrr.customer_reference", read_only=True)

    class Meta:
        model = InvoiceLine
        fields = [
            "id",
            "invoice",
            "job",
            "job_no",
            "job_po_reference",
            "trip",
            "trip_no",
            "job_charge",
            "rate_card_line",
            "charge_type",
            "other_charge_label",
            "description",
            "quantity",
            "rate",
            "amount",
            "discount_amount",
            "tax_code",
            "tax_code_name",
            "tax_code_code",
            "tax_rate",
            "tax_amount",
            "line_total",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "job_no",
            "job_po_reference",
            "trip_no",
            "amount",
            "tax_code_name",
            "tax_code_code",
            "tax_rate",
            "line_total",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


    def validate(self, attrs):
        charge_type = attrs.get("charge_type", getattr(self.instance, "charge_type", None))
        other_charge_label = attrs.get("other_charge_label")
        if other_charge_label is None and self.instance:
            other_charge_label = getattr(self.instance, "other_charge_label", None)

        if charge_type == ChargeType.OTHER:
            if not other_charge_label or not str(other_charge_label).strip():
                raise serializers.ValidationError(
                    {"other_charge_label": "Specify charge is required when charge type is 'Other'."}
                )
            if len(str(other_charge_label).strip()) > 100:
                raise serializers.ValidationError(
                    {"other_charge_label": "Specify charge cannot exceed 100 characters."}
                )
            attrs["other_charge_label"] = str(other_charge_label).strip()
        else:
            if "other_charge_label" in attrs:
                attrs["other_charge_label"] = None

        return super().validate(attrs)


class InvoiceSerializer(serializers.ModelSerializer):
    lines = InvoiceLineSerializer(many=True, read_only=True)
    total_amount = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_has_tax_code = serializers.SerializerMethodField()
    has_custom_payment_terms = serializers.SerializerMethodField()
    customer_po_reference = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    billing_contact = serializers.SerializerMethodField()
    posting_status = serializers.SerializerMethodField()
    posting_error = serializers.SerializerMethodField()
    posting_id = serializers.SerializerMethodField()
    control_flags = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "company",
            "branch",
            "invoice_no",
            "customer",
            "customer_name",
            "customer_has_tax_code",
            "has_custom_payment_terms",
            "customer_po_reference",
            "billing_contact",
            "contract",
            "billing_basis",
            "invoice_date",
            "due_date",
            "period_from",
            "period_to",
            "currency",
            "subtotal",
            "discount_amount",
            "tax_amount",
            "total_amount",
            "status",
            "posting_status",
            "posting_error",
            "posting_id",
            "control_flags",
            "lines",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "invoice_no",
            "subtotal",
            "discount_amount",
            "tax_amount",
            "total_amount",
            "status",
            "posting_status",
            "posting_error",
            "posting_id",
            "control_flags",
            "billing_contact",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]

    def _get_posting(self, obj):
        if not hasattr(obj, "_cached_posting"):
            from apps.finance.models import FinancialPosting
            obj._cached_posting = FinancialPosting.objects.filter(
                source_type="invoice",
                source_id=obj.id,
            ).first()
        return obj._cached_posting

    def get_posting_status(self, obj):
        p = self._get_posting(obj)
        return p.status if p else None

    def get_posting_error(self, obj):
        p = self._get_posting(obj)
        return p.error_message if (p and p.status == "failed") else None

    def get_posting_id(self, obj):
        p = self._get_posting(obj)
        return str(p.id) if p else None

    def get_control_flags(self, obj) -> list[str]:
        flags = []
        from apps.operations.models import OperationException
        if OperationException.objects.filter(
            source_entity_type="invoice",
            source_entity_id=obj.id,
            exception_type="no_approval_rule",
            status="open",
        ).exists():
            flags.append("Auto-approved — no approval rule configured")
        return flags

    def get_customer_has_tax_code(self, obj):
        return bool(obj.customer and getattr(obj.customer, "default_tax_code_id", None))

    def get_has_custom_payment_terms(self, obj):
        if not obj.customer:
            return True
        return obj.customer.payment_terms_days is not None and obj.customer.payment_terms_days > 0

    def get_billing_contact(self, obj):
        if not obj.customer:
            return None
        contact = (
            obj.customer.contacts.filter(contact_role="billing").first()
            or obj.customer.contacts.first()
        )
        if not contact:
            return None
        return {
            "id": str(contact.id),
            "name": contact.name,
            "role": contact.contact_role,
            "phone": contact.phone,
            "email": contact.email,
        }


class CreditDebitNoteSerializer(serializers.ModelSerializer):
    total_amount = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)

    class Meta:
        model = CreditDebitNote
        fields = [
            "id",
            "company",
            "note_no",
            "note_type",
            "invoice",
            "customer",
            "reason",
            "amount",
            "tax_amount",
            "total_amount",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = [
            "id",
            "note_no",
            "total_amount",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]


# Action input serializers
class CreateBlankInvoiceSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    branch_id = serializers.UUIDField()
    billing_basis = serializers.ChoiceField(choices=BillingBasis.choices)
    invoice_date = serializers.DateField(required=False, allow_null=True)
    currency_id = serializers.UUIDField(required=False, allow_null=True)
    contract_id = serializers.UUIDField(required=False, allow_null=True)
    period_from = serializers.DateField(required=False, allow_null=True)
    period_to = serializers.DateField(required=False, allow_null=True)
    customer_po_reference = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class CreateInvoiceFromJobsSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    job_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    invoice_date = serializers.DateField(required=False, allow_null=True)
    billing_basis = serializers.ChoiceField(
        choices=[BillingBasis.JOB, BillingBasis.TRIP],
        default=BillingBasis.JOB,
    )


class CreateMonthlyInvoicesSerializer(serializers.Serializer):
    company_id = serializers.UUIDField()
    period_from = serializers.DateField()
    period_to = serializers.DateField()
    invoice_date = serializers.DateField(required=False, allow_null=True)


class CreateRentalInvoiceSerializer(serializers.Serializer):
    contract_id = serializers.UUIDField()
    period_from = serializers.DateField()
    period_to = serializers.DateField()
    invoice_date = serializers.DateField(required=False, allow_null=True)
    branch_id = serializers.UUIDField(required=False, allow_null=True)


class AddInvoiceLineSerializer(serializers.Serializer):
    description = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2)
    rate = serializers.DecimalField(max_digits=18, decimal_places=2)
    charge_type = serializers.ChoiceField(choices=ChargeType.choices, default=ChargeType.OTHER)
    other_charge_label = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    tax_code_id = serializers.UUIDField(required=False, allow_null=True)
    discount_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    job_id = serializers.UUIDField(required=False, allow_null=True)
    trip_id = serializers.UUIDField(required=False, allow_null=True)
    job_charge_id = serializers.UUIDField(required=False, allow_null=True)
    rate_card_line_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs):
        charge_type = attrs.get("charge_type", ChargeType.OTHER)
        other_charge_label = attrs.get("other_charge_label")
        if charge_type == ChargeType.OTHER:
            if not other_charge_label or not str(other_charge_label).strip():
                raise serializers.ValidationError(
                    {"other_charge_label": "Specify charge is required when charge type is 'Other'."}
                )
            if len(str(other_charge_label).strip()) > 100:
                raise serializers.ValidationError(
                    {"other_charge_label": "Specify charge cannot exceed 100 characters."}
                )
            attrs["other_charge_label"] = str(other_charge_label).strip()
        else:
            attrs["other_charge_label"] = None
        return attrs


class SetLineDiscountSerializer(serializers.Serializer):
    line_id = serializers.UUIDField(required=False, allow_null=True)
    discount_amount = serializers.DecimalField(max_digits=18, decimal_places=2)


class CreateNoteSerializer(serializers.Serializer):
    invoice_id = serializers.UUIDField()
    note_type = serializers.ChoiceField(choices=NoteType.choices)
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    reason = serializers.CharField()
    tax_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
