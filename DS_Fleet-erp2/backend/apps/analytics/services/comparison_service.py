from decimal import Decimal
import uuid
from django.db.models import Count, F, Sum
from core.exceptions import BusinessRuleViolation
from apps.platform.models import Company, FinancialPeriod
from apps.analytics.models import TripMetrics
from apps.analytics.services.reporting_service import get_kpi_summary, get_vehicle_pnl


def _resolve_company(company):
    if isinstance(company, (str, uuid.UUID)):
        return Company.objects.get(id=company)
    return company


def _resolve_period(period):
    if isinstance(period, (str, uuid.UUID)):
        return FinancialPeriod.objects.get(id=period)
    return period


def compare_periods(company, kpi_code, period_a, period_b, scope_type="company", scope_id=None):
    """
    Compares realizing performance between period_a and period_b.
    Returns:
    {
        'company_id': ...,
        'kpi_code': ...,
        'scope_type': ...,
        'scope_id': ...,
        'period_a_id': ...,
        'value_a': ...,
        'period_b_id': ...,
        'value_b': ...,
        'change': ...,
        'change_pct': ...,
    }
    """
    company = _resolve_company(company)
    p_a = _resolve_period(period_a)
    p_b = _resolve_period(period_b)

    def _eval_period(period):
        if scope_type in ("company", "branch"):
            branch_arg = scope_id if scope_type == "branch" else None
            summary = get_kpi_summary(company, period, branch=branch_arg)

            if kpi_code == "revenue":
                return summary["total_revenue"]
            elif kpi_code == "profit":
                return summary["gross_margin"]
            elif kpi_code == "trips":
                return Decimal(str(summary["trip_count"]))
            elif kpi_code == "km":
                return summary["km_driven"]
            elif kpi_code == "gross_margin_pct":
                return summary["gross_margin_pct"]
            elif kpi_code == "fuel_km_per_litre":
                return summary["km_per_litre"]
            elif kpi_code == "on_time_delivery_pct":
                return summary["on_time_delivery_pct"]
            elif kpi_code == "revenue_per_km":
                return summary["revenue_per_km"]
            elif kpi_code == "cost_per_km":
                return summary["cost_per_km"]
            elif kpi_code == "maintenance_cost":
                return (summary["maintenance_cost"] or Decimal("0.00")) + (summary["repair_cost"] or Decimal("0.00"))
            elif kpi_code == "maintenance_cost_per_km":
                return summary["maintenance_cost_per_km"]
            elif kpi_code == "fuel_cost_per_km":
                return summary["fuel_cost_per_km"]
            elif kpi_code == "profit_per_trip":
                return summary["profit_per_trip"]
            elif kpi_code == "utilization_pct":
                return summary["utilization_pct"]
            else:
                return summary.get(kpi_code, Decimal("0.00"))

        elif scope_type == "vehicle":
            pnl_list = get_vehicle_pnl(company, period, vehicle=scope_id)
            if not pnl_list:
                return Decimal("0.00")
            row = pnl_list[0]
            if kpi_code == "revenue":
                return row["total_revenue"]
            elif kpi_code == "profit":
                return row["gross_margin"]
            elif kpi_code == "km":
                return row["km_driven"]
            elif kpi_code == "trips":
                return Decimal(str(row["trip_count"]))
            elif kpi_code == "fuel_km_per_litre":
                return (
                    round(row["km_driven"] / row["fuel_litres"], 4)
                    if row["fuel_litres"] and row["fuel_litres"] > Decimal("0.000")
                    else None
                )
            elif kpi_code == "revenue_per_km":
                return row["revenue_per_km"]
            elif kpi_code == "cost_per_km":
                return row["cost_per_km"]
            elif kpi_code == "maintenance_cost":
                return (row["maintenance_cost"] or Decimal("0.00")) + (row["repair_cost"] or Decimal("0.00"))
            elif kpi_code == "utilization_pct":
                return row["utilization_pct"]
            else:
                return row.get(kpi_code, Decimal("0.00"))

        return Decimal("0.00")

    val_a = _eval_period(p_a)
    val_b = _eval_period(p_b)

    change = None
    change_pct = None
    if val_a is not None and val_b is not None:
        change = val_b - val_a
        if val_a != Decimal("0.00"):
            change_pct = round((change / abs(val_a)) * Decimal("100.0"), 4)

    return {
        "company_id": company.id,
        "kpi_code": kpi_code,
        "scope_type": scope_type,
        "scope_id": scope_id,
        "period_a_id": p_a.id,
        "value_a": val_a,
        "period_b_id": p_b.id,
        "value_b": val_b,
        "change": change,
        "change_pct": change_pct,
    }


def compare_entities(company, period, entity_type, kpi_code):
    """
    Returns ranked rows for vehicle, route, driver, customer.
    Allowed entity_types: 'vehicle', 'route', 'driver', 'customer'
    Allowed kpi_codes: 'revenue', 'profit', 'profit_per_trip', 'revenue_per_km',
                       'cost_per_km', 'km', 'trips'
    """
    company = _resolve_company(company)
    period = _resolve_period(period)

    valid_entities = ("vehicle", "route", "driver", "customer")
    if entity_type not in valid_entities:
        raise BusinessRuleViolation(
            f"Invalid entity_type: '{entity_type}'. Allowed: {', '.join(valid_entities)}"
        )

    valid_kpis = (
        "revenue",
        "profit",
        "profit_per_trip",
        "revenue_per_km",
        "cost_per_km",
        "km",
        "trips",
    )
    if kpi_code not in valid_kpis:
        raise BusinessRuleViolation(
            f"Unsupported kpi_code: '{kpi_code}'. Supported: {', '.join(valid_kpis)}"
        )

    raw_items = []

    if entity_type == "vehicle":
        pnl_rows = get_vehicle_pnl(company, period)
        for row in pnl_rows:
            trips = row["trip_count"]
            margin = row["gross_margin"]
            km = row["km_driven"]

            # Hide zero-activity trailers from vehicle profit rankings by default
            is_trailer = row.get("vehicle_category") in ("trailer", "container")
            if is_trailer and trips == 0 and km == 0 and (row.get("total_revenue") or 0) == 0 and margin == 0:
                continue

            val = Decimal("0.00")
            if kpi_code == "revenue":
                val = row["total_revenue"]
            elif kpi_code == "profit":
                val = margin
            elif kpi_code == "profit_per_trip":
                val = round(margin / Decimal(str(trips)), 2) if trips > 0 else None
            elif kpi_code == "revenue_per_km":
                val = row["revenue_per_km"]
            elif kpi_code == "cost_per_km":
                val = row["cost_per_km"]
            elif kpi_code == "km":
                val = km
            elif kpi_code == "trips":
                val = Decimal(str(trips))

            raw_items.append(
                {
                    "entity_id": row["vehicle_id"],
                    "entity_name": row["registration_no"],
                    "entity_code": row["unit_no"],
                    "metric_value": val,
                }
            )

    else:
        # Route, Driver, or Customer from trip_metrics
        tm_qs = TripMetrics.objects.filter(
            trip__company=company,
            trip__end_at__isnull=False,
            trip__end_at__date__gte=period.start_date,
            trip__end_at__date__lte=period.end_date,
        ).select_related("trip", "trip__route", "trip__driver", "trip__job__customer")

        groups = {}
        for tm in tm_qs:
            t = tm.trip
            ent_id = None
            ent_name = ""
            ent_code = ""

            if entity_type == "route":
                if not t.route:
                    continue
                ent_id = t.route.id
                ent_name = t.route.name
                ent_code = t.route.route_code
            elif entity_type == "driver":
                if not t.driver:
                    continue
                ent_id = t.driver.id
                ent_name = t.driver.full_name
                ent_code = t.driver.driver_code
            elif entity_type == "customer":
                cust = getattr(getattr(t, "job", None), "customer", None)
                if not cust:
                    continue
                ent_id = cust.id
                ent_name = cust.name
                ent_code = cust.customer_code

            if ent_id not in groups:
                groups[ent_id] = {
                    "entity_id": ent_id,
                    "entity_name": ent_name,
                    "entity_code": ent_code,
                    "revenue": Decimal("0.00"),
                    "profit": Decimal("0.00"),
                    "km": Decimal("0.0"),
                    "trips": 0,
                }

            groups[ent_id]["revenue"] += (tm.revenue or Decimal("0.00"))
            groups[ent_id]["profit"] += (tm.profit or Decimal("0.00"))
            if tm.distance_km is not None:
                groups[ent_id]["km"] += tm.distance_km
            groups[ent_id]["trips"] += 1

        for g in groups.values():
            trips = g["trips"]
            profit = g["profit"]
            revenue = g["revenue"]
            km = g["km"]

            val = Decimal("0.00")
            if kpi_code == "revenue":
                val = revenue
            elif kpi_code == "profit":
                val = profit
            elif kpi_code == "profit_per_trip":
                val = round(profit / Decimal(str(trips)), 2) if trips > 0 else None
            elif kpi_code == "revenue_per_km":
                val = round(revenue / km, 4) if km > Decimal("0.0") else None
            elif kpi_code == "cost_per_km":
                val = round((revenue - profit) / km, 4) if km > Decimal("0.0") else None
            elif kpi_code == "km":
                val = km
            elif kpi_code == "trips":
                val = Decimal(str(trips))

            raw_items.append(
                {
                    "entity_id": g["entity_id"],
                    "entity_name": g["entity_name"],
                    "entity_code": g["entity_code"],
                    "metric_value": val,
                }
            )

    # Sort descending with None last, tie-breaking by entity_name ASC
    def _sort_key(item):
        val = item["metric_value"]
        has_val = 0 if val is not None else 1
        num_val = -val if val is not None else Decimal("0.00")
        return (has_val, num_val, item["entity_name"] or "")

    sorted_items = sorted(raw_items, key=_sort_key)

    # Apply standard competition rank (1, 2, 2, 4)
    results = []
    current_rank = 1
    last_val = object()
    for idx, item in enumerate(sorted_items, start=1):
        v = item["metric_value"]
        if v != last_val:
            current_rank = idx
            last_val = v
        results.append(
            {
                "entity_id": item["entity_id"],
                "entity_name": item["entity_name"],
                "entity_code": item["entity_code"],
                "metric_value": v,
                "rank": current_rank,
            }
        )

    return results
