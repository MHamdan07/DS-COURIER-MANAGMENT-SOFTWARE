import logging
from typing import Any
from django.db.models import Max
from apps.platform.models import Company
from apps.tracking.models import TelemetryPoint
from apps.tracking.services.tracking_service import ingest_telemetry
from core.integrations.auth import apply_outbound_auth
from core.integrations.client import IntegrationHttpClient
from core.integrations.config import list_configured_companies, load_integration_config
from core.integrations.events import record_integration_event
from core.integrations.mapper import extract_by_dot_path, map_records

logger = logging.getLogger(__name__)


def poll_tracker_telemetry_for_company(company_code: str) -> dict[str, Any]:
    """
    Polls configured GPS tracker provider URL for a company in pull mode.
    Derives 'since' timestamp from existing TelemetryPoint data.
    """
    config = load_integration_config(company_code, "tracker")
    if not config or not config.enabled or config.mode != "pull" or not config.pull_url:
        return {"status": "skipped", "reason": "not configured for pull mode"}

    company = Company.objects.filter(code=company_code).first()
    if not company:
        return {"status": "error", "reason": f"Company '{company_code}' not found in database"}

    # Derive 'since' from existing data (not stored in state/DB)
    latest_pt = (
        TelemetryPoint.objects.filter(tracker_device__company=company)
        .order_by("-recorded_at")
        .first()
    )
    since_val = latest_pt.recorded_at.isoformat() if latest_pt else None

    client = IntegrationHttpClient()
    headers: dict[str, str] = {}
    apply_outbound_auth(headers, config.outbound_auth)

    current_url = config.pull_url
    params: dict[str, Any] = {}
    if since_val:
        params["since"] = since_val

    total_accepted = 0
    total_duplicates = 0
    total_rejected = 0
    page_count = 0
    max_pages = 50

    try:
        while current_url and page_count < max_pages:
            page_count += 1
            resp = client.request("GET", current_url, headers=headers, params=params if page_count == 1 else None)
            resp.raise_for_status()
            payload = resp.json()

            mapped_records, rejected_mapping = map_records(payload, config.mapping)
            if mapped_records:
                res = ingest_telemetry(company_id=company.id, points=mapped_records)
                total_accepted += res.get("accepted", 0)
                total_duplicates += res.get("duplicates", 0)
                total_rejected += res.get("rejected", 0) + len(rejected_mapping)
            else:
                total_rejected += len(rejected_mapping)

            # Check next page path
            if config.next_page_path:
                next_url = extract_by_dot_path(payload, config.next_page_path)
                current_url = str(next_url) if next_url else None
            else:
                current_url = None

        record_integration_event(
            company=company,
            integration="tracker",
            direction="in",
            event_type="pull_telemetry",
            status="success",
            error_message=f"Accepted: {total_accepted}, Duplicates: {total_duplicates}, Rejected: {total_rejected}",
        )
        return {
            "status": "success",
            "accepted": total_accepted,
            "duplicates": total_duplicates,
            "rejected": total_rejected,
            "pages": page_count,
        }

    except Exception as exc:
        logger.exception("Tracker pull failed for company %s: %s", company_code, exc)
        record_integration_event(
            company=company,
            integration="tracker",
            direction="in",
            event_type="pull_telemetry",
            status="failed",
            error_message=str(exc),
        )
        return {"status": "failed", "error": str(exc)}


def poll_all_tracker_telemetry() -> dict[str, Any]:
    """
    Executes tracker polling across all configured companies.
    Runs each company in its own try/except so one failure never stops the others.
    """
    results = {}
    companies = list_configured_companies("tracker")
    for code in companies:
        try:
            results[code] = poll_tracker_telemetry_for_company(code)
        except Exception as exc:
            logger.exception("Unhandled error polling tracker for company %s: %s", code, exc)
            results[code] = {"status": "error", "error": str(exc)}
    return results
