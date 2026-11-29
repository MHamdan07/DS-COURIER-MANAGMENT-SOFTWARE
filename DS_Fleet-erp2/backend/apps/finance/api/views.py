from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from core.scoping import scope_queryset
from apps.finance.models import (
    APBalance,
    ARBalance,
    FinancialPosting,
    FinancialPostingLine,
    GLAccount,
    PostingRule,
)
from apps.finance.permissions import (
    CreditPositionPermission,
    FinanceConfigPermission,
    FinancePostPermission,
    FinanceReadPermission,
)
from apps.finance.services import get_customer_credit_position, retry_posting
from .serializers import (
    APBalanceSerializer,
    ARBalanceSerializer,
    CustomerCreditPositionSerializer,
    FinancialPostingLineSerializer,
    FinancialPostingSerializer,
    GLAccountSerializer,
    PostingRuleSerializer,
)


class GLAccountViewSet(viewsets.ModelViewSet):
    serializer_class = GLAccountSerializer
    permission_classes = [FinanceConfigPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = GLAccount.objects.all().select_related("company")
        return scope_queryset(qs, self.request.user)

    def perform_create(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(created_by=user_id, updated_by=user_id)

    def perform_update(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(updated_by=user_id)


class PostingRuleViewSet(viewsets.ModelViewSet):
    serializer_class = PostingRuleSerializer
    permission_classes = [FinanceConfigPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = PostingRule.objects.all().select_related(
            "company", "debit_gl_account", "credit_gl_account", "expense_category"
        )
        return scope_queryset(qs, self.request.user)

    def perform_create(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(created_by=user_id, updated_by=user_id)

    def perform_update(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(updated_by=user_id)


class FinancialPostingViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = FinancialPostingSerializer
    permission_classes = [FinanceReadPermission]

    def get_queryset(self):
        qs = FinancialPosting.objects.all().select_related(
            "company", "currency", "financial_period"
        ).prefetch_related(
            "lines__gl_account",
            "lines__cost_centre",
            "lines__vehicle",
            "lines__customer",
            "lines__vendor",
        )
        return scope_queryset(qs, self.request.user)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[FinancePostPermission],
        url_path="retry",
    )
    def retry(self, request, pk=None):
        posting = self.get_object()
        retried = retry_posting(posting, user=request.user)
        serializer = self.get_serializer(retried)
        return Response(serializer.data, status=status.HTTP_200_OK)


class FinancialPostingLineViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = FinancialPostingLineSerializer
    permission_classes = [FinanceReadPermission]

    def get_queryset(self):
        qs = FinancialPostingLine.objects.all().select_related(
            "financial_posting",
            "gl_account",
            "cost_centre",
            "vehicle",
            "customer",
            "vendor",
        )
        return scope_queryset(qs, self.request.user, company_field="financial_posting__company_id")


class ARBalanceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ARBalanceSerializer
    permission_classes = [FinanceReadPermission]

    def get_queryset(self):
        from decimal import Decimal
        from django.utils import timezone
        from apps.billing.models import Invoice, InvoiceStatus
        from apps.masterdata.models import Customer

        # Ensure all customers with posted invoices have an AR balance record
        customers_with_invoices = Customer.objects.filter(
            invoices__status=InvoiceStatus.POSTED
        ).distinct()
        for cust in customers_with_invoices:
            if not ARBalance.objects.filter(customer=cust).exists():
                ARBalance.objects.create(
                    customer=cust,
                    balance_amount=Decimal("0.00"),
                    overdue_amount=Decimal("0.00"),
                    as_of=timezone.now(),
                )

        qs = ARBalance.objects.all().select_related("customer")
        return scope_queryset(qs, self.request.user, company_field="customer__company_id")


class APBalanceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = APBalanceSerializer
    permission_classes = [FinanceReadPermission]

    def get_queryset(self):
        qs = APBalance.objects.all().select_related("vendor")
        return scope_queryset(qs, self.request.user, company_field="vendor__company_id")


class CustomerCreditPositionView(APIView):
    permission_classes = [CreditPositionPermission]

    def get(self, request, customer_id):
        data = get_customer_credit_position(customer_id, user=request.user)
        serializer = CustomerCreditPositionSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
