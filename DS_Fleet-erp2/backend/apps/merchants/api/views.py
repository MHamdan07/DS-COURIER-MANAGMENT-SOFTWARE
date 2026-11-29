import uuid
from decimal import Decimal
from django.db import models, transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, OpenApiParameter

from apps.courier.models import Parcel, ParcelStatus, PaymentStatus
from apps.courier.api.serializers import ParcelDetailSerializer
from apps.courier.services.label import generate_batch_thermal_labels_pdf
from apps.courier.services.tariff import calculate_parcel_quote
from apps.masterdata.models import City, Customer
from apps.platform.models import Branch, Company
from apps.platform.services.number_sequence_service import get_next_number
from apps.merchants.models import MerchantProfile
from apps.merchants.services.bulk_upload import process_bulk_merchant_upload, sanitize_pakistan_phone
from apps.merchants.services.wallet import get_merchant_wallet_summary
from .serializers import (
    MerchantProfileSerializer,
    StoreOrderCreateSerializer,
    BulkUploadResponseSerializer,
)


def resolve_merchant_for_request(request):
    """
    Resolves the active merchant Customer profile from the authenticated user,
    or from the X-Merchant-Key header, or fallback to query param for admin testing.
    """
    # 1. Check API Key header
    api_key = request.headers.get("X-Merchant-Key") or request.headers.get("x-merchant-key")
    if api_key:
        profile = MerchantProfile.objects.select_related("customer", "company", "default_origin_branch").filter(
            api_key=api_key, is_active=True
        ).first()
        if profile:
            return profile.customer, profile

    # 2. Check authenticated user's linked merchant
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        profile = MerchantProfile.objects.select_related("customer", "company", "default_origin_branch").filter(
            user=user, is_active=True
        ).first()
        if profile:
            return profile.customer, profile

    # 3. Fallback: check query param or first active customer for dev/admin
    merchant_id = request.query_params.get("merchant_id") or request.data.get("merchant_id")
    if merchant_id:
        cust = Customer.objects.filter(id=merchant_id).first()
        if cust:
            prof = getattr(cust, "merchant_profile", None)
            return cust, prof

    # 4. Default fallback: first active customer
    cust = Customer.objects.filter(status="active").first()
    prof = getattr(cust, "merchant_profile", None) if cust else None
    return cust, prof


class MerchantBulkUploadView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Bulk Upload Parcels via CSV / Excel",
        request={"multipart/form-data": {"type": "object", "properties": {"file": {"type": "string", "format": "binary"}}}},
        responses={200: BulkUploadResponseSerializer},
    )
    def post(self, request):
        if "file" not in request.FILES:
            return Response({"error": "No file uploaded. Please provide a CSV or Excel file."}, status=status.HTTP_400_BAD_REQUEST)

        file_obj = request.FILES["file"]
        shipper, profile = resolve_merchant_for_request(request)
        if not shipper:
            return Response({"error": "No active merchant account associated with this request."}, status=status.HTTP_400_BAD_REQUEST)

        # Resolve origin branch
        origin_branch = None
        if profile and profile.default_origin_branch:
            origin_branch = profile.default_origin_branch
        else:
            branch_id = request.data.get("origin_branch")
            if branch_id:
                origin_branch = Branch.objects.filter(id=branch_id).first()
            if not origin_branch:
                origin_branch = Branch.objects.filter(company=shipper.company, status="active").first()

        if not origin_branch:
            return Response({"error": "Origin branch could not be resolved for booking."}, status=status.HTTP_400_BAD_REQUEST)

        result = process_bulk_merchant_upload(
            file_obj=file_obj,
            shipper=shipper,
            origin_branch=origin_branch,
            booked_by_user=request.user,
        )

        return Response(result, status=status.HTTP_200_OK if result["success"] else status.HTTP_400_BAD_REQUEST)


class MerchantWalletBalanceView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Get Merchant COD Wallet & Performance Metrics",
        responses={200: {"type": "object"}},
    )
    def get(self, request):
        shipper, _ = resolve_merchant_for_request(request)
        if not shipper:
            return Response({"error": "Merchant account not found."}, status=status.HTTP_404_NOT_FOUND)

        summary = get_merchant_wallet_summary(shipper)
        return Response(summary, status=status.HTTP_200_OK)


class MerchantStoreSyncView(APIView):
    """
    Publicly accessible endpoint for Shopify / WooCommerce stores using API key.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        summary="E-Commerce Store Order Booking API",
        request=StoreOrderCreateSerializer,
        parameters=[
            OpenApiParameter(name="X-Merchant-Key", location=OpenApiParameter.HEADER, description="Merchant API Key", required=True)
        ],
        responses={201: ParcelDetailSerializer},
    )
    def post(self, request):
        shipper, profile = resolve_merchant_for_request(request)
        if not profile or not profile.is_active:
            return Response(
                {"error": "Unauthorized: Invalid or missing X-Merchant-Key header."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = StoreOrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        company = profile.company
        origin_branch = profile.default_origin_branch or Branch.objects.filter(company=company, status="active").first()

        # Resolve destination city (by UUID or name)
        city_raw = data["destination_city"].strip()
        dest_city = None
        try:
            dest_city = City.objects.filter(id=city_raw).first()
        except Exception:
            pass

        if not dest_city:
            dest_city = City.objects.filter(name__iexact=city_raw).first()

        if not dest_city:
            return Response(
                {"error": f"Destination city '{city_raw}' is not currently serviceable."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        phone = sanitize_pakistan_phone(data["consignee_phone"])
        weight_val = data.get("weight_kg", Decimal("0.500"))
        cod_val = data.get("cod_amount", Decimal("0.00"))

        # 1. Atomic CN number
        try:
            tracking_number = get_next_number(company_id=company.id, branch_id=None, document_type="parcel")
        except Exception:
            import random
            tracking_number = f"CN-{timezone.now().year}-{random.randint(1000000, 9999999)}"

        # 2. Tariff calculation
        origin_city_id = origin_branch.city.id if getattr(origin_branch, "city", None) else None
        quote = calculate_parcel_quote(
            company_id=company.id,
            origin_city_id=origin_city_id,
            destination_city_id=dest_city.id,
            actual_weight_kg=weight_val,
            length_cm=data.get("length_cm", Decimal("15.0")),
            width_cm=data.get("width_cm", Decimal("15.0")),
            height_cm=data.get("height_cm", Decimal("10.0")),
            cod_amount=cod_val,
        )

        with transaction.atomic():
            parcel = Parcel.objects.create(
                company=company,
                origin_branch=origin_branch,
                destination_city=dest_city,
                shipper=shipper,
                tracking_number=tracking_number,
                merchant_reference_no=data.get("order_ref"),
                consignee_name=data["consignee_name"],
                consignee_phone=phone,
                consignee_address=data["consignee_address"],
                destination_zone=data.get("destination_zone"),
                actual_weight_kg=weight_val,
                length_cm=data.get("length_cm", Decimal("15.0")),
                width_cm=data.get("width_cm", Decimal("15.0")),
                height_cm=data.get("height_cm", Decimal("10.0")),
                cod_amount=cod_val,
                delivery_fee=Decimal(str(quote["delivery_fee"])),
                cod_fee=Decimal(str(quote["cod_fee"])),
                status=ParcelStatus.BOOKED,
                payment_status=PaymentStatus.UNPAID,
                special_instructions=data.get("special_instructions"),
            )

        output_serializer = ParcelDetailSerializer(parcel)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class MerchantShipmentsListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="List Merchant Shipments", responses={200: ParcelDetailSerializer(many=True)})
    def get(self, request):
        shipper, _ = resolve_merchant_for_request(request)
        if not shipper:
            return Response([], status=status.HTTP_200_OK)

        qs = Parcel.objects.filter(shipper=shipper).select_related("destination_city", "origin_branch").order_by("-created_at")

        status_param = request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)

        search = request.query_params.get("search")
        if search:
            search = search.strip()
            qs = qs.filter(
                models.Q(tracking_number__icontains=search)
                | models.Q(merchant_reference_no__icontains=search)
                | models.Q(consignee_name__icontains=search)
                | models.Q(consignee_phone__icontains=search)
            )

        serializer = ParcelDetailSerializer(qs[:100], many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class MerchantProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Get or Update Merchant Profile", responses={200: MerchantProfileSerializer})
    def get(self, request):
        shipper, profile = resolve_merchant_for_request(request)
        if not profile:
            # Auto-create profile if missing
            if shipper:
                profile = MerchantProfile.objects.create(
                    company=shipper.company,
                    customer=shipper,
                    user=request.user,
                    brand_name=shipper.name,
                )
            else:
                return Response({"error": "No merchant profile found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = MerchantProfileSerializer(profile)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request):
        shipper, profile = resolve_merchant_for_request(request)
        if not profile:
            return Response({"error": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)

        if "rotate_api_key" in request.data:
            profile.rotate_api_key()

        serializer = MerchantProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class MerchantBulkLabelsView(APIView):
    """Generates a single multi-page 4x6 PDF containing thermal shipping labels for a batch of parcels."""
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Download Batch Thermal Shipping Labels PDF")
    def post(self, request):
        tracking_numbers = request.data.get("tracking_numbers", [])
        if not isinstance(tracking_numbers, list) or not tracking_numbers:
            return Response({"error": "Provide a non-empty list of tracking_numbers."}, status=status.HTTP_400_BAD_REQUEST)

        shipper, _ = resolve_merchant_for_request(request)
        qs = Parcel.objects.filter(tracking_number__in=tracking_numbers).select_related(
            "origin_branch", "destination_city", "shipper"
        )
        if shipper:
            qs = qs.filter(shipper=shipper)

        parcels = list(qs)
        if not parcels:
            return Response({"error": "No matching parcels found for label generation."}, status=status.HTTP_404_NOT_FOUND)

        pdf_bytes = generate_batch_thermal_labels_pdf(parcels)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="momentum_bulk_labels.pdf"'
        return response
