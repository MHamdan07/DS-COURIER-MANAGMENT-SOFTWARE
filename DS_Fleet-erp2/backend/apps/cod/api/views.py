from django.core.exceptions import ValidationError
from django.http import HttpResponse
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cod.models import MerchantPayout, RiderCashSettlement
from apps.cod.services.payout import (
    calculate_merchant_payout_preview,
    generate_merchant_payout,
    generate_remittance_advice_pdf,
)
from apps.cod.services.settlement import settle_rider_runsheet
from apps.courier.models import ParcelStatus, PaymentStatus
from apps.lastmile.api.serializers import DeliveryRunsheetSerializer
from apps.lastmile.models import DeliveryRunsheet, RunsheetStatus
from apps.masterdata.models import Customer
from apps.platform.models import Company

from .serializers import (
    GeneratePayoutInputSerializer,
    MerchantPayoutSerializer,
    RiderCashSettlementSerializer,
    SettleRunsheetInputSerializer,
)


class CashierPendingRunsheetsView(APIView):
    """Lists dispatched runsheets awaiting physical cash close by branch cashier."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        dispatched = DeliveryRunsheet.objects.filter(
            status=RunsheetStatus.DISPATCHED
        ).select_related("branch", "rider").order_by("-dispatched_at")

        settled = RiderCashSettlement.objects.select_related(
            "runsheet", "runsheet__rider", "branch"
        ).order_by("-settled_at")[:30]

        return Response({
            "pending_runsheets": DeliveryRunsheetSerializer(dispatched, many=True).data,
            "recent_settlements": RiderCashSettlementSerializer(settled, many=True).data,
        })


class CashierSettleRunsheetView(APIView):
    """Closes a rider runsheet against physical cash received at branch counter."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = SettleRunsheetInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            res = settle_rider_runsheet(
                runsheet_id=data["runsheet_id"],
                cashier_user=request.user,
                physical_cash_received=data["physical_cash_received"],
                notes=data.get("notes", ""),
            )
            return Response(res, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)


class MerchantPayoutViewSet(viewsets.ReadOnlyModelViewSet):
    """Merchant COD remittance payouts, eligible balance preview, and PDF advice."""
    serializer_class = MerchantPayoutSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return MerchantPayout.objects.select_related("merchant").prefetch_related("items__parcel").order_by("-created_at")

    @action(detail=False, methods=["get"], url_path="eligible")
    def eligible(self, request):
        """Lists merchants with DEPOSITED delivered COD parcels ready for payout."""
        merchant_ids = (
            Customer.objects.filter(
                shipped_parcels__status=ParcelStatus.DELIVERED,
                shipped_parcels__payment_status=PaymentStatus.DEPOSITED,
            )
            .distinct()
        )
        previews = [calculate_merchant_payout_preview(m) for m in merchant_ids]
        return Response(previews, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        serializer = GeneratePayoutInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            merchant = Customer.objects.get(id=data["merchant_id"])
        except Customer.DoesNotExist:
            return Response({"error": "Merchant customer not found."}, status=status.HTTP_404_NOT_FOUND)

        company = getattr(merchant, "company", None) or Company.objects.first()
        try:
            payout = generate_merchant_payout(
                company=company,
                merchant_customer=merchant,
                created_by=request.user,
                bank_reference=data.get("bank_reference", ""),
            )
            return Response(MerchantPayoutSerializer(payout).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["get"], url_path="advice-pdf")
    def advice_pdf(self, request, pk=None):
        payout = self.get_object()
        pdf_bytes = generate_remittance_advice_pdf(payout)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{payout.payout_no}_remittance_advice.pdf"'
        return response
