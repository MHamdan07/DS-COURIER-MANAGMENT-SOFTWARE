from decimal import Decimal
import uuid
from rest_framework import filters, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.response import Response
from core.exceptions import BusinessRuleViolation
from core.scoping import scope_queryset
from apps.maintenance.models import (
    DepreciationEntry,
    MaintenanceExternalService,
    MaintenanceJob,
    MaintenanceLabour,
    MaintenancePlan,
    MaintenanceSchedule,
    Part,
    PartCategory,
    PurchaseRequest,
    PurchaseRequestLine,
    Requisition,
    RequisitionLine,
    ServiceCategory,
    StockBalance,
    StockLocation,
    StockMovement,
    Tyre,
    TyreFitment,
    TyreRetread,
    VehicleAssetBook,
    Workshop,
    WorkshopCapability,
)
from apps.maintenance.permissions import (
    AssetsPermission,
    InventoryAdjustPermission,
    InventoryPermission,
    MaintenancePermission,
    TyresPermission,
)
from apps.maintenance.services import (
    add_external_service,
    add_maintenance_labour,
    add_workshop_capability,
    cancel_maintenance,
    complete_maintenance,
    correct_fitment_odometer,
    create_workshop,
    dispose_vehicle,
    fit_tyre,
    generate_maintenance_schedules,
    get_low_stock,
    get_tyre_cost_per_km,
    issue_requisition,
    post_stock_movement,
    receive_purchase_request,
    receive_retread,
    record_vehicle_replacement,
    refresh_maintenance_schedules,
    remove_tyre,
    remove_workshop_capability,
    request_maintenance,
    run_depreciation,
    scrap_tyre,
    start_maintenance,
    submit_purchase_request,
    submit_requisition,
)
from .serializers import (
    AddExternalServiceSerializer,
    AddLabourSerializer,
    CompleteMaintenanceSerializer,
    DepreciationEntrySerializer,
    DisposeVehicleSerializer,
    FitTyreSerializer,
    IssueRequisitionSerializer,
    MaintenanceExternalServiceSerializer,
    MaintenanceJobSerializer,
    MaintenanceLabourSerializer,
    MaintenancePlanSerializer,
    MaintenanceScheduleSerializer,
    PartCategorySerializer,
    PartSerializer,
    PostStockMovementSerializer,
    PurchaseRequestLineSerializer,
    PurchaseRequestSerializer,
    ReceivePurchaseRequestSerializer,
    ReceiveRetreadSerializer,
    RecordVehicleReplacementSerializer,
    RemoveTyreSerializer,
    RequisitionLineSerializer,
    RequisitionSerializer,
    RunDepreciationSerializer,
    ScrapTyreSerializer,
    ServiceCategorySerializer,
    StartMaintenanceSerializer,
    StockBalanceSerializer,
    StockLocationSerializer,
    StockMovementSerializer,
    TyreFitmentSerializer,
    TyreRetreadSerializer,
    TyreSerializer,
    VehicleAssetBookSerializer,
    WorkshopCapabilitySerializer,
    WorkshopSerializer,
)


class BaseNoDeleteViewSet(viewsets.ModelViewSet):
    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE", detail="Delete operation is not permitted on this resource.")


class BaseServiceOwnedViewSet(BaseNoDeleteViewSet):
    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PUT", detail="Direct update is not permitted on service-owned tables.")

    def partial_update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PATCH", detail="Direct patch is not permitted on service-owned tables.")


# 1. Service Categories
class ServiceCategoryViewSet(BaseNoDeleteViewSet):
    queryset = ServiceCategory.objects.all().order_by("name")
    serializer_class = ServiceCategorySerializer
    permission_classes = [MaintenancePermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["code", "name"]

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [permissions.IsAuthenticated()]
        return [MaintenancePermission()]


# 2. Workshops
class WorkshopViewSet(BaseNoDeleteViewSet):
    serializer_class = WorkshopSerializer
    permission_classes = [MaintenancePermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "code"]

    def get_queryset(self):
        return scope_queryset(Workshop.objects.all(), self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        company = data.get("company")
        branch = data.get("branch")
        vendor = data.get("vendor")
        location = data.get("location")

        workshop = create_workshop(
            company_id=company.id if company else None,
            code=data.get("code"),
            name=data.get("name"),
            workshop_type=data.get("workshop_type"),
            branch_id=branch.id if branch else None,
            vendor_id=vendor.id if vendor else None,
            location_id=location.id if location else None,
            labour_rate_per_hour=data.get("labour_rate_per_hour"),
            user=request.user,
        )
        return Response(WorkshopSerializer(workshop).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="add-capability")
    def add_capability(self, request, pk=None):
        category_id = request.data.get("service_category_id")
        if not category_id:
            raise BusinessRuleViolation("service_category_id is required.")
        capability = add_workshop_capability(
            workshop_id=pk,
            service_category_id=uuid.UUID(str(category_id)),
            user=request.user,
        )
        return Response(WorkshopCapabilitySerializer(capability).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="remove-capability")
    def remove_capability(self, request, pk=None):
        category_id = request.data.get("service_category_id")
        if not category_id:
            raise BusinessRuleViolation("service_category_id is required.")
        remove_workshop_capability(
            workshop_id=pk,
            service_category_id=uuid.UUID(str(category_id)),
            user=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# 3. Workshop Capabilities (The ONLY endpoint with DELETE allowed!)
class WorkshopCapabilityViewSet(viewsets.ModelViewSet):
    queryset = WorkshopCapability.objects.all()
    serializer_class = WorkshopCapabilitySerializer
    permission_classes = [MaintenancePermission]


# 4. Maintenance Plans
class MaintenancePlanViewSet(BaseNoDeleteViewSet):
    serializer_class = MaintenancePlanSerializer
    permission_classes = [MaintenancePermission]

    def get_queryset(self):
        return scope_queryset(MaintenancePlan.objects.all(), self.request.user)

    @action(detail=False, methods=["post"], url_path="generate-schedules")
    def generate_schedules(self, request):
        company_id = request.data.get("company_id")
        if not company_id:
            raise BusinessRuleViolation("company_id is required.")
        count = generate_maintenance_schedules(uuid.UUID(str(company_id)))
        return Response({"schedules_generated": count}, status=status.HTTP_200_OK)


# 5. Maintenance Schedules (Service-owned: No direct PATCH/PUT, no DELETE)
class MaintenanceScheduleViewSet(BaseServiceOwnedViewSet):
    serializer_class = MaintenanceScheduleSerializer
    permission_classes = [MaintenancePermission]

    def get_queryset(self):
        return scope_queryset(
            MaintenanceSchedule.objects.all(),
            self.request.user,
            company_field="maintenance_plan__company_id",
            branch_field="vehicle__home_branch_id",
        )

    @action(detail=False, methods=["post"], url_path="refresh")
    def refresh(self, request):
        company_id = request.data.get("company_id")
        if not company_id:
            raise BusinessRuleViolation("company_id is required.")
        count = refresh_maintenance_schedules(uuid.UUID(str(company_id)))
        return Response({"schedules_refreshed": count}, status=status.HTTP_200_OK)


# 6. Maintenance Jobs
class MaintenanceJobViewSet(BaseNoDeleteViewSet):
    serializer_class = MaintenanceJobSerializer
    permission_classes = [MaintenancePermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["job_card_no", "vehicle__unit_no", "vehicle__registration_no", "problem"]

    def get_queryset(self):
        return scope_queryset(MaintenanceJob.objects.all(), self.request.user)

    def create(self, request, *args, **kwargs):
        vehicle_id = request.data.get("vehicle_id")
        workshop_id = request.data.get("workshop_id")
        m_type = request.data.get("maintenance_type")
        problem = request.data.get("problem")
        cat_id = request.data.get("service_category_id")
        sched_id = request.data.get("maintenance_schedule_id") or request.data.get("schedule_id")
        inc_id = request.data.get("incident_id")
        odo = request.data.get("odometer_km")

        job = request_maintenance(
            vehicle_id=uuid.UUID(str(vehicle_id)),
            workshop_id=uuid.UUID(str(workshop_id)),
            maintenance_type=m_type,
            problem=problem,
            service_category_id=uuid.UUID(str(cat_id)) if cat_id else None,
            schedule_id=uuid.UUID(str(sched_id)) if sched_id else None,
            incident_id=uuid.UUID(str(inc_id)) if inc_id else None,
            odometer_km=Decimal(str(odo)) if odo is not None and str(odo).strip() != "" else None,
            user=request.user,
        )
        return Response(MaintenanceJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="start")
    def start(self, request, pk=None):
        serializer = StartMaintenanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        odometer_km = serializer.validated_data.get("odometer_km")
        job = start_maintenance(job_id=pk, odometer_km=odometer_km, user=request.user)
        return Response(MaintenanceJobSerializer(job).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="add-labour")
    def add_labour(self, request, pk=None):
        serializer = AddLabourSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        labour = add_maintenance_labour(
            job_id=pk,
            description=serializer.validated_data["description"],
            hours=serializer.validated_data["hours"],
            rate=serializer.validated_data.get("rate"),
            user=request.user,
        )
        return Response(MaintenanceLabourSerializer(labour).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="add-external-service")
    def add_external_service_action(self, request, pk=None):
        serializer = AddExternalServiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = add_external_service(
            job_id=pk,
            vendor_id=serializer.validated_data["vendor_id"],
            description=serializer.validated_data["description"],
            amount=serializer.validated_data["amount"],
            vendor_invoice_ref=serializer.validated_data.get("vendor_invoice_ref"),
            user=request.user,
        )
        return Response(MaintenanceExternalServiceSerializer(service).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        serializer = CompleteMaintenanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = complete_maintenance(
            job_id=pk,
            work_performed=serializer.validated_data["work_performed"],
            odometer_km=serializer.validated_data.get("odometer_km"),
            warranty_until=serializer.validated_data.get("warranty_until"),
            user=request.user,
        )
        return Response(MaintenanceJobSerializer(job).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        job = cancel_maintenance(job_id=pk, user=request.user)
        return Response(MaintenanceJobSerializer(job).data, status=status.HTTP_200_OK)


# 7. Part Categories
class PartCategoryViewSet(BaseNoDeleteViewSet):
    queryset = PartCategory.objects.all()
    serializer_class = PartCategorySerializer
    permission_classes = [InventoryPermission]


# 8. Parts
class PartViewSet(BaseNoDeleteViewSet):
    serializer_class = PartSerializer
    permission_classes = [InventoryPermission]
    filter_backends = [filters.SearchFilter]
    search_fields = ["part_number", "name", "description"]

    def get_queryset(self):
        return scope_queryset(Part.objects.all(), self.request.user)

    @action(detail=False, methods=["get"], url_path="low-stock")
    def low_stock(self, request):
        company_id = request.query_params.get("company_id")
        if not company_id:
            raise BusinessRuleViolation("company_id query parameter is required.")
        parts = get_low_stock(uuid.UUID(str(company_id)))
        return Response(PartSerializer(parts, many=True).data, status=status.HTTP_200_OK)


# 9. Stock Locations
class StockLocationViewSet(BaseNoDeleteViewSet):
    serializer_class = StockLocationSerializer
    permission_classes = [InventoryPermission]

    def get_queryset(self):
        return scope_queryset(StockLocation.objects.all(), self.request.user)


# 10. Stock Balances (Service-owned: No direct PATCH/PUT, no DELETE)
class StockBalanceViewSet(BaseServiceOwnedViewSet):
    serializer_class = StockBalanceSerializer
    permission_classes = [InventoryPermission]

    def get_queryset(self):
        qs = scope_queryset(
            StockBalance.objects.all(),
            self.request.user,
            company_field="part__company_id",
            branch_field="stock_location__branch_id",
        )
        part_id = self.request.query_params.get("part") or self.request.query_params.get("part_id")
        if part_id:
            qs = qs.filter(part_id=part_id)
        location_id = (
            self.request.query_params.get("location")
            or self.request.query_params.get("stock_location")
            or self.request.query_params.get("location_id")
        )
        if location_id:
            qs = qs.filter(stock_location_id=location_id)
        return qs


# 11. Requisitions
class RequisitionViewSet(BaseNoDeleteViewSet):
    serializer_class = RequisitionSerializer
    permission_classes = [InventoryPermission]

    def get_queryset(self):
        return scope_queryset(Requisition.objects.all(), self.request.user)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        req = submit_requisition(requisition_id=pk, user=request.user)
        return Response(RequisitionSerializer(req).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="issue")
    def issue(self, request, pk=None):
        serializer = IssueRequisitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        req = issue_requisition(
            requisition_id=pk,
            lines_data=serializer.validated_data["lines"],
            user=request.user,
        )
        return Response(RequisitionSerializer(req).data, status=status.HTTP_200_OK)


# 12. Requisition Lines
class RequisitionLineViewSet(BaseNoDeleteViewSet):
    queryset = RequisitionLine.objects.all()
    serializer_class = RequisitionLineSerializer
    permission_classes = [InventoryPermission]


# 13. Purchase Requests
class PurchaseRequestViewSet(BaseNoDeleteViewSet):
    serializer_class = PurchaseRequestSerializer
    permission_classes = [InventoryPermission]

    def get_queryset(self):
        return scope_queryset(PurchaseRequest.objects.all(), self.request.user)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        pr = submit_purchase_request(pr_id=pk, user=request.user)
        return Response(PurchaseRequestSerializer(pr).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="receive")
    def receive(self, request, pk=None):
        serializer = ReceivePurchaseRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pr = receive_purchase_request(
            pr_id=pk,
            stock_location_id=serializer.validated_data["stock_location_id"],
            lines_data=serializer.validated_data["lines"],
            user=request.user,
        )
        return Response(PurchaseRequestSerializer(pr).data, status=status.HTTP_200_OK)


# 14. Purchase Request Lines
class PurchaseRequestLineViewSet(BaseNoDeleteViewSet):
    queryset = PurchaseRequestLine.objects.all()
    serializer_class = PurchaseRequestLineSerializer
    permission_classes = [InventoryPermission]


# 15. Stock Movements (Service-owned: No direct PATCH/PUT, no DELETE)
class StockMovementViewSet(BaseServiceOwnedViewSet):
    serializer_class = StockMovementSerializer
    permission_classes = [InventoryPermission]

    def get_queryset(self):
        return scope_queryset(
            StockMovement.objects.all(),
            self.request.user,
            branch_field="stock_location__branch_id",
        )

    def create(self, request, *args, **kwargs):
        serializer = PostStockMovementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Check adjust permission if adjustment or scrap
        if data["movement_type"] in ["adjustment", "scrap"]:
            from core.permissions import can
            if not can(request.user, "inventory:adjust"):
                from core.exceptions import PermissionDeniedError
                raise PermissionDeniedError("inventory:adjust permission required for adjustment/scrap.")

        movement = post_stock_movement(
            part_id=data["part_id"],
            stock_location_id=data["stock_location_id"],
            movement_type=data["movement_type"],
            quantity=data["quantity"],
            unit_cost=data.get("unit_cost"),
            maintenance_job_id=data.get("maintenance_job_id"),
            requisition_id=data.get("requisition_id"),
            purchase_request_id=data.get("purchase_request_id"),
            reason=data.get("reason"),
            vehicle_id=data.get("vehicle_id"),
            user=request.user,
        )
        return Response(StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED)


# 16. Tyres
class TyreViewSet(BaseNoDeleteViewSet):
    serializer_class = TyreSerializer
    permission_classes = [TyresPermission]

    def get_queryset(self):
        return scope_queryset(Tyre.objects.all(), self.request.user)

    @action(detail=True, methods=["post"], url_path="fit")
    def fit(self, request, pk=None):
        serializer = FitTyreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tyre_id = serializer.validated_data.get("tyre_id") or pk
        fitment = fit_tyre(
            tyre_id=tyre_id,
            vehicle_id=serializer.validated_data["vehicle_id"],
            position=serializer.validated_data["position"],
            installed_at=serializer.validated_data["installed_at"],
            installed_km=serializer.validated_data["installed_km"],
            tread_mm=serializer.validated_data.get("tread_mm"),
            user=request.user,
        )
        return Response(TyreFitmentSerializer(fitment).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="remove")
    def remove(self, request, pk=None):
        serializer = RemoveTyreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fitment = remove_tyre(
            tyre_id=pk,
            removed_at=serializer.validated_data["removed_at"],
            removed_km=serializer.validated_data["removed_km"],
            tread_mm=serializer.validated_data.get("tread_mm"),
            reason=serializer.validated_data["reason"],
            next_status=serializer.validated_data["next_status"],
            vendor_id=serializer.validated_data.get("vendor_id"),
            user=request.user,
        )
        return Response(TyreFitmentSerializer(fitment).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="scrap")
    def scrap(self, request, pk=None):
        serializer = ScrapTyreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tyre = scrap_tyre(
            tyre_id=pk,
            disposed_at=serializer.validated_data["disposed_at"],
            disposal_value=serializer.validated_data.get("disposal_value"),
            user=request.user,
        )
        return Response(TyreSerializer(tyre).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="cost-per-km")
    def cost_per_km(self, request, pk=None):
        cost = get_tyre_cost_per_km(tyre_id=pk)
        return Response({"tyre_id": pk, "cost_per_km": cost}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request, pk=None):
        tyre = self.get_object()
        fitments = tyre.fitments.select_related("vehicle").order_by("-installed_at", "-created_at")

        from apps.platform.models import AuditLog, User
        from django.db.models import Q
        user_ids = set()
        for f in fitments:
            if f.created_by:
                user_ids.add(f.created_by)
            if f.updated_by:
                user_ids.add(f.updated_by)

        users = {str(u.id): (u.full_name or u.email) for u in User.objects.filter(id__in=user_ids)}

        fitment_ids = [f.id for f in fitments]
        audit_logs = AuditLog.objects.filter(
            Q(entity_type="TyreFitmentOdometer") | Q(entity_type__in=["tyre_fitments", "TyreFitment"], action="update"),
            entity_id__in=fitment_ids,
        ).select_related("user").order_by("created_at")

        fitment_corrections = {}
        correction_events = []
        seen_corrections = set()

        for log in audit_logs:
            fitment_obj = next((f for f in fitments if f.id == log.entity_id), None)
            old_km = None
            new_km = None
            reason = None
            if isinstance(log.old_values, dict):
                old_km = log.old_values.get("installed_km")
            if isinstance(log.new_values, dict):
                new_km = log.new_values.get("installed_km")
                reason = log.new_values.get("reason")

            if old_km is not None and new_km is not None and str(old_km) != str(new_km):
                fid = str(log.entity_id)
                if fid not in fitment_corrections:
                    fitment_corrections[fid] = []
                fitment_corrections[fid].append({
                    "old_km": float(old_km),
                    "new_km": float(new_km),
                })

                # Only emit correction event row if it carries the user's explicit reason (#10)
                # Generic trigger logs without reason or duplicate logs are skipped.
                clean_reason = reason.strip() if reason and isinstance(reason, str) else None
                if not clean_reason:
                    continue

                corr_key = (fid, float(old_km), float(new_km))
                if corr_key in seen_corrections:
                    continue
                seen_corrections.add(corr_key)

                log_user = log.user.full_name if log.user else (log.user.email if log.user else "System")
                correction_events.append({
                    "id": str(log.id),
                    "type": "odometer_correction",
                    "event_type": "correction",
                    "event_time": log.created_at.isoformat(),
                    "created_at": log.created_at.isoformat(),
                    "vehicle": str(fitment_obj.vehicle_id) if fitment_obj else "",
                    "vehicle_id": str(fitment_obj.vehicle_id) if fitment_obj else "",
                    "vehicle_unit_no": fitment_obj.vehicle.unit_no if fitment_obj else "",
                    "vehicle_registration_no": getattr(fitment_obj.vehicle, "registration_no", "") if fitment_obj else "",
                    "position": fitment_obj.position if fitment_obj else "—",
                    "user": log_user,
                    "user_name": log_user,
                    "old_km": float(old_km),
                    "new_km": float(new_km),
                    "old_odometer": float(old_km),
                    "new_odometer": float(new_km),
                    "installed_km": float(new_km),
                    "reason": clean_reason,
                    "fitment_id": str(log.entity_id),
                })

        data = []
        for f in fitments:
            user_name = users.get(str(f.created_by)) or "System"
            fid = str(f.id)
            effective_km = float(f.installed_km)
            initial_km = effective_km
            if fid in fitment_corrections and fitment_corrections[fid]:
                initial_km = fitment_corrections[fid][0]["old_km"]

            is_corrected = initial_km != effective_km

            data.append({
                "id": str(f.id),
                "type": "fitment",
                "installed_at": str(f.installed_at),
                "installed_km": initial_km,
                "effective_km": effective_km,
                "is_corrected": is_corrected,
                "position": f.position,
                "vehicle": str(f.vehicle_id),
                "vehicle_id": str(f.vehicle_id),
                "vehicle_unit_no": f.vehicle.unit_no,
                "vehicle_registration_no": getattr(f.vehicle, "registration_no", ""),
                "user": user_name,
                "user_name": user_name,
                "removed_at": str(f.removed_at) if f.removed_at else None,
                "removed_km": float(f.removed_km) if f.removed_km else None,
                "removal_reason": f.removal_reason,
                "next_status": getattr(f, "next_status", None),
                "tread_depth_install_mm": float(f.tread_depth_install_mm) if f.tread_depth_install_mm else None,
                "tread_depth_removal_mm": float(f.tread_depth_removal_mm) if f.tread_depth_removal_mm else None,
                "event_time": f.installed_at.isoformat() if hasattr(f.installed_at, "isoformat") else str(f.installed_at),
            })

        data.extend(correction_events)
        data.sort(key=lambda x: x.get("event_time") or "", reverse=True)
        return Response(data, status=status.HTTP_200_OK)


# 17. Tyre Fitments (Service-owned: No direct PATCH/PUT, no DELETE)
class TyreFitmentViewSet(BaseServiceOwnedViewSet):
    serializer_class = TyreFitmentSerializer
    permission_classes = [TyresPermission]

    def get_queryset(self):
        return scope_queryset(
            TyreFitment.objects.all(),
            self.request.user,
            company_field="tyre__company_id",
            branch_field="vehicle__home_branch_id",
        )

    @action(detail=True, methods=["post"], url_path="correct-odometer")
    def correct_odometer(self, request, pk=None):
        new_km = request.data.get("new_installed_km") if request.data.get("new_installed_km") is not None else request.data.get("corrected_km")
        reason = request.data.get("reason")
        if new_km is None:
            raise BusinessRuleViolation("new_installed_km or corrected_km is required.")
        fitment = correct_fitment_odometer(
            fitment_id=pk,
            new_installed_km=Decimal(str(new_km)),
            reason=reason or "",
            user=request.user,
        )
        return Response(TyreFitmentSerializer(fitment).data, status=status.HTTP_200_OK)


# 18. Tyre Retreads (Service-owned: No direct PATCH/PUT, no DELETE)
class TyreRetreadViewSet(BaseServiceOwnedViewSet):
    serializer_class = TyreRetreadSerializer
    permission_classes = [TyresPermission]

    def get_queryset(self):
        return scope_queryset(
            TyreRetread.objects.all(),
            self.request.user,
            company_field="tyre__company_id",
        )

    @action(detail=True, methods=["post"], url_path="receive")
    def receive(self, request, pk=None):
        serializer = ReceiveRetreadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        retread = receive_retread(
            retread_id=pk,
            returned_at=serializer.validated_data["returned_at"],
            cost=serializer.validated_data.get("cost"),
            accepted=serializer.validated_data["accepted"],
            user=request.user,
        )
        return Response(TyreRetreadSerializer(retread).data, status=status.HTTP_200_OK)


# 19. Vehicle Asset Books
class VehicleAssetBookViewSet(BaseNoDeleteViewSet):
    serializer_class = VehicleAssetBookSerializer
    permission_classes = [AssetsPermission]

    def get_queryset(self):
        qs = scope_queryset(
            VehicleAssetBook.objects.all(),
            self.request.user,
            company_field="vehicle__company_id",
            branch_field="vehicle__home_branch_id",
        )
        veh_id = self.request.query_params.get("vehicle") or self.request.query_params.get("vehicle_id")
        if veh_id:
            qs = qs.filter(vehicle_id=veh_id)
        return qs.order_by("-created_at")

    def perform_create(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(
            created_by=user_id,
            updated_by=user_id,
            status="active",
        )

    @action(detail=True, methods=["post"], url_path="replace")
    def replace(self, request, pk=None):
        serializer = RecordVehicleReplacementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book = record_vehicle_replacement(
            asset_book_id=pk,
            replaced_by_vehicle_id=serializer.validated_data["replaced_by_vehicle_id"],
            replacement_date=serializer.validated_data["replacement_date"],
            user=request.user,
        )
        return Response(VehicleAssetBookSerializer(book).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="dispose")
    def dispose(self, request, pk=None):
        serializer = DisposeVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book = dispose_vehicle(
            asset_book_id=pk,
            disposal_date=serializer.validated_data["disposal_date"],
            disposal_value=serializer.validated_data.get("disposal_value"),
            disposal_reason=serializer.validated_data["disposal_reason"],
            user=request.user,
        )
        return Response(VehicleAssetBookSerializer(book).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="run-depreciation")
    def run_depreciation_action(self, request):
        company_id = request.data.get("company_id")
        period_id = request.data.get("financial_period_id")
        if not company_id or not period_id:
            raise BusinessRuleViolation("company_id and financial_period_id are required.")
        count = run_depreciation(
            company_id=uuid.UUID(str(company_id)),
            financial_period_id=uuid.UUID(str(period_id)),
            user=request.user,
        )
        return Response({"depreciation_entries_created": count}, status=status.HTTP_200_OK)


# 20. Depreciation Entries (Service-owned: No direct PATCH/PUT, no DELETE)
class DepreciationEntryViewSet(BaseServiceOwnedViewSet):
    serializer_class = DepreciationEntrySerializer
    permission_classes = [AssetsPermission]

    def get_queryset(self):
        qs = scope_queryset(
            DepreciationEntry.objects.all(),
            self.request.user,
            company_field="financial_period__company_id",
        )
        book_id = (
            self.request.query_params.get("asset_book")
            or self.request.query_params.get("vehicle_asset_book")
            or self.request.query_params.get("vehicle_asset_book_id")
        )
        if book_id:
            qs = qs.filter(vehicle_asset_book_id=book_id)
        return qs.order_by("-financial_period__start_date", "-created_at")
