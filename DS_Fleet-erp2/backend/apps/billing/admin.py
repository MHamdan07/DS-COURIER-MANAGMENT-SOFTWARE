from django.contrib import admin
from apps.billing.models import CreditDebitNote, Invoice, InvoiceLine


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0
    readonly_fields = ["amount", "line_total", "created_at", "updated_at"]


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ["invoice_no", "company", "branch", "customer", "billing_basis", "invoice_date", "total_amount", "status"]
    list_filter = ["status", "billing_basis", "company", "branch"]
    search_fields = ["invoice_no", "customer__name"]
    readonly_fields = ["total_amount", "created_at", "updated_at"]
    inlines = [InvoiceLineInline]


@admin.register(CreditDebitNote)
class CreditDebitNoteAdmin(admin.ModelAdmin):
    list_display = ["note_no", "note_type", "company", "invoice", "customer", "amount", "total_amount", "status"]
    list_filter = ["note_type", "status", "company"]
    search_fields = ["note_no", "invoice__invoice_no", "customer__name"]
    readonly_fields = ["total_amount", "created_at", "updated_at"]
