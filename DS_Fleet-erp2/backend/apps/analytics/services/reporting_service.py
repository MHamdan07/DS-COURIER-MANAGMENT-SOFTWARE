import datetime
from decimal import Decimal
import uuid
from django.db.models import Count, Q, Sum
from django.utils import timezone

from core.exceptions import BusinessRuleViolation
from apps.platform.models import Branch, Company, FinancialPeriod
from apps.platform.services.settings_service import get_setting
from apps.masterdata.models import Customer, Driver, Route, Vehicle
from apps.operations.models import OperationException, RRR, Trip
from apps.billing.models import CreditDebitNote, Invoice, InvoiceStatus, NoteStatus
from apps.analytics.models import Target, TargetScopeType, VehiclePeriodMetrics


def _resolve_company_and_period(company, period):
    if isinstance(company, (str, uuid.UUID)):
        company = Company.objects.get(id=company)
    if isinstance(period, (str, uuid.UUID)):
        period = FinancialPeriod.objects.get(id=period)
    return company, period


def get_vehicle_pnl(company, period, vehicle=None, branch=None):
    """
    Returns vehicle P&L for one or all vehicles in the period.
    Includes metric columns + total_revenue, total_cost, gross_margin,
    gross_margin_pct, revenue_per_km, cost_per_km, fuel_cost_per_km,
    maintenance_cost_per_km, utilization_pct.
    """
    company, period = _resolve_company_and_period(company, period)

    qs = (
        VehiclePeriodMetrics.objects.filter(company=company, financial_period=period)
        .select_related("vehicle", "vehicle__home_branch", "vehicle__vehicle_type")
        .order_by("vehicle__unit_no")
    )

    if vehicle:
        veh_id = vehicle.id if hasattr(vehicle, "id") else vehicle
        qs = qs.filter(vehicle_id=veh_id)

    if branch:
        branch_id = branch.id if hasattr(branch, "id") else branch
        qs = qs.filter(vehicle__home_branch_id=branch_id)

    days_in_period = Decimal(str((period.end_date - period.start_date).days + 1))

    results = []
    for m in qs:
        veh = m.vehicle
        km = m.km_driven or Decimal("0.0")
        active_days = Decimal(str(m.active_days))

        total_rev = (
            (m.trip_revenue or Decimal("0.00"))
            + (m.contract_revenue or Decimal("0.00"))
            + (m.rental_revenue or Decimal("0.00"))
            + (m.additional_charges or Decimal("0.00"))
        )

        total_cost = (
            (m.fuel_cost or Decimal("0.00"))
            + (m.driver_cost or Decimal("0.00"))
            + (m.maintenance_cost or Decimal("0.00"))
            + (m.parts_cost or Decimal("0.00"))
            + (m.tyre_cost or Decimal("0.00"))
            + (m.repair_cost or Decimal("0.00"))
            + (m.toll_cost or Decimal("0.00"))
            + (m.other_operating_cost or Decimal("0.00"))
            + (m.allocated_overheads or Decimal("0.00"))
        )

        gross_margin = total_rev - total_cost
        gross_margin_pct = (
            round((gross_margin / total_rev) * Decimal("100.0"), 4)
            if total_rev > Decimal("0.00")
            else None
        )

        rev_per_km = (
            round(total_rev / km, 4) if km > Decimal("0.0") else None
        )
        cost_per_km = (
            round(total_cost / km, 4) if km > Decimal("0.0") else None
        )
        fuel_cost_per_km = (
            round(m.fuel_cost / km, 4) if km > Decimal("0.0") else None
        )

        maint_total = (
            (m.maintenance_cost or Decimal("0.00"))
            + (m.repair_cost or Decimal("0.00"))
            + (m.parts_cost or Decimal("0.00"))
            + (m.tyre_cost or Decimal("0.00"))
        )
        maint_cost_per_km = (
            round(maint_total / km, 4) if km > Decimal("0.0") else None
        )

        utilization_pct = (
            round((active_days / days_in_period) * Decimal("100.0"), 4)
            if days_in_period > Decimal("0.0")
            else None
        )

        results.append(
            {
                "vehicle_id": veh.id,
                "unit_no": veh.unit_no,
                "registration_no": veh.registration_no,
                "home_branch_id": veh.home_branch_id,
                "vehicle_category": veh.vehicle_type.category if veh.vehicle_type else "prime_mover",
                "km_driven": m.km_driven,
                "trip_count": m.trip_count,
                "active_days": m.active_days,
                "trip_revenue": m.trip_revenue,
                "contract_revenue": m.contract_revenue,
                "rental_revenue": m.rental_revenue,
                "additional_charges": m.additional_charges,
                "total_revenue": total_rev,
                "fuel_cost": m.fuel_cost,
                "fuel_litres": m.fuel_litres,
                "driver_cost": m.driver_cost,
                "maintenance_cost": m.maintenance_cost,
                "parts_cost": m.parts_cost,
                "tyre_cost": m.tyre_cost,
                "repair_cost": m.repair_cost,
                "toll_cost": m.toll_cost,
                "other_operating_cost": m.other_operating_cost,
                "allocated_overheads": m.allocated_overheads,
                "total_cost": total_cost,
                "gross_margin": gross_margin,
                "gross_margin_pct": gross_margin_pct,
                "revenue_per_km": rev_per_km,
                "cost_per_km": cost_per_km,
                "fuel_cost_per_km": fuel_cost_per_km,
                "maintenance_cost_per_km": maint_cost_per_km,
                "utilization_pct": utilization_pct,
            }
        )

    return results


def get_kpi_summary(company, period, branch=None):
    """
    Aggregates company or branch totals of the KPIs including monthly
    rental revenue and operational delivery metrics.
    """
    company, period = _resolve_company_and_period(company, period)
    branch_id = branch.id if hasattr(branch, "id") else branch

    # 1. Rental revenue (monthly_rental invoices with invoice_date in period)
    rental_inv_qs = Invoice.objects.filter(
        company=company,
        billing_basis="monthly_rental",
        status__in=[InvoiceStatus.APPROVED, InvoiceStatus.POSTED],
        invoice_date__gte=period.start_date,
        invoice_date__lte=period.end_date,
    )
    if branch_id:
        rental_inv_qs = rental_inv_qs.filter(branch_id=branch_id)

    rental_revenue = Decimal("0.00")
    for inv in rental_inv_qs:
        subtotal = (inv.subtotal or Decimal("0.00")) - (inv.discount_amount or Decimal("0.00"))
        # Credit/debit notes for this invoice
        notes = CreditDebitNote.objects.filter(
            invoice=inv,
            status__in=[NoteStatus.APPROVED, NoteStatus.POSTED],
        )
        note_adj = Decimal("0.00")
        for n in notes:
            if n.note_type == "debit":
                note_adj += n.amount
            else:
                note_adj -= n.amount
        rental_revenue += (subtotal + note_adj)

    # 2. On-time delivery %
    trip_qs = Trip.objects.filter(
        company=company,
        end_at__isnull=False,
        end_at__date__gte=period.start_date,
        end_at__date__lte=period.end_date,
        delivered_at__isnull=False,
        job__rrr__required_delivery_at__isnull=False,
    ).select_related("job__rrr")

    if branch_id:
        trip_qs = trip_qs.filter(branch_id=branch_id)

    total_delivery_trips = trip_qs.count()
    on_time_trips = sum(
        1 for t in trip_qs if t.delivered_at <= t.job.rrr.required_delivery_at
    )
    on_time_delivery_pct = (
        round((Decimal(on_time_trips) / Decimal(total_delivery_trips)) * Decimal("100.0"), 4)
        if total_delivery_trips > 0
        else None
    )

    # 3. Vehicle period metrics aggregates
    vpm_qs = VehiclePeriodMetrics.objects.filter(
        company=company,
        financial_period=period,
    )
    if branch_id:
        vpm_qs = vpm_qs.filter(vehicle__home_branch_id=branch_id)

    agg = vpm_qs.aggregate(
        km_driven=Sum("km_driven"),
        trip_count=Sum("trip_count"),
        active_days=Sum("active_days"),
        fuel_litres=Sum("fuel_litres"),
        trip_revenue=Sum("trip_revenue"),
        contract_revenue=Sum("contract_revenue"),
        additional_charges=Sum("additional_charges"),
        fuel_cost=Sum("fuel_cost"),
        driver_cost=Sum("driver_cost"),
        maintenance_cost=Sum("maintenance_cost"),
        parts_cost=Sum("parts_cost"),
        tyre_cost=Sum("tyre_cost"),
        repair_cost=Sum("repair_cost"),
        toll_cost=Sum("toll_cost"),
        other_operating_cost=Sum("other_operating_cost"),
        allocated_overheads=Sum("allocated_overheads"),
    )

    km_driven = agg["km_driven"] or Decimal("0.0")
    trip_count = agg["trip_count"] or 0
    active_days = agg["active_days"] or 0
    fuel_litres = agg["fuel_litres"] or Decimal("0.000")
    trip_rev = agg["trip_revenue"] or Decimal("0.00")
    contract_rev = agg["contract_revenue"] or Decimal("0.00")
    add_charges = agg["additional_charges"] or Decimal("0.00")

    fuel_cost = agg["fuel_cost"] or Decimal("0.00")
    driver_cost = agg["driver_cost"] or Decimal("0.00")
    maint_cost = agg["maintenance_cost"] or Decimal("0.00")
    parts_cost = agg["parts_cost"] or Decimal("0.00")
    tyre_cost = agg["tyre_cost"] or Decimal("0.00")
    repair_cost = agg["repair_cost"] or Decimal("0.00")
    toll_cost = agg["toll_cost"] or Decimal("0.00")
    other_op_cost = agg["other_operating_cost"] or Decimal("0.00")
    alloc_overheads = agg["allocated_overheads"] or Decimal("0.00")

    total_revenue = trip_rev + contract_rev + rental_revenue + add_charges
    total_cost = (
        fuel_cost
        + driver_cost
        + maint_cost
        + parts_cost
        + tyre_cost
        + repair_cost
        + toll_cost
        + other_op_cost
        + alloc_overheads
    )

    gross_margin = total_revenue - total_cost
    gross_margin_pct = (
        round((gross_margin / total_revenue) * Decimal("100.0"), 4)
        if total_revenue > Decimal("0.00")
        else None
    )

    km_per_litre = (
        round(km_driven / fuel_litres, 4) if fuel_litres > Decimal("0.000") else None
    )
    rev_per_km = (
        round(total_revenue / km_driven, 4) if km_driven > Decimal("0.0") else None
    )
    cost_per_km = (
        round(total_cost / km_driven, 4) if km_driven > Decimal("0.0") else None
    )
    fuel_cost_per_km = (
        round(fuel_cost / km_driven, 4) if km_driven > Decimal("0.0") else None
    )

    maint_total = maint_cost + repair_cost + parts_cost + tyre_cost
    maint_cost_per_km = (
        round(maint_total / km_driven, 4) if km_driven > Decimal("0.0") else None
    )

    days_in_period = Decimal(str((period.end_date - period.start_date).days + 1))
    prime_mover_qs = vpm_qs.exclude(vehicle__vehicle_type__category__in=["trailer", "container"])
    trailer_qs = vpm_qs.filter(vehicle__vehicle_type__category__in=["trailer", "container"])

    prime_mover_count = prime_mover_qs.count()
    trailer_count = trailer_qs.count()
    veh_count = vpm_qs.count()

    prime_active_days = prime_mover_qs.aggregate(s=Sum("active_days"))["s"] or 0
    trailer_active_days = trailer_qs.aggregate(s=Sum("active_days"))["s"] or 0

    prime_utilization_pct = None
    if prime_mover_count > 0 and days_in_period > Decimal("0.0"):
        prime_utilization_pct = round(
            (Decimal(str(prime_active_days)) / (Decimal(str(prime_mover_count)) * days_in_period)) * Decimal("100.0"),
            4,
        )

    trailer_utilization_pct = None
    if trailer_count > 0 and days_in_period > Decimal("0.0"):
        trailer_utilization_pct = round(
            (Decimal(str(trailer_active_days)) / (Decimal(str(trailer_count)) * days_in_period)) * Decimal("100.0"),
            4,
        )

    utilization_pct = prime_utilization_pct if prime_utilization_pct is not None else (
        round((Decimal(str(active_days)) / (Decimal(str(veh_count)) * days_in_period)) * Decimal("100.0"), 4)
        if veh_count > 0 and days_in_period > Decimal("0.0") else None
    )

    profit_per_trip = (
        round(gross_margin / Decimal(str(trip_count)), 2)
        if trip_count > 0
        else None
    )

    return {
        "company_id": company.id,
        "financial_period_id": period.id,
        "branch_id": branch_id,
        "km_driven": km_driven,
        "trip_count": trip_count,
        "vehicle_count": prime_mover_count,
        "prime_mover_count": prime_mover_count,
        "trailer_count": trailer_count,
        "fuel_litres": fuel_litres,
        "km_per_litre": km_per_litre,
        "trip_revenue": trip_rev,
        "contract_revenue": contract_rev,
        "rental_revenue": rental_revenue,
        "additional_charges": add_charges,
        "total_revenue": total_revenue,
        "fuel_cost": fuel_cost,
        "driver_cost": driver_cost,
        "maintenance_cost": maint_cost,
        "parts_cost": parts_cost,
        "tyre_cost": tyre_cost,
        "repair_cost": repair_cost,
        "toll_cost": toll_cost,
        "other_operating_cost": other_op_cost,
        "allocated_overheads": alloc_overheads,
        "total_cost": total_cost,
        "gross_margin": gross_margin,
        "gross_margin_pct": gross_margin_pct,
        "revenue_per_km": rev_per_km,
        "cost_per_km": cost_per_km,
        "fuel_cost_per_km": fuel_cost_per_km,
        "maintenance_cost_per_km": maint_cost_per_km,
        "utilization_pct": utilization_pct,
        "prime_utilization_pct": prime_utilization_pct,
        "trailer_utilization_pct": trailer_utilization_pct,
        "profit_per_trip": profit_per_trip,
        "on_time_delivery_pct": on_time_delivery_pct,
    }


def get_actual_vs_target(company, period, kpi_code=None):
    """
    Compares defined targets against realized performance with variances.
    Supports all target scopes: company, branch, vehicle, route, driver, customer.
    """
    from apps.analytics.services.comparison_service import compare_entities, compare_periods

    company, period = _resolve_company_and_period(company, period)

    targets = Target.objects.filter(
        company=company,
        financial_period=period,
    ).select_related("kpi_definition")

    if kpi_code:
        targets = targets.filter(kpi_definition__code=kpi_code)

    targets = targets.order_by("scope_type", "kpi_definition__code")

    results = []
    for tgt in targets:
        code = tgt.kpi_definition.code
        scope_type = tgt.scope_type
        scope_id = tgt.scope_id
        scope_name = str(scope_id)
        actual_val = Decimal("0.00")

        if scope_type == TargetScopeType.COMPANY:
            comp = Company.objects.filter(id=scope_id).first()
            scope_name = comp.name if comp else str(scope_id)
            cmp = compare_periods(company, code, period, period, scope_type="company", scope_id=scope_id)
            actual_val = cmp.get("value_a") or Decimal("0.00")

        elif scope_type == TargetScopeType.BRANCH:
            br = Branch.objects.filter(id=scope_id).first()
            scope_name = br.name if br else str(scope_id)
            cmp = compare_periods(company, code, period, period, scope_type="branch", scope_id=scope_id)
            actual_val = cmp.get("value_a") or Decimal("0.00")

        elif scope_type == TargetScopeType.VEHICLE:
            v_pnl = get_vehicle_pnl(company, period, vehicle=scope_id)
            if v_pnl:
                row = v_pnl[0]
                scope_name = f"{row['unit_no']} ({row['registration_no']})"
                if code == "fuel_km_per_litre":
                    actual_val = (
                        round(row["km_driven"] / row["fuel_litres"], 4)
                        if (row["fuel_litres"] and row["fuel_litres"] > Decimal("0.000"))
                        else Decimal("0.00")
                    )
                elif code == "maintenance_cost":
                    actual_val = (row["maintenance_cost"] or Decimal("0.00")) + (row["repair_cost"] or Decimal("0.00"))
                elif code == "revenue":
                    actual_val = row["total_revenue"]
                elif code == "profit":
                    actual_val = row["gross_margin"]
                elif code == "km":
                    actual_val = row["km_driven"]
                elif code == "trips":
                    actual_val = Decimal(str(row["trip_count"]))
                elif code == "utilization_pct":
                    actual_val = row["utilization_pct"] or Decimal("0.00")
                elif code in row:
                    actual_val = row[code] or Decimal("0.00")

        elif scope_type in (TargetScopeType.ROUTE, TargetScopeType.DRIVER, TargetScopeType.CUSTOMER):
            entities = compare_entities(company, period, scope_type, code)
            matched = next((e for e in entities if str(e["entity_id"]) == str(scope_id)), None)
            if matched:
                scope_name = matched["entity_name"]
                actual_val = matched["metric_value"] or Decimal("0.00")
            else:
                if scope_type == TargetScopeType.ROUTE:
                    r = Route.objects.filter(id=scope_id).first()
                    scope_name = r.name if r else str(scope_id)
                elif scope_type == TargetScopeType.DRIVER:
                    d = Driver.objects.filter(id=scope_id).first()
                    scope_name = d.full_name if d else str(scope_id)
                elif scope_type == TargetScopeType.CUSTOMER:
                    c = Customer.objects.filter(id=scope_id).first()
                    scope_name = c.name if c else str(scope_id)

        target_val = tgt.target_value
        actual_val = actual_val if actual_val is not None else Decimal("0.00")
        variance = actual_val - target_val
        variance_pct = (
            round((variance / target_val) * Decimal("100.0"), 4)
            if target_val != Decimal("0.00")
            else None
        )

        results.append(
            {
                "scope_type": scope_type,
                "scope_id": scope_id,
                "scope_name": scope_name,
                "kpi_code": code,
                "target_value": target_val,
                "actual_value": actual_val,
                "variance": variance,
                "variance_pct": variance_pct,
            }
        )

    return results


def get_executive_dashboard(company, period):
    """
    High-level operational and financial overview for management and executive leadership.
    Requires analytics:executive permission.
    """
    from apps.analytics.services.comparison_service import compare_entities

    company, period = _resolve_company_and_period(company, period)

    # 1. KPI summary rollup
    summary = get_kpi_summary(company, period)

    # 2. Delay grace minutes setting
    raw_grace = get_setting("delay_grace_minutes", company_id=company.id)
    delay_grace_minutes = int(raw_grace) if raw_grace is not None else 30

    # 3. Dispatch performance %
    trips_dispatch = Trip.objects.filter(
        company=company,
        end_at__isnull=False,
        end_at__date__gte=period.start_date,
        end_at__date__lte=period.end_date,
        start_at__isnull=False,
        dispatch__planned_departure_at__isnull=False,
    ).select_related("dispatch")

    total_dispatch_trips = trips_dispatch.count()
    grace_delta = datetime.timedelta(minutes=delay_grace_minutes)
    on_time_dispatches = sum(
        1 for t in trips_dispatch if t.start_at <= (t.dispatch.planned_departure_at + grace_delta)
    )
    dispatch_performance_pct = (
        round((Decimal(on_time_dispatches) / Decimal(total_dispatch_trips)) * Decimal("100.0"), 4)
        if total_dispatch_trips > 0
        else None
    )

    # 4. Active vehicles count and average utilization (separated prime movers and trailers)
    vpms = VehiclePeriodMetrics.objects.filter(
        company=company,
        financial_period=period,
    ).select_related("vehicle__vehicle_type")

    prime_vpms = vpms.exclude(vehicle__vehicle_type__category__in=["trailer", "container"])
    trailer_vpms = vpms.filter(vehicle__vehicle_type__category__in=["trailer", "container"])

    active_vehicles = prime_vpms.filter(trip_count__gt=0).count()
    active_trailers = trailer_vpms.filter(trip_count__gt=0).count()

    days_in_period = Decimal(str((period.end_date - period.start_date).days + 1))
    prime_list = list(prime_vpms)
    trailer_list = list(trailer_vpms)

    avg_utilization = None
    if prime_list and days_in_period > Decimal("0.0"):
        util_sum = sum(
            round((Decimal(str(v.active_days)) / days_in_period) * Decimal("100.0"), 4)
            for v in prime_list
        )
        avg_utilization = round(util_sum / Decimal(str(len(prime_list))), 4)

    trailer_utilization = None
    if trailer_list and days_in_period > Decimal("0.0"):
        util_sum = sum(
            round((Decimal(str(v.active_days)) / days_in_period) * Decimal("100.0"), 4)
            for v in trailer_list
        )
        trailer_utilization = round(util_sum / Decimal(str(len(trailer_list))), 4)

    # 5. RRR pipeline
    rrr_counts = (
        RRR.objects.filter(company=company, deleted_at__isnull=True)
        .values("status")
        .annotate(cnt=Count("id"))
    )
    rrr_pipeline = {r["status"]: r["cnt"] for r in rrr_counts}

    # 6. Open exceptions by exception_type
    open_exc = (
        OperationException.objects.filter(company=company, status="open")
        .values("exception_type")
        .annotate(cnt=Count("id"))
    )
    open_exceptions = {e["exception_type"]: e["cnt"] for e in open_exc}

    # 7. Top 5 and Bottom 5 customers by profit
    cust_entities = compare_entities(company, period, "customer", "profit")
    # Top 5
    top_5_cust = [
        {
            "customer_id": e["entity_id"],
            "customer_name": e["entity_name"],
            "profit": e["metric_value"],
            "rank": e["rank"],
        }
        for e in cust_entities[:5]
    ]

    # Bottom 5 (ordered by lowest profit first)
    cust_sorted_asc = sorted(cust_entities, key=lambda x: (x["metric_value"] or Decimal("0.00"), x["entity_name"]))
    bottom_5_cust = [
        {
            "customer_id": e["entity_id"],
            "customer_name": e["entity_name"],
            "profit": e["metric_value"],
            "rank": e["rank"],
        }
        for e in cust_sorted_asc[:5]
    ]

    period_name = period.name

    return {
        "company_id": company.id,
        "financial_period_id": period.id,
        "period_name": period_name,
        "revenue": summary["total_revenue"],
        "trips": summary["trip_count"],
        "active_vehicles": active_vehicles,
        "active_trailers": active_trailers,
        "prime_mover_count": len(prime_list),
        "trailer_count": len(trailer_list),
        "vehicle_utilization_pct": avg_utilization,
        "trailer_utilization_pct": trailer_utilization,
        "dispatch_performance_pct": dispatch_performance_pct,
        "on_time_delivery_pct": summary["on_time_delivery_pct"],
        "fuel_consumption": {
            "litres": summary["fuel_litres"],
            "cost": summary["fuel_cost"],
            "km_per_litre": summary["km_per_litre"],
        },
        "maintenance_cost": (
            (summary["maintenance_cost"] or Decimal("0.00"))
            + (summary["repair_cost"] or Decimal("0.00"))
            + (summary["parts_cost"] or Decimal("0.00"))
            + (summary["tyre_cost"] or Decimal("0.00"))
        ),
        "vehicle_pnl_totals": {
            "total_revenue": summary["total_revenue"],
            "total_cost": summary["total_cost"],
            "gross_margin": summary["gross_margin"],
            "gross_margin_pct": summary["gross_margin_pct"],
        },
        "rrr_pipeline": rrr_pipeline,
        "open_exceptions": open_exceptions,
        "top_5_customers_by_profit": top_5_cust,
        "bottom_5_customers_by_profit": bottom_5_cust,
    }
