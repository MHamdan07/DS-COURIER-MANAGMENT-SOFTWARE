from django.core.exceptions import ValidationError
from django.db import models, transaction
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.courier.models import Parcel, ParcelStatus, ParcelTrackingEvent
from apps.hub_ops.models import Bag, BagStatus, Manifest, ManifestStatus
from apps.platform.models import Branch, Company
from apps.platform.services.number_sequence_service import get_next_number

from .serializers import (
    BagCreateSerializer,
    BagScanInputSerializer,
    BagSealInputSerializer,
    BagSerializer,
    CreateManifestInputSerializer,
    DebagInputSerializer,
    ManifestSerializer,
)
from ..services.bagging_service import debag_and_reconcile, scan_parcel_into_bag, seal_bag
from ..services.manifest_service import (
    create_vehicle_manifest,
    dispatch_vehicle_manifest,
    receive_vehicle_manifest,
)


class BagViewSet(viewsets.ModelViewSet):
    """
    High-speed operations for bagging parcels, barcode scanning station, and bag sealing.
    """
    serializer_class = BagSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Bag.objects.select_related("origin_branch", "destination_branch", "company").prefetch_related("items__parcel")
        
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        dest_branch = self.request.query_params.get("destination_branch")
        if dest_branch:
            qs = qs.filter(destination_branch_id=dest_branch)

        origin_branch = self.request.query_params.get("origin_branch")
        if origin_branch:
            qs = qs.filter(origin_branch_id=origin_branch)

        # Scoping by user branch if assigned and not superuser
        user_branch = getattr(user, "branch", None)
        if user_branch and not getattr(user, "is_superuser", False):
            qs = qs.filter(models.Q(origin_branch=user_branch) | models.Q(destination_branch=user_branch))

        return qs.order_by("-created_at")

    def create(self, request, *args, **kwargs):
        user = request.user
        serializer = BagCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        destination_branch = serializer.validated_data["destination_branch"]
        origin_branch = getattr(user, "branch", None)
        if not origin_branch:
            origin_branch = Branch.objects.first()

        company = getattr(origin_branch, "company", None) or Company.objects.first()

        # Generate sequence bag number
        bag_no = get_next_number(company, "BAG", branch=origin_branch)
        if not bag_no:
            count = Bag.objects.filter(company=company).count() + 1
            bag_no = f"BAG-{origin_branch.code}-{destination_branch.code}-{count:05d}"

        bag = Bag.objects.create(
            company=company,
            bag_number=bag_no,
            origin_branch=origin_branch,
            destination_branch=destination_branch,
            status=BagStatus.OPEN,
            created_by=user,
        )

        return Response(BagSerializer(bag).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="scan")
    def scan_parcel(self, request, pk=None):
        """
        High-speed barcode scanner listener endpoint (<100ms response).
        Scans a parcel into this bag with misrouting and duplicate detection.
        """
        serializer = BagScanInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        tracking_number = serializer.validated_data["tracking_number"]
        try:
            result = scan_parcel_into_bag(
                bag_id=pk,
                tracking_number=tracking_number,
                scanned_by=request.user,
            )
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"success": False, "error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="seal")
    def seal(self, request, pk=None):
        """Locks and seals the bag with a tamper-evident seal number."""
        serializer = BagSealInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        seal_number = serializer.validated_data["seal_number"]
        try:
            result = seal_bag(bag_id=pk, seal_number=seal_number, sealed_by=request.user)
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"success": False, "error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="debag")
    def debag(self, request, pk=None):
        """
        Debags sealed bag at destination hub and reconciles received parcels against manifest.
        """
        serializer = DebagInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        dest_branch = getattr(request.user, "branch", None)
        if not dest_branch:
            bag = self.get_object()
            dest_branch = bag.destination_branch

        try:
            result = debag_and_reconcile(
                bag_id=pk,
                scanned_tracking_numbers=serializer.validated_data["scanned_tracking_numbers"],
                destination_branch=dest_branch,
                received_by=request.user,
            )
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"success": False, "error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)


class ManifestViewSet(viewsets.ModelViewSet):
    """
    Inter-branch vehicle transfer manifests linking sealed bags to transport vehicles and drivers.
    """
    serializer_class = ManifestSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Manifest.objects.select_related("origin_branch", "destination_branch", "company").prefetch_related("items__bag")
        
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        return qs.order_by("-created_at")

    def create(self, request, *args, **kwargs):
        serializer = CreateManifestInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            destination_branch = Branch.objects.get(id=data["destination_branch_id"])
        except Branch.DoesNotExist:
            return Response({"error": "Destination branch not found."}, status=status.HTTP_400_BAD_REQUEST)

        origin_branch = getattr(request.user, "branch", None) or Branch.objects.first()
        company = getattr(origin_branch, "company", None) or Company.objects.first()

        try:
            manifest = create_vehicle_manifest(
                company=company,
                origin_branch=origin_branch,
                destination_branch=destination_branch,
                vehicle_number=data["vehicle_number"],
                driver_name=data["driver_name"],
                driver_phone=data["driver_phone"],
                bag_ids=data["bag_ids"],
                container_seal_number=data.get("container_seal_number"),
                created_by=request.user,
                remarks=data.get("remarks", ""),
            )
            return Response(ManifestSerializer(manifest).data, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="dispatch")
    def dispatch(self, request, pk=None):
        try:
            result = dispatch_vehicle_manifest(manifest_id=pk, dispatched_by=request.user)
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="receive")
    def receive(self, request, pk=None):
        try:
            result = receive_vehicle_manifest(manifest_id=pk, received_by=request.user)
            return Response(result, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"error": str(e.message if hasattr(e, "message") else e)}, status=status.HTTP_400_BAD_REQUEST)


class InboundLooseScanView(APIView):
    """
    Rapid inbound scan of individual/loose parcels arriving at a hub or branch.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        tracking_number = request.data.get("tracking_number", "").strip().upper()
        if not tracking_number:
            return Response({"error": "Tracking number is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            parcel = Parcel.objects.get(tracking_number=tracking_number)
        except Parcel.DoesNotExist:
            return Response({"error": f"Parcel '{tracking_number}' not found."}, status=status.HTTP_404_NOT_FOUND)

        user_branch = getattr(request.user, "branch", None) or parcel.origin_branch

        parcel.status = ParcelStatus.ARRIVED_HUB
        parcel.save(update_fields=["status", "updated_at"])

        ParcelTrackingEvent.objects.create(
            parcel=parcel,
            status=ParcelStatus.ARRIVED_HUB,
            branch=user_branch,
            description=f"Inbounded directly at Hub/Branch {user_branch.name}",
            actor=request.user,
        )

        return Response({
            "success": True,
            "tracking_number": parcel.tracking_number,
            "status": parcel.status,
            "destination_city": parcel.destination_city.name if parcel.destination_city else "",
            "consignee_name": parcel.consignee_name,
            "cod_amount": float(parcel.cod_amount),
            "chargeable_weight_kg": float(parcel.chargeable_weight_kg),
        })
