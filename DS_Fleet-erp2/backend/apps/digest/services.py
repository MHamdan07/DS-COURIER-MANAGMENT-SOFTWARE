import datetime
import logging
from typing import Any
import uuid
from zoneinfo import ZoneInfo
from django.db.models import Count, Q
from django.utils import timezone
from apps.operations.models import ExceptionStatus, ExceptionType, OperationException
from apps.platform.models import Branch, Company
from apps.platform.services.approval_service import DOCUMENT_TYPE_LABELS
from .constants import MAX_ITEMS, OLD_PENDING_DAYS
from .models import DigestSettings

logger = logging.getLogger(__name__)


def batch_resolve_source_documents(
    source_refs: list[tuple[str, Any]], company=None
) -> dict[tuple[str, str], tuple[str, str]]:
    """
    Given a list of (source_entity_type, source_entity_id) tuples, performs
    batch lookups (one query per source type) to resolve:
      (source_entity_type.lower(), str(source_entity_id)) -> (human_label, human_number)

    Reuses DOCUMENT_TYPE_LABELS and follows the same document number resolution
    as apps.platform.services.approval_service.get_document_display_info.
    Enforces company scoping when company is supplied (cross-company records are excluded).
    """
    result: dict[tuple[str, str], tuple[str, str]] = {}
    if not source_refs:
        return result

    # Group valid UUIDs by normalized type
    grouped: dict[str, set[uuid.UUID]] = {}
    for st, sid in source_refs:
        if not st or not sid:
            continue
        try:
            u_id = uuid.UUID(str(sid))
            grouped.setdefault(str(st).lower(), set()).add(u_id)
        except (ValueError, TypeError):
            continue

    company_id = getattr(company, "id", company) if company else None

    # 1. Fuel transactions: fuel, fuel_txn, fuel_transaction
    fuel_types = [t for t in ("fuel", "fuel_txn", "fuel_transaction") if t in grouped]
    if fuel_types:
        fuel_ids = set().union(*(grouped[t] for t in fuel_types))
        try:
            from apps.costs.models.fuel import FuelTransaction
            qs = FuelTransaction.objects.filter(id__in=fuel_ids)
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "fuel_no"):
                num = row["fuel_no"]
                sid_str = str(row["id"])
                for t in fuel_types:
                    result[(t, sid_str)] = ("Fuel Transaction", num)
        except Exception as exc:
            logger.debug("Failed batch resolving fuel transactions: %s", exc)

    # 2. Expenses: expense
    if "expense" in grouped:
        try:
            from apps.costs.models.expenses import Expense
            qs = Expense.objects.filter(id__in=grouped["expense"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "expense_no"):
                result[("expense", str(row["id"]))] = (
                    DOCUMENT_TYPE_LABELS.get("expense", "Expense"),
                    row["expense_no"],
                )
        except Exception as exc:
            logger.debug("Failed batch resolving expenses: %s", exc)

    # 3. Invoices: invoice
    if "invoice" in grouped:
        try:
            from apps.billing.models.invoice import Invoice
            qs = Invoice.objects.filter(id__in=grouped["invoice"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "invoice_no"):
                result[("invoice", str(row["id"]))] = (
                    DOCUMENT_TYPE_LABELS.get("invoice", "Invoice"),
                    row["invoice_no"],
                )
        except Exception as exc:
            logger.debug("Failed batch resolving invoices: %s", exc)

    # 4. RRR: rrr
    if "rrr" in grouped:
        try:
            from apps.operations.models.requisition import RRR
            qs = RRR.objects.filter(id__in=grouped["rrr"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "rrr_no"):
                result[("rrr", str(row["id"]))] = (
                    DOCUMENT_TYPE_LABELS.get("rrr", "RRR"),
                    row["rrr_no"],
                )
        except Exception as exc:
            logger.debug("Failed batch resolving rrr: %s", exc)

    # 5. Maintenance: job_card, maintenance, maintenance_job
    maint_types = [t for t in ("job_card", "maintenance", "maintenance_job") if t in grouped]
    if maint_types:
        maint_ids = set().union(*(grouped[t] for t in maint_types))
        try:
            from apps.maintenance.models.job import MaintenanceJob
            qs = MaintenanceJob.objects.filter(id__in=maint_ids)
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "job_card_no"):
                num = row["job_card_no"]
                sid_str = str(row["id"])
                for t in maint_types:
                    result[(t, sid_str)] = (DOCUMENT_TYPE_LABELS.get(t, "Maintenance Job Card"), num)
        except Exception as exc:
            logger.debug("Failed batch resolving maintenance jobs: %s", exc)

    # 6. Billing Notes: credit_note, debit_note, notes, note
    note_types = [t for t in ("credit_note", "debit_note", "notes", "note") if t in grouped]
    if note_types:
        note_ids = set().union(*(grouped[t] for t in note_types))
        try:
            from apps.billing.models.note import Note
            qs = Note.objects.filter(id__in=note_ids)
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "note_no"):
                num = row["note_no"]
                sid_str = str(row["id"])
                for t in note_types:
                    result[(t, sid_str)] = (DOCUMENT_TYPE_LABELS.get(t, "Credit/Debit Note"), num)
        except Exception as exc:
            logger.debug("Failed batch resolving billing notes: %s", exc)

    # 7. Job: job
    if "job" in grouped:
        try:
            from apps.operations.models.job import Job
            qs = Job.objects.filter(id__in=grouped["job"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "job_no"):
                result[("job", str(row["id"]))] = ("Job", row["job_no"])
        except Exception as exc:
            logger.debug("Failed batch resolving jobs: %s", exc)

    # 8. Trip: trip
    if "trip" in grouped:
        try:
            from apps.operations.models.trip import Trip
            qs = Trip.objects.filter(id__in=grouped["trip"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "trip_no"):
                result[("trip", str(row["id"]))] = ("Trip", row["trip_no"])
        except Exception as exc:
            logger.debug("Failed batch resolving trips: %s", exc)

    # 9. Salary advance: advance
    if "advance" in grouped:
        try:
            from apps.costs.models.expenses import SalaryAdvance
            qs = SalaryAdvance.objects.filter(id__in=grouped["advance"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "advance_no"):
                result[("advance", str(row["id"]))] = ("Salary Advance", row["advance_no"])
        except Exception as exc:
            logger.debug("Failed batch resolving salary advances: %s", exc)

    # 10. Purchase request: purchase, purchase_request
    pr_types = [t for t in ("purchase", "purchase_request") if t in grouped]
    if pr_types:
        pr_ids = set().union(*(grouped[t] for t in pr_types))
        try:
            from apps.maintenance.models.inventory import PurchaseRequest
            qs = PurchaseRequest.objects.filter(id__in=pr_ids)
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "pr_no"):
                num = row["pr_no"]
                sid_str = str(row["id"])
                for t in pr_types:
                    result[(t, sid_str)] = ("Purchase Request", num)
        except Exception as exc:
            logger.debug("Failed batch resolving purchase requests: %s", exc)

    # 11. Requisition: requisition
    if "requisition" in grouped:
        try:
            from apps.maintenance.models.inventory import Requisition
            qs = Requisition.objects.filter(id__in=grouped["requisition"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id", "requisition_no"):
                result[("requisition", str(row["id"]))] = ("Requisition", row["requisition_no"])
        except Exception as exc:
            logger.debug("Failed batch resolving requisitions: %s", exc)

    # 12. Incentive: incentive
    if "incentive" in grouped:
        try:
            from apps.costs.models.expenses import Incentive
            qs = Incentive.objects.filter(id__in=grouped["incentive"])
            if company_id:
                qs = qs.filter(company_id=company_id)
            for row in qs.values("id"):
                sid_str = str(row["id"])
                result[("incentive", sid_str)] = ("Incentive", f"INC-{sid_str[:8].upper()}")
        except Exception as exc:
            logger.debug("Failed batch resolving incentives: %s", exc)

    return result


def resolve_exception_ref_and_label(
    exc: Any,
    source_doc_map: dict[tuple[str, str], tuple[str, str]],
) -> tuple[str, str | None]:
    """
    Resolves (ref, source_label) following the priority order:
    1. Source record's real document number (fuel/expense/invoice/etc.)
    2. Job number
    3. Trip number
    4. Existing fallback:
       - <SOURCE_TYPE>-<id[:8]> with source_label
       - Vehicle unit_no or registration_no or VEH-<id[:8]> with source_label "Vehicle"
       - EXC-<id[:8]> with source_label None

    Accepts either an OperationException model instance or a dict from .values(...).
    """
    is_dict = isinstance(exc, dict)

    st = exc.get("source_entity_type") if is_dict else getattr(exc, "source_entity_type", None)
    sid = exc.get("source_entity_id") if is_dict else getattr(exc, "source_entity_id", None)

    # 1. Real document number from batch-resolved source documents
    if st and sid:
        st_lower = str(st).lower()
        sid_str = str(sid)
        if (st_lower, sid_str) in source_doc_map:
            label, doc_no = source_doc_map[(st_lower, sid_str)]
            if doc_no:
                return doc_no, label

    # 2. Job number
    if is_dict:
        job_no = exc.get("job__job_no")
    else:
        job = getattr(exc, "job", None)
        job_no = getattr(job, "job_no", None) if job else None

    if job_no:
        return job_no, "Job"

    # 3. Trip number
    if is_dict:
        trip_no = exc.get("trip__trip_no")
    else:
        trip = getattr(exc, "trip", None)
        trip_no = getattr(trip, "trip_no", None) if trip else None

    if trip_no:
        return trip_no, "Trip"

    # 4. Existing fallback
    if st and sid:
        st_lower = str(st).lower()
        label = "Fuel Transaction" if st_lower in ("fuel", "fuel_txn", "fuel_transaction") else DOCUMENT_TYPE_LABELS.get(st_lower, str(st).replace("_", " ").title())
        return f"{str(st).upper()}-{str(sid)[:8]}", label

    # Vehicle fallback
    if is_dict:
        v_unit = exc.get("vehicle__unit_no")
        v_reg = exc.get("vehicle__registration_no")
        v_id = exc.get("vehicle_id")
        if v_unit or v_reg or v_id:
            v_code = v_unit or v_reg or (f"VEH-{str(v_id)[:8]}" if v_id else None)
            if v_code:
                return v_code, "Vehicle"
        exc_id = exc.get("id")
    else:
        veh = getattr(exc, "vehicle", None)
        if veh:
            v_code = veh.unit_no or veh.registration_no or f"VEH-{str(veh.id)[:8]}"
            return v_code, "Vehicle"
        exc_id = getattr(exc, "id", None)

    return f"EXC-{str(exc_id)[:8] if exc_id else 'UNKNOWN'}", None


def _format_item(
    exc: OperationException,
    digest_date: datetime.date,
    tz: ZoneInfo,
    source_doc_map: dict[tuple[str, str], tuple[str, str]] | None = None,
) -> dict[str, Any]:
    exc_local_date = exc.created_at.astimezone(tz).date() if exc.created_at else digest_date
    age_days = max(0, (digest_date - exc_local_date).days)

    ref, source_label = resolve_exception_ref_and_label(exc, source_doc_map or {})

    vehicle_code = None
    if exc.vehicle:
        vehicle_code = exc.vehicle.unit_no or exc.vehicle.registration_no

    reason = dict(ExceptionType.choices).get(exc.exception_type, exc.exception_type.replace("_", " ").title())
    if exc.resolution_note and exc.status == ExceptionStatus.RESOLVED:
        reason = f"{reason} - {exc.resolution_note}"

    return {
        "exception_id": str(exc.id),
        "type": exc.exception_type,
        "ref": ref,
        "source_label": source_label,
        "vehicle_code": vehicle_code,
        "reason": reason,
        "amount": None,
        "created_at": exc.created_at.isoformat() if exc.created_at else None,
        "age_days": age_days,
    }


def build_digest_facts(
    company: Company | uuid.UUID | str,
    branch_or_None: Branch | uuid.UUID | str | None,
    digest_date: datetime.date | str,
) -> dict[str, Any]:
    """
    Pure read-only function that aggregates exception facts for a company
    (and optional branch) over the 24-hour window of digest_date in the
    company's configured timezone.
    Unavailable feature types configured in DigestSettings are excluded from
    all main sections and reported separately as 'unavailable_features'.
    """
    if isinstance(company, (str, uuid.UUID)):
        company_obj = Company.objects.filter(
            Q(id=company) if isinstance(company, uuid.UUID) else Q(code=company)
        ).first()
        if not company_obj:
            company_obj = Company.objects.get(id=company)
    else:
        company_obj = company

    branch_obj = None
    if branch_or_None is not None:
        if isinstance(branch_or_None, (str, uuid.UUID)):
            branch_obj = Branch.objects.filter(
                Q(id=branch_or_None) if isinstance(branch_or_None, uuid.UUID) else Q(code=branch_or_None, company=company_obj)
            ).first()
            if not branch_obj:
                branch_obj = Branch.objects.get(id=branch_or_None)
        else:
            branch_obj = branch_or_None

    if isinstance(digest_date, str):
        target_date = datetime.date.fromisoformat(digest_date)
    elif isinstance(digest_date, datetime.datetime):
        target_date = digest_date.date()
    else:
        target_date = digest_date

    # Determine timezone from DigestSettings or default
    tz_name = "Asia/Karachi"
    settings = DigestSettings.objects.filter(company=company_obj).first()
    if settings and settings.timezone:
        tz_name = settings.timezone

    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Karachi")

    window_start = datetime.datetime.combine(target_date, datetime.time.min).replace(tzinfo=tz)
    window_end = window_start + datetime.timedelta(days=1)

    # Read unavailable_feature_types from DigestSettings (or default if unconfigured)
    unavailable_types = {}
    if settings and isinstance(settings.unavailable_feature_types, dict):
        unavailable_types = settings.unavailable_feature_types
    elif settings is None:
        from .models import default_unavailable_feature_types
        unavailable_types = default_unavailable_feature_types()
    excluded_types = set(unavailable_types.keys())

    # Base filter by company (and branch if provided)
    raw_base_qs = OperationException.objects.filter(company=company_obj)
    if branch_obj is not None:
        raw_base_qs = raw_base_qs.filter(
            Q(branch=branch_obj)
            | Q(branch__isnull=True, job__branch=branch_obj)
            | Q(branch__isnull=True, trip__branch=branch_obj)
        )

    # Main operational base queryset excludes unavailable feature types
    base_qs = raw_base_qs
    if excluded_types:
        base_qs = base_qs.exclude(exception_type__in=excluded_types)

    # Window query for main operational exceptions
    window_qs = base_qs.filter(created_at__gte=window_start, created_at__lt=window_end)

    raised_count = window_qs.count()
    resolved_count = window_qs.filter(status=ExceptionStatus.RESOLVED).count()
    open_count = window_qs.filter(status=ExceptionStatus.OPEN).count()

    # Old pending: status open AND created more than OLD_PENDING_DAYS ago
    old_pending_cutoff = window_start - datetime.timedelta(days=OLD_PENDING_DAYS)
    old_pending_qs = (
        base_qs.filter(status=ExceptionStatus.OPEN, created_at__lt=old_pending_cutoff)
        .select_related("vehicle", "job", "trip")
        .order_by("created_at")
    )
    old_pending_count = old_pending_qs.count()
    old_pending_list = list(old_pending_qs[:MAX_ITEMS])

    summary = {
        "raised": raised_count,
        "resolved": resolved_count,
        "open": open_count,
        "old_pending": old_pending_count,
    }

    # Open by type (raised in window and still open)
    window_open_qs = window_qs.filter(status=ExceptionStatus.OPEN).select_related(
        "vehicle", "job", "trip"
    )
    type_counts = (
        window_open_qs.values("exception_type")
        .annotate(count=Count("id"))
        .order_by("-count")
    )

    open_items_by_type: dict[str, tuple[int, list[OperationException]]] = {}
    for entry in type_counts:
        t_name = entry["exception_type"]
        t_total = entry["count"]
        if t_total > 0:
            open_items_by_type[t_name] = (
                t_total,
                list(window_open_qs.filter(exception_type=t_name).order_by("created_at")[:MAX_ITEMS]),
            )

    # Resolved exceptions raised in window
    window_resolved_qs = (
        window_qs.filter(status=ExceptionStatus.RESOLVED)
        .select_related("vehicle", "job", "trip")
        .order_by("created_at")
    )
    resolved_list = list(window_resolved_qs[:MAX_ITEMS])

    # Pre-fetch source documents in a single batch across all items to be formatted
    all_excs_to_format = list(old_pending_list) + list(resolved_list)
    for _, item_list in open_items_by_type.values():
        all_excs_to_format.extend(item_list)

    source_refs = [
        (e.source_entity_type, e.source_entity_id)
        for e in all_excs_to_format
        if e.source_entity_type and e.source_entity_id
    ]
    source_doc_map = batch_resolve_source_documents(source_refs, company=company_obj)

    old_pending_items = [
        _format_item(exc, target_date, tz, source_doc_map=source_doc_map)
        for exc in old_pending_list
    ]

    open_by_type = {}
    for t_name, (t_total, t_items) in open_items_by_type.items():
        open_by_type[t_name] = {
            "count": t_total,
            "items": [
                _format_item(exc, target_date, tz, source_doc_map=source_doc_map)
                for exc in t_items
            ],
        }

    # Top vehicles by exceptions raised in window
    top_vehicles_raw = (
        window_qs.filter(vehicle__isnull=False)
        .values("vehicle_id", "vehicle__unit_no", "vehicle__registration_no")
        .annotate(count=Count("id"))
        .order_by("-count")[:5]
    )
    top_vehicles = [
        {
            "vehicle_id": str(v["vehicle_id"]),
            "vehicle_code": v["vehicle__unit_no"] or v["vehicle__registration_no"] or str(v["vehicle_id"])[:8],
            "count": v["count"],
        }
        for v in top_vehicles_raw
    ]

    resolved_items = [
        _format_item(exc, target_date, tz, source_doc_map=source_doc_map)
        for exc in resolved_list
    ]

    # Compute unavailable_features (newly created in the digest window yesterday only)
    unavailable_features = []
    if unavailable_types:
        unavail_window_qs = raw_base_qs.filter(
            created_at__gte=window_start, created_at__lt=window_end
        )
        for exc_type, label in unavailable_types.items():
            new_count = unavail_window_qs.filter(exception_type=exc_type).count()
            if new_count > 0:
                unavailable_features.append(
                    {
                        "type": exc_type,
                        "label": label,
                        "new_count": new_count,
                    }
                )

    return {
        "version": 1,
        "digest_date": target_date.isoformat(),
        "branch_id": str(branch_obj.id) if branch_obj else None,
        "generated_at": timezone.now().isoformat(),
        "summary": summary,
        "old_pending": {
            "count": old_pending_count,
            "items": old_pending_items,
        },
        "open_by_type": open_by_type,
        "top_vehicles": top_vehicles,
        "resolved": {
            "count": resolved_count,
            "items": resolved_items,
        },
        "unavailable_features": unavailable_features,
    }


def render_digest_text(facts: dict[str, Any]) -> str:
    """
    Renders facts dictionary into a short, human-readable plain-text summary.
    Uses human-readable ExceptionType labels and correct singular/plural forms.
    If summary.raised == 0 and old_pending == 0 -> "No exceptions yesterday ✅".
    Info lines for unavailable features are appended at the end.
    """
    summary = facts.get("summary", {})
    raised = summary.get("raised", 0)
    old_pending_count = summary.get("old_pending", 0)
    unavailable_features = facts.get("unavailable_features", [])

    if raised == 0 and old_pending_count == 0:
        lines = ["No exceptions yesterday ✅"]
        if unavailable_features:
            lines.append("")
            for u in unavailable_features:
                human_type = dict(ExceptionType.choices).get(
                    u["type"], u["type"].replace("_", " ").title()
                )
                count_str = "1 new yesterday" if u["new_count"] == 1 else f"{u['new_count']} new yesterday"
                lines.append(f"ℹ️ {human_type}: {count_str} ({u['label']})")
        return "\n".join(lines)

    resolved = summary.get("resolved", 0)
    still_open = summary.get("open", 0)
    digest_date = facts.get("digest_date", "")

    raised_str = "1 raised" if raised == 1 else f"{raised} raised"
    resolved_str = "1 resolved" if resolved == 1 else f"{resolved} resolved"
    open_str = "1 open" if still_open == 1 else f"{still_open} open"
    old_str = "1 old pending" if old_pending_count == 1 else f"{old_pending_count} old pending"

    lines = [
        f"Daily Digest: {digest_date}",
        f"Summary: {raised_str}, {resolved_str}, {open_str}, {old_str}",
    ]

    # Old Pending Section
    old_pending = facts.get("old_pending", {})
    if old_pending.get("count", 0) > 0:
        c = old_pending["count"]
        header_str = "Old Pending Exception" if c == 1 else "Old Pending Exceptions"
        lines.append("")
        lines.append(f"⚠️ {header_str} ({c}):")
        for item in old_pending.get("items", [])[:5]:
            v_str = f" [{item['vehicle_code']}]" if item.get("vehicle_code") else ""
            age_str = "1d old" if item["age_days"] == 1 else f"{item['age_days']}d old"
            lines.append(f"• {item['ref']}{v_str}: {item['reason']} ({age_str})")
        if c > 5:
            more_str = "1 more" if (c - 5) == 1 else f"{c - 5} more"
            lines.append(f"  ...and {more_str}")

    # Open by Type Section
    open_by_type = facts.get("open_by_type", {})
    if open_by_type:
        lines.append("")
        lines.append("Open Exceptions by Type:")
        for exc_type, type_data in open_by_type.items():
            count = type_data.get("count", 0)
            human_type = dict(ExceptionType.choices).get(
                exc_type, exc_type.replace("_", " ").title()
            )
            count_str = "1 exception" if count == 1 else f"{count} exceptions"
            lines.append(f"• {human_type} ({count_str}):")
            for item in type_data.get("items", [])[:5]:
                v_str = f" [{item['vehicle_code']}]" if item.get("vehicle_code") else ""
                lines.append(f"  - {item['ref']}{v_str}: {item['reason']}")
            if count > 5:
                more_str = "1 more" if (count - 5) == 1 else f"{count - 5} more"
                lines.append(f"  - ...and {more_str}")

    # Top Vehicles Section
    top_vehicles = facts.get("top_vehicles", [])
    if top_vehicles:
        lines.append("")
        lines.append("Top Vehicles with Exceptions:")
        for v in top_vehicles:
            exc_str = "1 exception" if v["count"] == 1 else f"{v['count']} exceptions"
            lines.append(f"• {v['vehicle_code']}: {exc_str}")

    # Unavailable Features info lines
    if unavailable_features:
        lines.append("")
        for u in unavailable_features:
            human_type = dict(ExceptionType.choices).get(
                u["type"], u["type"].replace("_", " ").title()
            )
            count_str = "1 new yesterday" if u["new_count"] == 1 else f"{u['new_count']} new yesterday"
            lines.append(f"ℹ️ {human_type}: {count_str} ({u['label']})")

    return "\n".join(lines)
