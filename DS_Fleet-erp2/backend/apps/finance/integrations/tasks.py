import logging
import uuid
from typing import Any

from apps.finance.models import FinancialPosting
from apps.finance.services.inbound_service import upsert_ap_balances, upsert_ar_balances
from apps.finance.services.outbox_service import (
    fetch_pending_postings,
    mark_posting_result,
)
from apps.platform.models import Company
from core.integrations.auth import apply_outbound_auth
from core.integrations.client import IntegrationHttpClient
from core.integrations.config import list_configured_companies, load_integration_config
from core.integrations.events import record_integration_event
from core.integrations.mapper import map_records
from core.integrations.templates import parse_outbound_response, render_outbound_template

logger = logging.getLogger(__name__)


def push_oracle_postings_for_company(company_code: str) -> dict[str, Any]:
    """
    Pushes pending financial postings to Oracle via configured push_url and payload template.
    Marks sync results from the provider's response.
    Optionally pulls AR/AP balances if endpoints are configured.
    """
    config = load_integration_config(company_code, "oracle")
    if not config or not config.enabled or config.mode != "push" or not config.push_url:
        return {"status": "skipped", "reason": "not configured for push mode"}

    company = Company.objects.filter(code=company_code).first()
    if not company:
        return {"status": "error", "reason": f"Company '{company_code}' not found in database"}

    if not config.template:
        return {"status": "error", "reason": "No outbound template configured"}

    client = IntegrationHttpClient()
    headers: dict[str, str] = {"Content-Type": "application/json"}
    apply_outbound_auth(headers, config.outbound_auth)

    postings_data = fetch_pending_postings(company=company, limit=50)
    success_count = 0
    failed_count = 0

    for posting_dict in postings_data:
        posting_id = posting_dict.get("id")
        try:
            # 1. Render template
            payload = render_outbound_template(
                config.template.template,
                header=posting_dict,
                lines=posting_dict.get("lines"),
            )

            # 2. HTTP POST to Oracle
            resp = client.request(
                "POST",
                config.push_url,
                headers=headers,
                json_data=payload,
            )

            resp_json = resp.json() if resp.content else {}

            # 3. Parse response
            is_success, batch_ref, err_msg = parse_outbound_response(
                resp_json,
                config.template.response_mapping,
            )

            # 4. Mark posting result
            posting_obj = FinancialPosting.objects.get(id=posting_id)
            mark_posting_result(
                posting=posting_obj,
                accepted=is_success,
                oracle_batch_ref=batch_ref,
                error=err_msg,
            )

            if is_success:
                success_count += 1
            else:
                failed_count += 1

        except Exception as exc:
            logger.exception("Failed pushing posting %s to Oracle: %s", posting_id, exc)
            failed_count += 1
            try:
                posting_obj = FinancialPosting.objects.get(id=posting_id)
                mark_posting_result(
                    posting=posting_obj,
                    accepted=False,
                    error=str(exc),
                )
            except Exception:
                pass

    # Optional pull of AR/AP balances if URLs provided in raw config
    raw_cfg = config.raw_config
    if raw_cfg.get("ar_balances_pull_url"):
        try:
            ar_resp = client.request("GET", raw_cfg["ar_balances_pull_url"], headers=headers)
            if ar_resp.ok:
                ar_data = ar_resp.json()
                ar_rows, _ = map_records(ar_data, config.mapping) if config.mapping else (ar_data, [])
                if isinstance(ar_rows, list):
                    upsert_ar_balances(company=company, rows=ar_rows)
        except Exception as exc:
            logger.warning("Failed pulling AR balances for company %s: %s", company_code, exc)

    if raw_cfg.get("ap_balances_pull_url"):
        try:
            ap_resp = client.request("GET", raw_cfg["ap_balances_pull_url"], headers=headers)
            if ap_resp.ok:
                ap_data = ap_resp.json()
                ap_rows, _ = map_records(ap_data, config.mapping) if config.mapping else (ap_data, [])
                if isinstance(ap_rows, list):
                    upsert_ap_balances(company=company, rows=ap_rows)
        except Exception as exc:
            logger.warning("Failed pulling AP balances for company %s: %s", company_code, exc)

    return {
        "status": "success",
        "processed": len(postings_data),
        "succeeded": success_count,
        "failed": failed_count,
    }


def push_all_oracle_postings() -> dict[str, Any]:
    """
    Executes Oracle postings push across all configured companies.
    Runs each company in its own try/except so one failure never stops the others.
    """
    results = {}
    companies = list_configured_companies("oracle")
    for code in companies:
        try:
            results[code] = push_oracle_postings_for_company(code)
        except Exception as exc:
            logger.exception("Unhandled error pushing Oracle postings for company %s: %s", code, exc)
            results[code] = {"status": "error", "error": str(exc)}
    return results
