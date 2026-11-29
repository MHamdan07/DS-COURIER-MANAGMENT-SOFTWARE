from django.contrib import admin
from apps.finance.models import (
    APBalance,
    ARBalance,
    FinancialPosting,
    FinancialPostingLine,
    GLAccount,
    PostingRule,
)


@admin.register(GLAccount)
class GLAccountAdmin(admin.ModelAdmin):
    list_display = ["account_code", "name", "account_type", "status", "company", "oracle_ref"]
    list_filter = ["account_type", "status", "company"]
    search_fields = ["account_code", "name", "oracle_ref"]


@admin.register(PostingRule)
class PostingRuleAdmin(admin.ModelAdmin):
    list_display = ["event_type", "charge_type", "expense_category", "debit_gl_account", "credit_gl_account", "status", "company"]
    list_filter = ["event_type", "status", "company"]


class FinancialPostingLineInline(admin.TabularInline):
    model = FinancialPostingLine
    extra = 0
    readonly_fields = [
        "gl_account",
        "cost_centre",
        "vehicle",
        "customer",
        "vendor",
        "debit",
        "credit",
        "description",
    ]


@admin.register(FinancialPosting)
class FinancialPostingAdmin(admin.ModelAdmin):
    list_display = [
        "posting_no",
        "source_type",
        "source_id",
        "posting_date",
        "total_debit",
        "total_credit",
        "status",
        "oracle_batch_ref",
        "sent_at",
    ]
    list_filter = ["source_type", "status", "company", "posting_date"]
    search_fields = ["posting_no", "oracle_batch_ref"]
    inlines = [FinancialPostingLineInline]


@admin.register(ARBalance)
class ARBalanceAdmin(admin.ModelAdmin):
    list_display = ["customer", "balance_amount", "overdue_amount", "as_of"]
    search_fields = ["customer__customer_code", "customer__name"]


@admin.register(APBalance)
class APBalanceAdmin(admin.ModelAdmin):
    list_display = ["vendor", "balance_amount", "as_of"]
    search_fields = ["vendor__vendor_code", "vendor__name"]
