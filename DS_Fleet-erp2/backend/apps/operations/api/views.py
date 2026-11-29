import uuid
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from core.exceptions import BusinessRuleViolation
from core.idempotency import handle_idempotency
from core.scoping import scope_queryset
from apps.masterdata.models import VehicleType
from apps.operations.models import (
    Dispatch,
    Job,
    JobStatus,
    OperationException,
    RRR,
    RRRLine,
    RRRStatus,
    Trip,
)
from apps.operations.permissions import (
    DispatchPermission,
    ExceptionsPermission,
    JobsPermission,
    RRRPermission,
    TripsPermission,
)
from apps.operations.selectors import (
    get_dispatch_queryset,
    get_exception_queryset,
    get_job_queryset,
    get_rrr_queryset,
    get_trip_queryset,
)
from apps.operations.services import (
    add_job_charge,
    cancel_dispatch,
    cancel_rrr,
    confirm_dispatch,
    create_rrr,
    mark_job_ready,
    plan_dispatch,
    reapply_rate_to_job,
    record_communication,
    record_trip_reading,
    resolve_exception,
    submit_rrr,
    transition_trip_status,
    update_job_details,
)
from apps.operations.services.utils import get_user_uuid
from .serializers import (
    AddJobChargeSerializer,
    CancelDispatchSerializer,
    CreateRRRSerializer,
    DispatchSerializer,
    JobChargeSerializer,
    JobCommunicationSerializer,
    JobSerializer,
    OperationExceptionSerializer,
    PlanDispatchSerializer,
    RecordJobCommunicationSerializer,
    RecordTripReadingSerializer,
    ResolveExceptionSerializer,
    RRRLineInputSerializer,
    RRRLineSerializer,
    RRRSerializer,
    TransitionTripStatusSerializer,
    TripEventSerializer,
    TripReadingSerializer,
    TripSerializer,
    UpdateJobDetailsSerializer,
)


class RRRViewSet(viewsets.ModelViewSet):
    """
    RRR management. Rule 3: No DELETE endpoint. Update only in 'draft' status.
    """
    serializer_class = RRRSerializer
    permission_classes = [RRRPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    filter_backends = [filters.SearchFilter]
    search_fields = ["rrr_no", "customer__name", "customer_reference"]

    def get_queryset(self):
        return scope_queryset(
            get_rrr_queryset().order_by("-created_at"),
            self.request.user,
            branch_field="branch_id",
        )

    def create(self, request, *args, **kwargs):
        def _do_create():
            serializer = CreateRRRSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            rrr = create_rrr(
                company_id=data["company_id"],
                branch_id=data["branch_id"],
                customer_id=data["customer_id"],
                pickup_location_id=data["pickup_location_id"],
                destination_location_id=data["destination_location_id"],
                request_date=data.get("request_date"),
                required_at=data["required_at"],
                required_delivery_at=data.get("required_delivery_at"),
                route_id=data.get("route_id"),
                priority=data.get("priority", "normal"),
                special_instructions=data.get("special_instructions"),
                contract_id=data.get("contract_id"),
                customer_reference=data.get("customer_reference"),
                requesting_department=data.get("requesting_department"),
                loading_information=data.get("loading_information"),
                unloading_information=data.get("unloading_information"),
                lines=data.get("lines", []),
                user=request.user,
            )
            return Response(RRRSerializer(rrr).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("rrr", request, _do_create)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status != RRRStatus.DRAFT:
            raise BusinessRuleViolation(
                f"RRR cannot be edited after submission (status is '{instance.status}')."
            )
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status != RRRStatus.DRAFT:
            raise BusinessRuleViolation(
                f"RRR cannot be edited after submission (status is '{instance.status}')."
            )
        return super().partial_update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit_action(self, request, pk=None):
        rrr = submit_rrr(rrr_id=uuid.UUID(str(pk)), user=request.user)
        return Response(RRRSerializer(rrr).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel_action(self, request, pk=None):
        rrr = cancel_rrr(rrr_id=uuid.UUID(str(pk)), user=request.user)
        return Response(RRRSerializer(rrr).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="add-line")
    def add_line_action(self, request, pk=None):
        rrr = self.get_object()
        if rrr.status != RRRStatus.DRAFT:
            raise BusinessRuleViolation("Line items can only be added while RRR is in 'draft' status.")

        serializer = RRRLineInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        vtype = VehicleType.objects.filter(id=data["vehicle_type_id"]).first()
        if not vtype:
            raise BusinessRuleViolation("Vehicle type not found.")

        user_uid = get_user_uuid(request.user)
        line = RRRLine.objects.create(
            rrr=rrr,
            vehicle_type=vtype,
            quantity=data.get("quantity", 1),
            driver_required=data.get("driver_required", True),
            created_by=user_uid,
            updated_by=user_uid,
        )
        return Response(RRRLineSerializer(line).data, status=status.HTTP_201_CREATED)


class RRRLineViewSet(viewsets.ModelViewSet):
    serializer_class = RRRLineSerializer
    permission_classes = [RRRPermission]

    def get_queryset(self):
        return scope_queryset(
            RRRLine.objects.select_related("rrr", "vehicle_type").all(),
            self.request.user,
            branch_field="rrr__branch_id",
            company_field="rrr__company_id",
        )

    def perform_update(self, serializer):
        instance = serializer.instance
        if instance.rrr.status != RRRStatus.DRAFT:
            raise BusinessRuleViolation("RRR lines cannot be modified once RRR is submitted.")
        serializer.save(updated_by=get_user_uuid(self.request.user))

    def perform_destroy(self, instance):
        if instance.rrr.status != RRRStatus.DRAFT:
            raise BusinessRuleViolation("RRR lines cannot be deleted once RRR is submitted.")
        instance.delete()


class JobViewSet(viewsets.ModelViewSet):
    serializer_class = JobSerializer
    permission_classes = [JobsPermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["job_no", "customer__name", "rrr__rrr_no"]

    def get_queryset(self):
        qs = scope_queryset(
            get_job_queryset().order_by("-created_at"),
            self.request.user,
            branch_field="branch_id",
        )
        customer = self.request.query_params.get("customer") or self.request.query_params.get("customer_id")
        if customer:
            qs = qs.filter(customer_id=customer)
        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        billable = self.request.query_params.get("billable")
        if billable in ["true", "1", "True"]:
            from decimal import Decimal
            from django.db import models
            from django.db.models import Sum
            from django.db.models.functions import Coalesce
            from apps.billing.models import InvoiceLine, InvoiceStatus

            billed_job_ids = InvoiceLine.objects.exclude(
                invoice__status=InvoiceStatus.CANCELLED
            ).values_list("job_id", flat=True)
            billed_charge_job_ids = InvoiceLine.objects.exclude(
                invoice__status=InvoiceStatus.CANCELLED
            ).filter(job_charge__isnull=False).values_list("job_charge__job_id", flat=True)

            all_billed_ids = set(filter(None, billed_job_ids)).union(set(filter(None, billed_charge_job_ids)))

            qs = (
                qs.annotate(
                    computed_total_charges=Coalesce(
                        Sum("charges__amount"),
                        Decimal("0.00"),
                        output_field=models.DecimalField(max_digits=18, decimal_places=2),
                    )
                )
                .filter(status="trip_closed", computed_total_charges__gt=0)
                .exclude(id__in=all_billed_ids)
            )
        return qs

    @action(detail=True, methods=["post"], url_path="update-details")
    def update_details_action(self, request, pk=None):
        serializer = UpdateJobDetailsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        job = update_job_details(
            job_id=uuid.UUID(str(pk)),
            route_id=data.get("route_id"),
            pickup_location_id=data.get("pickup_location_id"),
            delivery_location_id=data.get("delivery_location_id"),
            scheduled_pickup_at=data.get("scheduled_pickup_at"),
            scheduled_delivery_at=data.get("scheduled_delivery_at"),
            user=request.user,
        )
        return Response(JobSerializer(job).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="mark-ready")
    def mark_ready_action(self, request, pk=None):
        job = mark_job_ready(job_id=uuid.UUID(str(pk)), user=request.user)
        return Response(JobSerializer(job).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="add-charge")
    def add_charge_action(self, request, pk=None):
        serializer = AddJobChargeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        charge = add_job_charge(
            job_id=uuid.UUID(str(pk)),
            charge_type=data["charge_type"],
            quantity=data["quantity"],
            rate=data["rate"],
            description=data.get("description"),
            user=request.user,
        )
        return Response(JobChargeSerializer(charge).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="record-communication")
    def record_communication_action(self, request, pk=None):
        serializer = RecordJobCommunicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        comm = record_communication(
            job_id=uuid.UUID(str(pk)),
            channel=data["channel"],
            party=data["party"],
            summary=data["summary"],
            user=request.user,
        )
        return Response(JobCommunicationSerializer(comm).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="re-apply-rate")
    def re_apply_rate_action(self, request, pk=None):
        job, rate = reapply_rate_to_job(job_id=uuid.UUID(str(pk)), user=request.user)
        currency_str = getattr(job.currency, "code", "PKR") if getattr(job, "currency", None) else "PKR"
        return Response(
            {"message": f"Successfully re-applied rate {currency_str} {rate}", "job": JobSerializer(job).data},
            status=status.HTTP_200_OK,
        )


class DispatchViewSet(viewsets.ModelViewSet):
    """
    Dispatch operations. Read with 'jobs:read', write with 'dispatch:write'.
    Rule 1: No manual authorize endpoint.
    """
    serializer_class = DispatchSerializer
    permission_classes = [DispatchPermission]

    def get_queryset(self):
        qs = scope_queryset(
            get_dispatch_queryset().order_by("-planned_departure_at"),
            self.request.user,
            branch_field="job__branch_id",
            company_field="job__company_id",
        )
        is_active = self.request.query_params.get("is_active")
        if is_active is not None:
            if is_active.lower() in ("true", "1"):
                qs = qs.filter(is_active=True)
            elif is_active.lower() in ("false", "0"):
                qs = qs.filter(is_active=False)
        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        job_param = self.request.query_params.get("job")
        if job_param:
            qs = qs.filter(job_id=job_param)
        return qs

    @action(detail=False, methods=["post"], url_path="plan")
    def plan_action(self, request):
        serializer = PlanDispatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        dispatch = plan_dispatch(
            job_id=data["job_id"],
            vehicle_id=data["vehicle_id"],
            planned_departure_at=data["planned_departure_at"],
            trailer_id=data.get("trailer_id"),
            driver_id=data.get("driver_id"),
            eta_at=data.get("eta_at"),
            user=request.user,
        )
        return Response(DispatchSerializer(dispatch).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="confirm")
    def confirm_action(self, request, pk=None):
        trip = confirm_dispatch(dispatch_id=uuid.UUID(str(pk)), user=request.user)
        return Response(TripSerializer(trip).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel_action(self, request, pk=None):
        serializer = CancelDispatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dispatch = cancel_dispatch(
            dispatch_id=uuid.UUID(str(pk)),
            reason=serializer.validated_data.get("reason"),
            user=request.user,
        )
        return Response(DispatchSerializer(dispatch).data, status=status.HTTP_200_OK)


class TripViewSet(viewsets.ModelViewSet):
    serializer_class = TripSerializer
    permission_classes = [TripsPermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["trip_no", "vehicle__unit_no", "vehicle__registration_no", "driver__full_name", "driver__cnic"]

    def get_queryset(self):
        return scope_queryset(
            get_trip_queryset().order_by("-created_at"),
            self.request.user,
            branch_field="branch_id",
        )

    @action(detail=True, methods=["post"], url_path="transition-status")
    def transition_status_action(self, request, pk=None):
        serializer = TransitionTripStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        trip = transition_trip_status(
            trip_id=uuid.UUID(str(pk)),
            to_status=data["to_status"],
            occurred_at=data.get("occurred_at"),
            note=data.get("note"),
            user=request.user,
        )
        return Response(TripSerializer(trip).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="record-reading")
    def record_reading_action(self, request, pk=None):
        serializer = RecordTripReadingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        reading = record_trip_reading(
            trip_id=uuid.UUID(str(pk)),
            reading_type=data["reading_type"],
            value=data["value"],
            source=data.get("source", "manual"),
            override_reason=data.get("override_reason"),
            user=request.user,
        )
        return Response(TripReadingSerializer(reading).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="events")
    def events_action(self, request, pk=None):
        trip = self.get_object()
        events = trip.events.all().order_by("-occurred_at")
        return Response(TripEventSerializer(events, many=True).data, status=status.HTTP_200_OK)


class OperationExceptionViewSet(viewsets.ModelViewSet):
    serializer_class = OperationExceptionSerializer
    permission_classes = [ExceptionsPermission]

    def get_queryset(self):
        qs = scope_queryset(
            get_exception_queryset().order_by("-detected_at"),
            self.request.user,
            branch_field="branch_id",
            allow_null_branch=True,
        )
        trip_param = self.request.query_params.get("trip") or self.request.query_params.get("trip_id")
        if trip_param:
            qs = qs.filter(trip_id=trip_param)
        job_param = self.request.query_params.get("job") or self.request.query_params.get("job_id")
        if job_param:
            qs = qs.filter(job_id=job_param)
        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        exception_type = self.request.query_params.get("exception_type")
        if exception_type:
            qs = qs.filter(exception_type=exception_type)
        source_module = self.request.query_params.get("source_module")
        if source_module:
            qs = qs.filter(source_module=source_module)
        return qs

    @action(detail=True, methods=["post"], url_path="resolve")
    def resolve_action(self, request, pk=None):
        serializer = ResolveExceptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        from core.middleware import get_client_ip
        client_ip = get_client_ip(request)
        ex = resolve_exception(
            exception_id=uuid.UUID(str(pk)),
            resolution_note=serializer.validated_data["resolution_note"],
            user=request.user,
            ip_address=client_ip,
        )
        return Response(OperationExceptionSerializer(ex).data, status=status.HTTP_200_OK)
