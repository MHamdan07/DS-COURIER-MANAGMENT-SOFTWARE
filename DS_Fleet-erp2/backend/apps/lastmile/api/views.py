from django.core.exceptions import ValidationError
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.lastmile.models import DeliveryRunsheet, RunsheetStatus
from apps.lastmile.services.runsheet_service import (
    create_delivery_runsheet,
    dispatch_delivery_runsheet,
    record_item_delivery,
    record_item_ndr,
)
from apps.platform.models import Branch, Company, User

from .serializers import (
    CreateRunsheetInputSerializer,
    DeliveryRunsheetSerializer,
    MarkDeliveredInputSerializer,
    MarkNDRInputSerializer,
)


class RunsheetViewSet(viewsets.ModelViewSet):
    """
    Branch dispatcher & Rider delivery runsheet operations.
    """
    serializer_class = DeliveryRunsheetSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = DeliveryRunsheet.objects.select_related("branch", "rider", "company").prefetch_related(
            "items__parcel__destination_city"
        )

        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)

        mine = self.request.query_params.get("mine")
        if mine == "true":
            qs = qs.filter(rider=user)

        return qs.order_by("-created_at")

    def create(self, request, *args, **kwargs):
        serializer = CreateRunsheetInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            rider = User.objects.get(id=data["rider_id"])
        except User.DoesNotExist:
            return Response({"error": "Selected rider user not found."}, status=status.HTTP_400_BAD_REQUEST)

        branch = getattr(request.user, "branch", None) or getattr(rider, "branch", None) or Branch.objects.first()
        company = getattr(branch, "company", None) or Company.objects.first()

        try:
            runsheet = create_delivery_runsheet(
                company=company,
                branch=branch,
                rider=rider,
                tracking_numbers=data["tracking_numbers"],
                created_by=request.user,
            )
            return Response(DeliveryRunsheetSerializer(runsheet).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="dispatch")
    def dispatch_sheet(self, request, pk=None):
        try:
            result = dispatch_delivery_runsheet(runsheet_id=pk, dispatched_by=request.user)
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=["get"], url_path="my-active")
    def my_active(self, request):
        """Returns the authenticated rider's currently dispatched runsheets."""
        qs = self.get_queryset().filter(rider=request.user, status=RunsheetStatus.DISPATCHED)
        if not qs.exists():
            # Fallback for admin/demo preview: return latest dispatched runsheet if user has none
            if getattr(request.user, "is_superuser", False):
                qs = self.get_queryset().filter(status=RunsheetStatus.DISPATCHED)
        serializer = DeliveryRunsheetSerializer(qs[:5], many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class RunsheetItemDeliverView(APIView):
    """
    Mobile Rider endpoint to mark a parcel DELIVERED with cash confirmation,
    Base64 PNG signature, delivery photo, and GPS coordinates.
    """
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, item_id):
        serializer = MarkDeliveredInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            result = record_item_delivery(
                item_id=item_id,
                rider_user=request.user,
                cash_collected=data.get("cash_collected", 0),
                receiver_name=data.get("receiver_name", ""),
                receiver_signature=data.get("receiver_signature", ""),
                delivery_photo=data.get("delivery_photo"),
                latitude=data.get("latitude"),
                longitude=data.get("longitude"),
            )
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)


class RunsheetItemNDRView(APIView):
    """
    Mobile Rider endpoint to record a Failed Attempt / Non-Delivery Report (NDR)
    with mandatory reason code and GPS capture.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, item_id):
        serializer = MarkNDRInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            result = record_item_ndr(
                item_id=item_id,
                rider_user=request.user,
                ndr_reason=data["ndr_reason"],
                ndr_notes=data.get("ndr_notes", ""),
                latitude=data.get("latitude"),
                longitude=data.get("longitude"),
            )
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)
