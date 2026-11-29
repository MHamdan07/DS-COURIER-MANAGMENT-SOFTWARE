from decimal import Decimal
from rest_framework import serializers
from apps.finance.models import (
    APBalance,
    ARBalance,
    FinancialPosting,
    FinancialPostingLine,
    GLAccount,
    PostingRule,
)


class GLAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = GLAccount
        fields = [
            "id",
            "company",
            "account_code",
            "name",
            "account_type",
            "oracle_ref",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]


class PostingRuleSerializer(serializers.ModelSerializer):
    debit_gl_account_code = serializers.CharField(source="debit_gl_account.account_code", read_only=True)
    credit_gl_account_code = serializers.CharField(source="credit_gl_account.account_code", read_only=True)
    expense_category_code = serializers.CharField(source="expense_category.code", read_only=True)
    expense_category_name = serializers.CharField(source="expense_category.name", read_only=True)

    class Meta:
        model = PostingRule
        fields = [
            "id",
            "company",
            "event_type",
            "expense_category",
            "expense_category_code",
            "expense_category_name",
            "charge_type",
            "debit_gl_account",
            "debit_gl_account_code",
            "credit_gl_account",
            "credit_gl_account_code",
            "status",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "updated_by"]

    def validate(self, attrs):
        debit = attrs.get("debit_gl_account") or getattr(self.instance, "debit_gl_account", None)
        credit = attrs.get("credit_gl_account") or getattr(self.instance, "credit_gl_account", None)
        if debit and credit and debit == credit:
            raise serializers.ValidationError("Debit GL account and Credit GL account must be different.")
        return attrs


class FinancialPostingLineSerializer(serializers.ModelSerializer):
    gl_account_code = serializers.CharField(source="gl_account.account_code", read_only=True)
    gl_account_name = serializers.CharField(source="gl_account.name", read_only=True)
    cost_centre_code = serializers.CharField(source="cost_centre.code", read_only=True)
    vehicle_unit_no = serializers.CharField(source="vehicle.unit_no", read_only=True)
    customer_code = serializers.CharField(source="customer.customer_code", read_only=True)
    vendor_code = serializers.CharField(source="vendor.vendor_code", read_only=True)

    class Meta:
        model = FinancialPostingLine
        fields = [
            "id",
            "financial_posting",
            "gl_account",
            "gl_account_code",
            "gl_account_name",
            "cost_centre",
            "cost_centre_code",
            "vehicle",
            "vehicle_unit_no",
            "customer",
            "customer_code",
            "vendor",
            "vendor_code",
            "debit",
            "credit",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class FinancialPostingSerializer(serializers.ModelSerializer):
    lines = FinancialPostingLineSerializer(many=True, read_only=True)
    currency_code = serializers.CharField(source="currency.code", read_only=True)
    financial_period_name = serializers.SerializerMethodField()
    source_document_number = serializers.SerializerMethodField()

    class Meta:
        model = FinancialPosting
        fields = [
            "id",
            "company",
            "posting_no",
            "source_type",
            "source_id",
            "source_document_number",
            "financial_period",
            "financial_period_name",
            "posting_date",
            "currency",
            "currency_code",
            "total_debit",
            "total_credit",
            "status",
            "oracle_batch_ref",
            "sent_at",
            "error_message",
            "lines",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_financial_period_name(self, obj) -> str:
        if obj.financial_period:
            return obj.financial_period.name
        from apps.platform.models import FinancialPeriod
        period = FinancialPeriod.objects.filter(
            company=obj.company,
            start_date__lte=obj.posting_date,
            end_date__gte=obj.posting_date,
        ).first()
        if period:
            return period.name
        month_str = obj.posting_date.strftime("%b %Y")
        return f"{month_str} – FY{obj.posting_date.year} P{obj.posting_date.month}"

    def get_source_document_number(self, obj) -> str | None:
        try:
            if obj.source_type == "invoice":
                from apps.billing.models import Invoice
                return Invoice.objects.filter(id=obj.source_id).values_list("invoice_no", flat=True).first()
            elif obj.source_type == "credit_note":
                from apps.billing.models import CreditNote
                return CreditNote.objects.filter(id=obj.source_id).values_list("credit_note_no", flat=True).first()
            elif obj.source_type == "debit_note":
                from apps.billing.models import DebitNote
                return DebitNote.objects.filter(id=obj.source_id).values_list("debit_note_no", flat=True).first()
            elif obj.source_type == "maintenance_job":
                from apps.maintenance.models import MaintenanceJob
                return MaintenanceJob.objects.filter(id=obj.source_id).values_list("job_card_no", flat=True).first()
            elif obj.source_type == "stock_movement":
                from apps.maintenance.models import StockMovement
                sm = StockMovement.objects.filter(id=obj.source_id).select_related("maintenance_job").first()
                if sm:
                    if sm.maintenance_job:
                        return f"{sm.movement_no} (Job {sm.maintenance_job.job_card_no})"
                    return sm.movement_no
                return None
            elif obj.source_type == "expense":
                from apps.costs.models import Expense
                return Expense.objects.filter(id=obj.source_id).values_list("expense_no", flat=True).first()
            elif obj.source_type == "fuel":
                from apps.fleet.models import FuelTransaction
                return FuelTransaction.objects.filter(id=obj.source_id).values_list("transaction_no", flat=True).first()
            elif obj.source_type == "advance":
                from apps.costs.models import DriverAdvance
                return DriverAdvance.objects.filter(id=obj.source_id).values_list("advance_no", flat=True).first()
        except Exception:
            pass
        return None


def _calculate_customer_aging(customer):
    from apps.billing.models import Invoice, InvoiceStatus
    from django.utils import timezone
    today = timezone.localdate()
    invoices = Invoice.objects.filter(customer=customer, status=InvoiceStatus.POSTED)
    total = Decimal("0.00")
    current = Decimal("0.00")
    aging_1_30 = Decimal("0.00")
    aging_31_60 = Decimal("0.00")
    aging_61_90 = Decimal("0.00")
    aging_90_plus = Decimal("0.00")

    for inv in invoices:
        amount = inv.total_amount or Decimal("0.00")
        total += amount
        due = inv.due_date or today
        days_overdue = (today - due).days
        if days_overdue <= 0:
            current += amount
        elif 1 <= days_overdue <= 30:
            aging_1_30 += amount
        elif 31 <= days_overdue <= 60:
            aging_31_60 += amount
        elif 61 <= days_overdue <= 90:
            aging_61_90 += amount
        else:
            aging_90_plus += amount

    return {
        "erp_open_invoices_total": str(total),
        "current_amount": str(current),
        "aging_1_30": str(aging_1_30),
        "aging_31_60": str(aging_31_60),
        "aging_61_90": str(aging_61_90),
        "aging_90_plus": str(aging_90_plus),
    }


class ARBalanceSerializer(serializers.ModelSerializer):
    customer_code = serializers.CharField(source="customer.customer_code", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    balance_amount = serializers.SerializerMethodField()
    overdue_amount = serializers.SerializerMethodField()
    erp_open_invoices_total = serializers.SerializerMethodField()
    current_amount = serializers.SerializerMethodField()
    aging_1_30 = serializers.SerializerMethodField()
    aging_31_60 = serializers.SerializerMethodField()
    aging_61_90 = serializers.SerializerMethodField()
    aging_90_plus = serializers.SerializerMethodField()
    oracle_balance_amount = serializers.DecimalField(source="balance_amount", max_digits=18, decimal_places=2, read_only=True)
    oracle_overdue_amount = serializers.DecimalField(source="overdue_amount", max_digits=18, decimal_places=2, read_only=True)
    oracle_last_sync = serializers.DateTimeField(source="as_of", read_only=True)

    class Meta:
        model = ARBalance
        fields = [
            "id",
            "customer",
            "customer_code",
            "customer_name",
            "balance_amount",
            "overdue_amount",
            "as_of",
            "erp_open_invoices_total",
            "current_amount",
            "aging_1_30",
            "aging_31_60",
            "aging_61_90",
            "aging_90_plus",
            "oracle_balance_amount",
            "oracle_overdue_amount",
            "oracle_last_sync",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def _get_aging(self, obj):
        if not hasattr(obj, "_aging_cache"):
            obj._aging_cache = _calculate_customer_aging(obj.customer)
        return obj._aging_cache

    def get_balance_amount(self, obj) -> str:
        oracle_bal = getattr(obj, "balance_amount", None) or Decimal("0.00")
        aging = self._get_aging(obj)
        erp_total = Decimal(aging["erp_open_invoices_total"])
        total = (oracle_bal + erp_total) if oracle_bal > 0 else erp_total
        return str(total)

    def get_overdue_amount(self, obj) -> str:
        oracle_overdue = getattr(obj, "overdue_amount", None) or Decimal("0.00")
        aging = self._get_aging(obj)
        erp_overdue = (
            Decimal(aging["aging_1_30"])
            + Decimal(aging["aging_31_60"])
            + Decimal(aging["aging_61_90"])
            + Decimal(aging["aging_90_plus"])
        )
        total = (oracle_overdue + erp_overdue) if oracle_overdue > 0 else erp_overdue
        return str(total)

    def get_erp_open_invoices_total(self, obj) -> str:
        return self._get_aging(obj)["erp_open_invoices_total"]

    def get_current_amount(self, obj) -> str:
        return self._get_aging(obj)["current_amount"]

    def get_aging_1_30(self, obj) -> str:
        return self._get_aging(obj)["aging_1_30"]

    def get_aging_31_60(self, obj) -> str:
        return self._get_aging(obj)["aging_31_60"]

    def get_aging_61_90(self, obj) -> str:
        return self._get_aging(obj)["aging_61_90"]

    def get_aging_90_plus(self, obj) -> str:
        return self._get_aging(obj)["aging_90_plus"]


class APBalanceSerializer(serializers.ModelSerializer):
    vendor_code = serializers.CharField(source="vendor.vendor_code", read_only=True)
    vendor_name = serializers.CharField(source="vendor.name", read_only=True)
    oracle_balance_amount = serializers.DecimalField(source="balance_amount", max_digits=18, decimal_places=2, read_only=True)
    oracle_last_sync = serializers.DateTimeField(source="as_of", read_only=True)

    class Meta:
        model = APBalance
        fields = [
            "id",
            "vendor",
            "vendor_code",
            "vendor_name",
            "balance_amount",
            "as_of",
            "oracle_balance_amount",
            "oracle_last_sync",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CustomerCreditPositionSerializer(serializers.Serializer):
    customer_id = serializers.UUIDField()
    credit_limit = serializers.DecimalField(max_digits=18, decimal_places=2)
    ar_balance = serializers.DecimalField(max_digits=18, decimal_places=2)
    unposted_invoices = serializers.DecimalField(max_digits=18, decimal_places=2)
    available = serializers.DecimalField(max_digits=18, decimal_places=2)
    erp_open_invoices = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    oracle_last_sync = serializers.DateTimeField(required=False, allow_null=True)
    current_amount = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    aging_1_30 = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    aging_31_60 = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    aging_61_90 = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    aging_90_plus = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
