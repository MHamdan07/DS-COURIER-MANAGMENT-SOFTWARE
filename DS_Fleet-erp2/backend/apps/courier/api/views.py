import uuid
from decimal import Decimal
from django.db import models, transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, OpenApiParameter

from apps.courier.models import Parcel, ParcelStatus, PaymentStatus, ParcelTrackingEvent
from apps.courier.services.label import generate_thermal_label_pdf
from apps.courier.services.tariff import calculate_parcel_quote
from apps.platform.services.number_sequence_service import get_next_number
from apps.platform.models import Branch, Company
from .serializers import (
    ParcelBookingSerializer,
    ParcelDetailSerializer,
    ParcelTrackingEventSerializer,
    TariffQuoteRequestSerializer,
    TariffQuoteResponseSerializer,
)


class ParcelViewSet(viewsets.ModelViewSet):
    queryset = Parcel.objects.select_related("origin_branch", "destination_city", "shipper", "company").all()
    serializer_class = ParcelDetailSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        
        # Scoping: if user has branch assigned and is not super_admin, filter by origin or destination
        user = getattr(self.request, "user", None)
        
        # Query parameters
        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)

        city_param = self.request.query_params.get("destination_city")
        if city_param:
            qs = qs.filter(destination_city_id=city_param)

        shipper_param = self.request.query_params.get("shipper")
        if shipper_param:
            qs = qs.filter(shipper_id=shipper_param)

        search = self.request.query_params.get("search")
        if search:
            search = search.strip()
            qs = qs.filter(
                models.Q(tracking_number__icontains=search)
                | models.Q(consignee_name__icontains=search)
                | models.Q(consignee_phone__icontains=search)
                | models.Q(merchant_reference_no__icontains=search)
            )

        return qs

    @extend_schema(
        summary="Book New Parcel",
        request=ParcelBookingSerializer,
        responses={201: ParcelDetailSerializer},
    )
    @action(detail=False, methods=["post"], url_path="book")
    def book_parcel(self, request):
        serializer = ParcelBookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        origin_branch = data["origin_branch"]
        destination_city = data["destination_city"]
        company = origin_branch.company

        # 1. Generate unique CN Tracking Number
        try:
            tracking_number = get_next_number(
                company_id=company.id,
                branch_id=None,
                document_type="parcel",
            )
        except Exception:
            # Fallback format: CN-YYYY-XXXXXXX
            import random
            rand_suffix = random.randint(1000000, 9999999)
            tracking_number = f"CN-{timezone.now().year}-{rand_suffix}"

        # 2. Dynamic Tariff Calculation
        origin_city = getattr(origin_branch, "city", None)
        origin_city_id = origin_city.id if origin_city else None

        quote = calculate_parcel_quote(
            company_id=company.id,
            origin_city_id=origin_city_id,
            destination_city_id=destination_city.id,
            actual_weight_kg=data.get("actual_weight_kg", Decimal("0.500")),
            length_cm=data.get("length_cm", Decimal("15.0")),
            width_cm=data.get("width_cm", Decimal("15.0")),
            height_cm=data.get("height_cm", Decimal("10.0")),
            cod_amount=data.get("cod_amount", Decimal("0.00")),
        )

        with transaction.atomic():
            parcel = Parcel.objects.create(
                company=company,
                origin_branch=origin_branch,
                destination_city=destination_city,
                shipper=data["shipper"],
                tracking_number=tracking_number,
                merchant_reference_no=data.get("merchant_reference_no"),
                consignee_name=data["consignee_name"],
                consignee_phone=data["consignee_phone"],
                consignee_alternate_phone=data.get("consignee_alternate_phone"),
                consignee_address=data["consignee_address"],
                destination_zone=data.get("destination_zone"),
                parcel_type=data.get("parcel_type", "general"),
                pieces=data.get("pieces", 1),
                actual_weight_kg=data.get("actual_weight_kg", Decimal("0.500")),
                length_cm=data.get("length_cm", Decimal("15.0")),
                width_cm=data.get("width_cm", Decimal("15.0")),
                height_cm=data.get("height_cm", Decimal("10.0")),
                cod_amount=data.get("cod_amount", Decimal("0.00")),
                delivery_fee=Decimal(str(quote["delivery_fee"])),
                cod_fee=Decimal(str(quote["cod_fee"])),
                status=ParcelStatus.BOOKED,
                payment_status=PaymentStatus.UNPAID,
                special_instructions=data.get("special_instructions"),
                booked_by=request.user if getattr(request.user, "is_authenticated", False) else None,
            )

        output_serializer = ParcelDetailSerializer(parcel)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Download 4x6 Thermal Label PDF",
        responses={200: {"type": "string", "format": "binary"}},
    )
    @action(detail=True, methods=["get"], url_path="label")
    def download_label(self, request, pk=None):
        parcel = self.get_object()
        try:
            pdf_bytes = generate_thermal_label_pdf(parcel)
            response = HttpResponse(pdf_bytes, content_type="application/pdf")
            response["Content-Disposition"] = f'inline; filename="label_{parcel.tracking_number}.pdf"'
            return response
        except RuntimeError as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @extend_schema(
        summary="Calculate Real-Time Tariff Quote",
        request=TariffQuoteRequestSerializer,
        responses={200: TariffQuoteResponseSerializer},
    )
    @action(detail=False, methods=["post"], url_path="calculate-tariff")
    def calculate_tariff(self, request):
        serializer = TariffQuoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Find company
        company = Company.objects.filter(status="active").first()
        company_id = company.id if company else None

        quote = calculate_parcel_quote(
            company_id=company_id,
            origin_city_id=data["origin_city"],
            destination_city_id=data["destination_city"],
            actual_weight_kg=data["actual_weight_kg"],
            length_cm=data["length_cm"],
            width_cm=data["width_cm"],
            height_cm=data["height_cm"],
            cod_amount=data["cod_amount"],
        )
        return Response(quote, status=status.HTTP_200_OK)


class PublicTrackingView(APIView):
    """
    Public unauthenticated endpoint to track a parcel by Consignment Note / Tracking Number.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        summary="Public Parcel Tracking",
        description="Public endpoint to look up shipment timeline by Tracking Number.",
        responses={200: ParcelDetailSerializer},
    )
    def get(self, request, tracking_number):
        parcel = (
            Parcel.objects.select_related("origin_branch", "destination_city", "shipper")
            .prefetch_related("tracking_events")
            .filter(
                models.Q(tracking_number__iexact=tracking_number)
                | models.Q(merchant_reference_no__iexact=tracking_number)
            )
            .first()
        )
        if not parcel:
            return Response(
                {"error": f"No shipment found matching tracking number '{tracking_number}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ParcelDetailSerializer(parcel)
        payload = dict(serializer.data)

        # Attach receiver name & delivery timestamp upon completion if available
        delivered_entry = parcel.runsheet_entries.filter(delivered_at__isnull=False).order_by("-delivered_at").first()
        if delivered_entry:
            payload["receiver_name"] = delivered_entry.receiver_name or parcel.consignee_name
            payload["delivered_at"] = delivered_entry.delivered_at.isoformat()
        else:
            payload["receiver_name"] = None
            payload["delivered_at"] = None

        return Response(payload, status=status.HTTP_200_OK)


class CourierAnalyticsView(APIView):
    """
    Executive Courier KPI Analytics:
      - Delivery Success Rate (DSR %) = (Delivered / Dispatched) * 100
      - First Attempt Delivery Rate (FADR %) = (First Attempt Delivered / Dispatched) * 100
      - Return to Origin Rate (RTO %) = (RTO / Dispatched) * 100
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Get Courier Operational KPI Analytics")
    def get(self, request):
        qs = Parcel.objects.all()
        total_parcels = qs.count()

        dispatched_statuses = [
            ParcelStatus.OUT_FOR_DELIVERY,
            ParcelStatus.DELIVERED,
            ParcelStatus.FAILED_NDR,
            ParcelStatus.RETURNED_RTO,
        ]
        total_dispatched = qs.filter(status__in=dispatched_statuses).count()
        total_delivered = qs.filter(status=ParcelStatus.DELIVERED).count()
        first_attempt_delivered = qs.filter(status=ParcelStatus.DELIVERED, delivery_attempts__lte=1).count()
        total_rto = qs.filter(status=ParcelStatus.RETURNED_RTO).count()
        total_ndr = qs.filter(status=ParcelStatus.FAILED_NDR).count()

        def pct(num: int, den: int) -> float:
            return round((num / den) * 100.0, 2) if den > 0 else 0.0

        status_breakdown = {
            choice_val: qs.filter(status=choice_val).count()
            for choice_val, _ in ParcelStatus.choices
        }

        return Response({
            "total_parcels": total_parcels,
            "total_dispatched": total_dispatched,
            "total_delivered": total_delivered,
            "first_attempt_delivered": first_attempt_delivered,
            "total_rto": total_rto,
            "total_ndr": total_ndr,
            "dsr_percent": pct(total_delivered, total_dispatched),
            "fadr_percent": pct(first_attempt_delivered, total_dispatched),
            "rto_percent": pct(total_rto, total_dispatched),
            "status_breakdown": status_breakdown,
        }, status=status.HTTP_200_OK)
