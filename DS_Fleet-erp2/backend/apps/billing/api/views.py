from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from core.idempotency import handle_idempotency
from apps.billing.api.serializers import (
    AddInvoiceLineSerializer,
    CreateBlankInvoiceSerializer,
    CreateInvoiceFromJobsSerializer,
    CreateMonthlyInvoicesSerializer,
    CreateNoteSerializer,
    CreateRentalInvoiceSerializer,
    CreditDebitNoteSerializer,
    InvoiceLineSerializer,
    InvoiceSerializer,
    SetLineDiscountSerializer,
)
from apps.billing.models import CreditDebitNote, Invoice
from apps.billing.permissions import BillingPermission, NotesPermission
from apps.billing.services import (
    add_invoice_line,
    cancel_invoice,
    cancel_note,
    create_blank_invoice,
    create_invoice_from_jobs,
    create_monthly_invoices,
    create_note,
    create_rental_invoice,
    get_invoice_balance,
    set_line_discount,
    submit_invoice,
    submit_note,
)
from core.scoping import scope_queryset


class InvoiceViewSet(viewsets.ModelViewSet):
    serializer_class = InvoiceSerializer
    permission_classes = [BillingPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [filters.SearchFilter]
    search_fields = ["invoice_no", "customer__name", "customer_po_reference"]

    def get_queryset(self):
        qs = Invoice.objects.all().select_related(
            "customer", "branch", "currency", "contract", "company"
        ).prefetch_related("lines")
        return scope_queryset(qs, self.request.user)

    def partial_update(self, request, *args, **kwargs):
        invoice = self.get_object()
        if invoice.status != "draft":
            from core.exceptions import BusinessRuleViolation
            raise BusinessRuleViolation("Only draft invoices can be edited.")
        po_ref = request.data.get("customer_po_reference")
        if po_ref is not None:
            invoice.customer_po_reference = po_ref.strip() if isinstance(po_ref, str) else po_ref
            invoice.save(update_fields=["customer_po_reference", "updated_at"])
        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        def _do_create():
            serializer = CreateBlankInvoiceSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            invoice = create_blank_invoice(
                customer=data["customer_id"],
                branch=data["branch_id"],
                billing_basis=data["billing_basis"],
                invoice_date=data.get("invoice_date"),
                currency=data.get("currency_id"),
                contract=data.get("contract_id"),
                period_from=data.get("period_from"),
                period_to=data.get("period_to"),
                user=request.user,
            )
            return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("invoice", request, _do_create)

    @action(detail=False, methods=["post"], url_path="blank")
    def blank(self, request):
        return self.create(request)

    @action(detail=False, methods=["post"], url_path="from-jobs")
    def from_jobs(self, request):
        def _do_create():
            serializer = CreateInvoiceFromJobsSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            invoice = create_invoice_from_jobs(
                customer=data["customer_id"],
                job_ids=data["job_ids"],
                invoice_date=data.get("invoice_date"),
                billing_basis=data.get("billing_basis", "job"),
                user=request.user,
            )
            return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("invoice", request, _do_create)

    @action(detail=False, methods=["post"], url_path="monthly")
    def monthly(self, request):
        def _do_create():
            serializer = CreateMonthlyInvoicesSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            invoices = create_monthly_invoices(
                company=data["company_id"],
                period_from=data["period_from"],
                period_to=data["period_to"],
                invoice_date=data.get("invoice_date"),
                user=request.user,
            )
            return Response(InvoiceSerializer(invoices, many=True).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("invoice", request, _do_create)

    @action(detail=False, methods=["post"], url_path="rental")
    def rental(self, request):
        def _do_create():
            serializer = CreateRentalInvoiceSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            invoice = create_rental_invoice(
                contract=data["contract_id"],
                period_from=data["period_from"],
                period_to=data["period_to"],
                invoice_date=data.get("invoice_date"),
                branch=data.get("branch_id"),
                user=request.user,
            )
            return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("invoice", request, _do_create)

    @action(detail=True, methods=["post"], url_path="add-line")
    def add_line(self, request, pk=None):
        invoice = self.get_object()
        serializer = AddInvoiceLineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        line = add_invoice_line(
            invoice_id=invoice.id,
            description=data["description"],
            quantity=data["quantity"],
            rate=data["rate"],
            charge_type=data.get("charge_type", "other"),
            other_charge_label=data.get("other_charge_label"),
            tax_code=data.get("tax_code_id"),
            discount_amount=data.get("discount_amount", 0),
            job_id=data.get("job_id"),
            trip_id=data.get("trip_id"),
            job_charge_id=data.get("job_charge_id"),
            rate_card_line_id=data.get("rate_card_line_id"),
            user=request.user,
        )
        return Response(InvoiceLineSerializer(line).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="set-discount")
    def set_discount(self, request, pk=None):
        invoice = self.get_object()  # ensures invoice is within scoped permissions
        serializer = SetLineDiscountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        line_id = serializer.validated_data.get("line_id") or request.data.get("line_id")
        if not line_id:
            return Response({"error": "line_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        line = set_line_discount(
            line_id=line_id,
            discount_amount=serializer.validated_data["discount_amount"],
            user=request.user,
        )
        return Response(InvoiceLineSerializer(line).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="set-line-discount")
    def set_line_discount(self, request, pk=None):
        return self.set_discount(request, pk=pk)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        invoice = self.get_object()
        invoice = submit_invoice(invoice.id, user=request.user)
        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        invoice = self.get_object()
        invoice = cancel_invoice(invoice.id, user=request.user)
        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="balance")
    def balance(self, request, pk=None):
        invoice = self.get_object()
        bal = get_invoice_balance(invoice.id)
        return Response({"invoice_id": str(invoice.id), "balance": bal}, status=status.HTTP_200_OK)


class CreditDebitNoteViewSet(viewsets.ModelViewSet):
    serializer_class = CreditDebitNoteSerializer
    permission_classes = [NotesPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = CreditDebitNote.objects.all().select_related("invoice", "customer", "company")
        return scope_queryset(qs, self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = CreateNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        note = create_note(
            invoice_id=data["invoice_id"],
            note_type=data["note_type"],
            amount=data["amount"],
            reason=data["reason"],
            tax_amount=data.get("tax_amount"),
            user=request.user,
        )
        return Response(CreditDebitNoteSerializer(note).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        note = self.get_object()
        note = submit_note(note.id, user=request.user)
        return Response(CreditDebitNoteSerializer(note).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        note = self.get_object()
        note = cancel_note(note.id, user=request.user)
        return Response(CreditDebitNoteSerializer(note).data, status=status.HTTP_200_OK)
