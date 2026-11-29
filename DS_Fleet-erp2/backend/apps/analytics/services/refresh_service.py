import datetime
from decimal import Decimal
import uuid
from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from core.exceptions import BusinessRuleViolation
from apps.platform.models import Company, FinancialPeriod
from apps.masterdata.models import Vehicle
from apps.operations.models import Trip, TripStatus
from apps.billing.models import CreditDebitNote, InvoiceLine, InvoiceStatus, NoteStatus
from apps.costs.models import (
    CostAllocation,
    Expense,
    ExpenseStatus,
    FuelStatus,
    FuelTransaction,
    Incentive,
    IncentiveStatus,
)
from apps.maintenance.models import (
    DepreciationEntry,
    MaintenanceJob,
    MaintenanceJobStatus,
    MaintenanceType,
    StockMovement,
    StockMovementType,
    TyreFitment,
)
from apps.maintenance.services.tyre_service import get_tyre_cost_per_km
from apps.analytics.models import TripMetrics, VehiclePeriodMetrics


def _resolve_company_and_period(company, period):
    if isinstance(company, (str, uuid.UUID)):
        company = Company.objects.get(id=company)
    if isinstance(period, (str, uuid.UUID)):
        period = FinancialPeriod.objects.get(id=period)

    if period.company_id != company.id:
        raise BusinessRuleViolation(
            f"Financial period {period.id} belongs to company {period.company_id}, not target company {company.id}."
        )
    return company, period


def _get_invoice_note_adjustments(invoice_ids):
    """
    Returns a dict mapping invoice_id to:
    {
        'inv_net_subtotal': Decimal,
        'inv_net_notes': Decimal
    }
    """
    if not invoice_ids:
        return {}

    notes_qs = CreditDebitNote.objects.filter(
        invoice_id__in=invoice_ids,
        status__in=[NoteStatus.APPROVED, NoteStatus.POSTED],
    )
    notes_by_inv = {}
    for n in notes_qs:
        inv_id = n.invoice_id
        if inv_id not in notes_by_inv:
            notes_by_inv[inv_id] = Decimal("0.00")
        if n.note_type == "debit":
            notes_by_inv[inv_id] += n.amount
        else:
            notes_by_inv[inv_id] -= n.amount

    return notes_by_inv


def refresh_vehicle_period_metrics(company, period, vehicle=None):
    """
    Refreshes VehiclePeriodMetrics for all active (non-deleted) vehicles of company,
    or a single specific vehicle.
    Validates that vehicle's company and financial period's company both equal target company.
    One row per vehicle per period, including zero activity.
    """
    company, period = _resolve_company_and_period(company, period)

    if period.company_id != company.id:
        raise BusinessRuleViolation(
            f"Financial period {period.id} company {period.company_id} does not match target company {company.id}."
        )

    if vehicle is not None:
        if isinstance(vehicle, (str, uuid.UUID)):
            vehicle = Vehicle.objects.get(id=vehicle)
        if vehicle.company_id != company.id:
            raise BusinessRuleViolation(
                f"Vehicle {vehicle.id} company {vehicle.company_id} does not match target company {company.id}."
            )
        vehicles = [vehicle]
    else:
        vehicles = list(
            Vehicle.objects.filter(company=company, deleted_at__isnull=True)
            .select_related("vehicle_type")
            .order_by("unit_no")
        )

    updated_count = 0

    for vehicle in vehicles:
        if vehicle.company_id != company.id:
            raise BusinessRuleViolation(
                f"Vehicle {vehicle.id} company {vehicle.company_id} does not match target company {company.id}."
            )
        if period.company_id != company.id:
            raise BusinessRuleViolation(
                f"Financial period {period.id} company {period.company_id} does not match target company {company.id}."
            )
        if vehicle.company_id != period.company_id:
            raise BusinessRuleViolation(
                f"Vehicle company {vehicle.company_id} does not match period company {period.company_id}."
            )

        is_trailer = bool(
            vehicle.vehicle_type
            and vehicle.vehicle_type.category in ["trailer", "container"]
        )

        # 1. Trips in period (end_at between period start and end)
        # Trailers get trip count and km from trips they were attached to
        if is_trailer:
            trips = list(
                Trip.objects.filter(
                    trailer=vehicle,
                    end_at__isnull=False,
                    end_at__date__gte=period.start_date,
                    end_at__date__lte=period.end_date,
                )
            )
        else:
            trips = list(
                Trip.objects.filter(
                    vehicle=vehicle,
                    end_at__isnull=False,
                    end_at__date__gte=period.start_date,
                    end_at__date__lte=period.end_date,
                )
            )
        trip_ids = [t.id for t in trips]
        trip_count = len(trips)

        km_driven = Decimal("0.0")
        for t in trips:
            dist = t.distance_km if t.distance_km is not None else t.tracker_distance_km
            if dist is not None:
                km_driven += Decimal(str(dist))

        # 2. Active calendar days inside period
        active_dates = set()
        for t in trips:
            start_d = t.start_at.date() if t.start_at else t.end_at.date()
            end_d = t.end_at.date()
            cur = max(start_d, period.start_date)
            limit = min(end_d, period.end_date)
            while cur <= limit:
                active_dates.add(cur)
                cur += datetime.timedelta(days=1)
        active_days = len(active_dates)

        # 3. Billed revenue breakdown (trailers have 0 revenue; revenue stays on prime mover)
        trip_revenue = Decimal("0.00")
        contract_revenue = Decimal("0.00")
        additional_charges = Decimal("0.00")
        rental_revenue = Decimal("0.00")

        if trip_ids and not is_trailer:
            inv_lines = list(
                InvoiceLine.objects.filter(
                    trip_id__in=trip_ids,
                    invoice__status__in=[InvoiceStatus.APPROVED, InvoiceStatus.POSTED],
                ).select_related("invoice", "invoice__contract")
            )

            distinct_inv_ids = {line.invoice_id for line in inv_lines}
            inv_notes_map = _get_invoice_note_adjustments(distinct_inv_ids)

            for line in inv_lines:
                inv = line.invoice
                line_net = (line.amount or Decimal("0.00")) - (line.discount_amount or Decimal("0.00"))
                inv_net_subtotal = (inv.subtotal or Decimal("0.00")) - (inv.discount_amount or Decimal("0.00"))
                net_notes = inv_notes_map.get(inv.id, Decimal("0.00"))

                adj = Decimal("0.00")
                if inv_net_subtotal > Decimal("0.00"):
                    adj = round(net_notes * (line_net / inv_net_subtotal), 2)

                adj_revenue = line_net + adj
                contract = inv.contract
                contract_type = contract.contract_type if contract else None

                if line.charge_type == "freight":
                    if not contract or contract_type == "per_trip":
                        trip_revenue += adj_revenue
                    elif contract_type == "service_agreement":
                        contract_revenue += adj_revenue
                    else:
                        trip_revenue += adj_revenue
                else:
                    additional_charges += adj_revenue

        # 4. Fuel cost and litres
        fuel_agg = FuelTransaction.objects.filter(
            vehicle=vehicle,
            status=FuelStatus.APPROVED,
            transacted_at__date__gte=period.start_date,
            transacted_at__date__lte=period.end_date,
        ).aggregate(
            total_cost=Sum("total_cost"),
            total_litres=Sum("litres"),
        )
        fuel_cost = fuel_agg["total_cost"] or Decimal("0.00")
        fuel_litres = fuel_agg["total_litres"] or Decimal("0.000")

        # 5. Driver cost (approved incentives for trips of this vehicle)
        driver_cost = Incentive.objects.filter(
            trip__vehicle=vehicle,
            status=IncentiveStatus.APPROVED,
            incentive_date__gte=period.start_date,
            incentive_date__lte=period.end_date,
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        # 6. Maintenance cost (labour + external of preventive/corrective completed jobs)
        maint_jobs = MaintenanceJob.objects.filter(
            vehicle=vehicle,
            status=MaintenanceJobStatus.COMPLETED,
            maintenance_type__in=[MaintenanceType.PREVENTIVE, MaintenanceType.CORRECTIVE],
            end_at__isnull=False,
            end_at__date__gte=period.start_date,
            end_at__date__lte=period.end_date,
        )
        maintenance_cost = sum(
            ((j.labour_cost or Decimal("0.00")) + (j.external_services_cost or Decimal("0.00")))
            for j in maint_jobs
        ) or Decimal("0.00")

        # 7. Repair cost (labour + external of accident/breakdown jobs + direct 'repairs' expenses)
        repair_jobs = MaintenanceJob.objects.filter(
            vehicle=vehicle,
            status=MaintenanceJobStatus.COMPLETED,
            maintenance_type__in=[MaintenanceType.ACCIDENT_REPAIR, MaintenanceType.BREAKDOWN_REPAIR],
            end_at__isnull=False,
            end_at__date__gte=period.start_date,
            end_at__date__lte=period.end_date,
        )
        repair_job_cost = sum(
            ((j.labour_cost or Decimal("0.00")) + (j.external_services_cost or Decimal("0.00")))
            for j in repair_jobs
        ) or Decimal("0.00")

        # Exclude expenses that are cost_allocations sources for this vehicle & period
        allocated_source_ids = set(
            CostAllocation.objects.filter(
                vehicle=vehicle,
                financial_period=period,
                source_id__isnull=False,
            ).values_list("source_id", flat=True)
        )

        repair_expenses = Expense.objects.filter(
            vehicle=vehicle,
            status__in=[ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
            expense_date__gte=period.start_date,
            expense_date__lte=period.end_date,
        ).filter(
            Q(expense_category__pl_bucket="maintenance")
            | (Q(expense_category__pl_bucket="other") & Q(expense_category__code="repairs"))
        ).exclude(id__in=allocated_source_ids).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        repair_cost = repair_job_cost + repair_expenses

        # 8. Parts cost (stock issue minus return, excluding 'tyres' category group)
        movements = StockMovement.objects.filter(
            Q(vehicle=vehicle) | Q(maintenance_job__vehicle=vehicle),
            moved_at__date__gte=period.start_date,
            moved_at__date__lte=period.end_date,
        ).exclude(part__part_category__category_group="tyres")

        parts_cost = Decimal("0.00")
        for m in movements:
            amt = m.total_cost or Decimal("0.00")
            if m.movement_type == StockMovementType.ISSUE:
                parts_cost += amt
            elif m.movement_type == StockMovementType.RETURN:
                parts_cost -= amt

        # 9. Tyre cost ((sum of cost_per_km of distinct tyres fitted in period) * km_driven + direct tyre expenses)
        fitment_tyre_ids = set(
            TyreFitment.objects.filter(
                vehicle=vehicle,
                installed_at__lte=period.end_date,
            ).filter(
                Q(removed_at__isnull=True) | Q(removed_at__gte=period.start_date)
            ).values_list("tyre_id", flat=True).distinct()
        )

        tyre_rate_sum = Decimal("0.00")
        for tyre_id in fitment_tyre_ids:
            rate = get_tyre_cost_per_km(tyre_id)
            if rate is not None:
                tyre_rate_sum += rate

        fitted_tyre_cost = round(tyre_rate_sum * km_driven, 2)
        direct_tyre_expenses = Expense.objects.filter(
            vehicle=vehicle,
            status__in=[ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
            expense_date__gte=period.start_date,
            expense_date__lte=period.end_date,
        ).filter(
            Q(expense_category__pl_bucket="tyres")
            | (Q(expense_category__pl_bucket="other") & Q(expense_category__code="tyres"))
        ).exclude(id__in=allocated_source_ids).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        tyre_cost = fitted_tyre_cost + direct_tyre_expenses

        # 10. Toll cost
        toll_cost = Expense.objects.filter(
            vehicle=vehicle,
            status__in=[ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
            expense_date__gte=period.start_date,
            expense_date__lte=period.end_date,
        ).filter(
            Q(expense_category__pl_bucket="tolls")
            | (Q(expense_category__pl_bucket="other") & Q(expense_category__code="tolls"))
        ).exclude(id__in=allocated_source_ids).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        # 11. Other operating cost (other expenses + vehicle depreciation entries)
        depr_cost = DepreciationEntry.objects.filter(
            vehicle_asset_book__vehicle=vehicle,
            financial_period=period,
            asset_type="vehicle",
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        other_expenses = Expense.objects.filter(
            vehicle=vehicle,
            status__in=[ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
            expense_date__gte=period.start_date,
            expense_date__lte=period.end_date,
        ).exclude(
            expense_category__pl_bucket__in=["tolls", "tyres", "maintenance", "fuel", "driver"]
        ).exclude(
            expense_category__code__in=["tolls", "tyres", "repairs"]
        ).exclude(id__in=allocated_source_ids).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        other_operating_cost = depr_cost + other_expenses

        # 12. Allocated overheads
        allocated_overheads = CostAllocation.objects.filter(
            vehicle=vehicle,
            financial_period=period,
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        # 13. Upsert
        VehiclePeriodMetrics.objects.update_or_create(
            vehicle=vehicle,
            financial_period=period,
            defaults={
                "company": company,
                "km_driven": km_driven,
                "trip_count": trip_count,
                "active_days": active_days,
                "trip_revenue": trip_revenue,
                "contract_revenue": contract_revenue,
                "rental_revenue": rental_revenue,
                "additional_charges": additional_charges,
                "fuel_cost": fuel_cost,
                "fuel_litres": fuel_litres,
                "driver_cost": driver_cost,
                "maintenance_cost": maintenance_cost,
                "parts_cost": parts_cost,
                "tyre_cost": tyre_cost,
                "repair_cost": repair_cost,
                "toll_cost": toll_cost,
                "other_operating_cost": other_operating_cost,
                "allocated_overheads": allocated_overheads,
                "refreshed_at": timezone.now(),
            },
        )
        updated_count += 1

    return updated_count


def refresh_trip_metrics(company, period):
    """
    Refreshes TripMetrics for trips of company in verified or financially_closed
    status with end_at inside the period.
    """
    company, period = _resolve_company_and_period(company, period)

    trips = list(
        Trip.objects.filter(
            company=company,
            status__in=[TripStatus.VERIFIED, TripStatus.FINANCIALLY_CLOSED],
            end_at__isnull=False,
            end_at__date__gte=period.start_date,
            end_at__date__lte=period.end_date,
        ).select_related("vehicle")
    )

    # Pre-cache vehicle_period_metrics
    vpms = {
        vpm.vehicle_id: vpm
        for vpm in VehiclePeriodMetrics.objects.filter(
            company=company, financial_period=period
        )
    }

    updated_count = 0

    for trip in trips:
        distance_km = trip.distance_km if trip.distance_km is not None else trip.tracker_distance_km
        if distance_km is not None:
            distance_km = Decimal(str(distance_km))

        # 1. Billed revenue for this trip's lines (adjusted for notes)
        inv_lines = list(
            InvoiceLine.objects.filter(
                trip=trip,
                invoice__status__in=[InvoiceStatus.APPROVED, InvoiceStatus.POSTED],
            ).select_related("invoice")
        )

        distinct_inv_ids = {line.invoice_id for line in inv_lines}
        inv_notes_map = _get_invoice_note_adjustments(distinct_inv_ids)

        trip_revenue = Decimal("0.00")
        for line in inv_lines:
            inv = line.invoice
            line_net = (line.amount or Decimal("0.00")) - (line.discount_amount or Decimal("0.00"))
            inv_net_subtotal = (inv.subtotal or Decimal("0.00")) - (inv.discount_amount or Decimal("0.00"))
            net_notes = inv_notes_map.get(inv.id, Decimal("0.00"))

            adj = Decimal("0.00")
            if inv_net_subtotal > Decimal("0.00"):
                adj = round(net_notes * (line_net / inv_net_subtotal), 2)

            trip_revenue += (line_net + adj)

        # 2. Fuel cost directly logged with this trip
        fuel_cost = FuelTransaction.objects.filter(
            trip=trip,
            status=FuelStatus.APPROVED,
        ).aggregate(total=Sum("total_cost"))["total"] or Decimal("0.00")

        # 3. Direct expenses + incentives of this trip
        trip_expenses = Expense.objects.filter(
            trip=trip,
            status__in=[ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        trip_incentives = Incentive.objects.filter(
            trip=trip,
            status=IncentiveStatus.APPROVED,
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        expense_cost = trip_expenses + trip_incentives

        # 4. Allocated overheads from vehicle_period_metrics
        vpm = vpms.get(trip.vehicle_id)
        allocated_cost = Decimal("0.00")
        if vpm and vpm.km_driven > Decimal("0.0") and distance_km and distance_km > Decimal("0.0"):
            allocated_cost = round(
                (vpm.allocated_overheads or Decimal("0.00")) * (distance_km / vpm.km_driven),
                2,
            )

        # 5. Upsert TripMetrics
        TripMetrics.objects.update_or_create(
            trip=trip,
            defaults={
                "revenue": trip_revenue,
                "fuel_cost": fuel_cost,
                "expense_cost": expense_cost,
                "allocated_cost": allocated_cost,
                "distance_km": distance_km,
                "refreshed_at": timezone.now(),
            },
        )
        updated_count += 1

    return updated_count


def refresh_analytics(company, period):
    """
    Executes vehicle metrics refresh followed by trip metrics refresh
    in a single atomic database transaction.
    """
    with transaction.atomic():
        v_count = refresh_vehicle_period_metrics(company, period)
        t_count = refresh_trip_metrics(company, period)

    return {
        "vehicle_metrics_count": v_count,
        "trip_metrics_count": t_count,
    }
