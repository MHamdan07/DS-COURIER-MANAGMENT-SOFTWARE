from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.scoping import scope_queryset
from apps.costs.models import (
    CostAllocation,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    FuelSensorReading,
    FuelTransaction,
    Incentive,
    IncentiveStatus,
)
from apps.costs.permissions import (
    AdvancePermission,
    CostAllocationPermission,
    ExpensePermission,
    ExpenseReconcilePermission,
    FuelPermission,
    IncentivePermission,
)
from apps.costs.api.serializers import (
    CostAllocationRequestSerializer,
    CostAllocationSerializer,
    DriverAdvanceSerializer,
    ExpenseCategorySerializer,
    ExpensePolicySerializer,
    ExpenseSerializer,
    FuelSensorReadingSerializer,
    FuelTransactionSerializer,
    IncentiveSerializer,
)
from core.idempotency import handle_idempotency
from apps.costs.services import (
    allocate_costs,
    create_expense,
    create_fuel_transaction,
    create_incentive,
    delete_expense,
    delete_fuel_transaction,
    get_advance_balance,
    issue_driver_advance,
    reconcile_expense,
    settle_driver_advance,
    submit_expense,
    submit_fuel_transaction,
    submit_incentive,
    update_expense,
    update_fuel_transaction,
)


class FuelTransactionViewSet(viewsets.ModelViewSet):
    serializer_class = FuelTransactionSerializer
    permission_classes = [FuelPermission]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return scope_queryset(FuelTransaction.objects.all(), self.request.user)

    def create(self, request, *args, **kwargs):
        def _do_create():
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            fuel = create_fuel_transaction(
                company_id=data["company"].id,
                branch_id=data["branch"].id,
                transacted_at=data["transacted_at"],
                vehicle_id=data["vehicle"].id,
                litres=data["litres"],
                rate_per_litre=data["rate_per_litre"],
                fuel_type=data.get("fuel_type", "diesel"),
                odometer_km=data.get("odometer_km"),
                driver_id=data.get("driver").id if data.get("driver") else None,
                trip_id=data.get("trip").id if data.get("trip") else None,
                fuel_station_location_id=data.get("fuel_station_location").id if data.get("fuel_station_location") else None,
                vendor_id=data.get("vendor").id if data.get("vendor") else None,
                receipt_document_id=data.get("receipt_document").id if data.get("receipt_document") else None,
                source=data.get("source", "manual"),
                user=request.user,
            )
            return Response(FuelTransactionSerializer(fuel).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("fuel", request, _do_create)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        delete_fuel_transaction(instance.id, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = update_fuel_transaction(instance.id, serializer.validated_data, user=request.user)
        return Response(FuelTransactionSerializer(updated).data)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        fuel = submit_fuel_transaction(pk, user=request.user)
        return Response(FuelTransactionSerializer(fuel).data, status=status.HTTP_200_OK)


class FuelSensorReadingViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = FuelSensorReadingSerializer
    permission_classes = [FuelPermission]

    def get_queryset(self):
        return scope_queryset(
            FuelSensorReading.objects.all(),
            self.request.user,
            company_field="vehicle__company_id",
            branch_field="vehicle__home_branch_id",
        )


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseCategorySerializer
    permission_classes = [ExpensePermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return scope_queryset(ExpenseCategory.objects.all(), self.request.user)

    def perform_create(self, serializer):
        user_id = getattr(self.request.user, "id", self.request.user)
        serializer.save(created_by=user_id, updated_by=user_id)

    def perform_update(self, serializer):
        user_id = getattr(self.request.user, "id", self.request.user)
        serializer.save(updated_by=user_id)


class ExpensePolicyViewSet(viewsets.ModelViewSet):
    serializer_class = ExpensePolicySerializer
    permission_classes = [ExpensePermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return scope_queryset(ExpensePolicy.objects.all(), self.request.user)

    def perform_create(self, serializer):
        user_id = getattr(self.request.user, "id", self.request.user)
        serializer.save(created_by=user_id, updated_by=user_id)

    def perform_update(self, serializer):
        user_id = getattr(self.request.user, "id", self.request.user)
        serializer.save(updated_by=user_id)


class DriverAdvanceViewSet(viewsets.ModelViewSet):
    serializer_class = DriverAdvanceSerializer
    permission_classes = [AdvancePermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return scope_queryset(DriverAdvance.objects.all(), self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        advance = issue_driver_advance(
            company_id=data["company"].id,
            driver_id=data["driver"].id,
            amount=data["amount"],
            trip_id=data.get("trip").id if data.get("trip") else None,
            user=request.user,
        )
        return Response(DriverAdvanceSerializer(advance).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="settle", permission_classes=[ExpenseReconcilePermission])
    def settle(self, request, pk=None):
        balance = settle_driver_advance(pk, user=request.user)
        advance = DriverAdvance.objects.get(id=pk)
        data = DriverAdvanceSerializer(advance).data
        data["remaining_balance"] = str(balance)
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="balance")
    def balance(self, request, pk=None):
        balance = get_advance_balance(pk)
        if balance is None:
            return Response({"error": "Advance not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response({"advance_id": pk, "balance": str(balance)}, status=status.HTTP_200_OK)


class ExpenseViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseSerializer
    permission_classes = [ExpensePermission]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return scope_queryset(
            Expense.objects.select_related(
                "trip",
                "trip__dispatch",
                "trip__job",
                "trip__job__rrr",
                "expense_category",
            ).all(),
            self.request.user,
        )

    def create(self, request, *args, **kwargs):
        def _do_create():
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data

            expense = create_expense(
                company_id=data["company"].id,
                branch_id=data["branch"].id,
                expense_date=data["expense_date"],
                expense_category_id=data["expense_category"].id,
                amount=data["amount"],
                trip_id=data.get("trip").id if data.get("trip") else None,
                job_id=data.get("job").id if data.get("job") else None,
                driver_id=data.get("driver").id if data.get("driver") else None,
                vehicle_id=data.get("vehicle").id if data.get("vehicle") else None,
                vendor_id=data.get("vendor").id if data.get("vendor") else None,
                cost_centre_id=data.get("cost_centre").id if data.get("cost_centre") else None,
                driver_advance_id=data.get("driver_advance").id if data.get("driver_advance") else None,
                description=data.get("description"),
                receipt_no=data.get("receipt_no"),
                receipt_document_id=data.get("receipt_document").id if data.get("receipt_document") else None,
                user=request.user,
            )
            return Response(ExpenseSerializer(expense).data, status=status.HTTP_201_CREATED)
        return handle_idempotency("expense", request, _do_create)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = update_expense(instance.id, serializer.validated_data, user=request.user)
        return Response(ExpenseSerializer(updated).data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        delete_expense(instance.id, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        expense = submit_expense(pk, user=request.user)
        return Response(ExpenseSerializer(expense).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="reconcile", permission_classes=[ExpenseReconcilePermission])
    def reconcile(self, request, pk=None):
        expense = reconcile_expense(pk, user=request.user)
        return Response(ExpenseSerializer(expense).data, status=status.HTTP_200_OK)


class IncentiveViewSet(viewsets.ModelViewSet):
    serializer_class = IncentiveSerializer
    permission_classes = [IncentivePermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return scope_queryset(Incentive.objects.all(), self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        incentive = create_incentive(
            company_id=data["company"].id,
            driver_id=data["driver"].id,
            amount=data["amount"],
            incentive_type=data["incentive_type"],
            trip_id=data.get("trip").id if data.get("trip") else None,
            incentive_date=data.get("incentive_date"),
            user=request.user,
        )
        return Response(IncentiveSerializer(incentive).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        if instance.status != IncentiveStatus.DRAFT:
            raise BusinessRuleViolation("Incentives can only be edited while in draft status.")
        return super().update(request, *args, partial=partial, **kwargs)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        incentive = submit_incentive(pk, user=request.user)
        return Response(IncentiveSerializer(incentive).data, status=status.HTTP_200_OK)


class CostAllocationViewSet(viewsets.ModelViewSet):
    serializer_class = CostAllocationSerializer
    permission_classes = [CostAllocationPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return scope_queryset(CostAllocation.objects.all(), self.request.user)

    def create(self, request, *args, **kwargs):
        req_serializer = CostAllocationRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)
        data = req_serializer.validated_data

        count = allocate_costs(
            company_id=data["company_id"],
            financial_period_id=data["financial_period_id"],
            source_type=data["source_type"],
            basis=data["basis"],
            amount=data.get("amount"),
            source_id=data.get("source_id"),
            cost_centre_id=data.get("cost_centre_id"),
            user=request.user,
        )
        return Response(
            {"message": f"Successfully allocated costs across {count} vehicles.", "count": count},
            status=status.HTTP_201_CREATED,
        )
