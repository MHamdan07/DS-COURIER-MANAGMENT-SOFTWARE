import json
import logging
import uuid
from django.core.exceptions import RequestDataTooBig
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.platform.models import Company
from apps.tracking.services.tracking_service import ingest_telemetry
from core.integrations.auth import verify_inbound_auth
from core.integrations.config import list_configured_companies, load_integration_config
from core.integrations.events import record_integration_event
from core.integrations.mapper import map_records

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_RECORDS = 5000


def resolve_company_and_config(request, system: str):
    """
    Resolves the company and its integration configuration for an inbound request.
    Matches explicit header/query parameter, or matches against configured API credentials.
    """
    company_code = request.headers.get("X-Company-Code") or request.query_params.get("company")
    if company_code:
        company = Company.objects.filter(code__iexact=company_code).first()
        if not company:
            try:
                comp_uuid = uuid.UUID(str(company_code))
                company = Company.objects.filter(id=comp_uuid).first()
            except (ValueError, TypeError):
                company = None
        if not company:
            return None, None
        config = load_integration_config(company.code, system)
        return company, config

    # Fallback: scan configured companies for credentials match
    for code in list_configured_companies(system):
        cfg = load_integration_config(code, system)
        if cfg and cfg.enabled and cfg.inbound_auth:
            ok, _ = verify_inbound_auth(request, cfg.inbound_auth)
            if ok:
                comp = Company.objects.filter(code=code).first()
                if comp:
                    return comp, cfg

    return None, None


class TrackerTelemetryIngestView(APIView):
    """
    Inbound push endpoint for GPS tracker telemetry points.
    POST /api/v1/integrations/tracker/telemetry
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        # 1. Payload size check
        try:
            body = getattr(request, "body", b"")
        except RequestDataTooBig:
            return Response(
                {"detail": "Payload size exceeds 5 MB limit."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        if len(body) > MAX_BODY_BYTES:
            return Response(
                {"detail": f"Payload size exceeds 5 MB limit ({len(body)} bytes)."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        # 2. Company & Config resolution
        company, config = resolve_company_and_config(request, "tracker")
        if not company or not config or not config.enabled:
            return Response(
                {"detail": "Tracker integration is not configured or disabled for this company."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # 3. Inbound Authentication
        auth_ok, auth_err = verify_inbound_auth(request, config.inbound_auth)
        if not auth_ok:
            return Response(
                {"detail": auth_err or "Authentication failed."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # 4. JSON parsing
        try:
            raw_payload = json.loads(body.decode("utf-8")) if body else {}
        except json.JSONDecodeError as exc:
            return Response(
                {"detail": f"Malformed JSON: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 5. Declarative mapping
        mapped_records, rejected_mapping = map_records(raw_payload, config.mapping)

        # 6. Record count limit
        if len(mapped_records) > MAX_RECORDS:
            return Response(
                {"detail": f"Record count exceeds 5,000 limit ({len(mapped_records)} records)."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        # 7. Ingestion via existing business service
        ingest_res = ingest_telemetry(company_id=company.id, points=mapped_records)

        total_rejected = ingest_res.get("rejected", 0) + len(rejected_mapping)
        result = {
            "accepted": ingest_res.get("accepted", 0),
            "duplicates": ingest_res.get("duplicates", 0),
            "rejected": total_rejected,
        }

        # 8. Record Integration Event
        record_integration_event(
            company=company,
            integration="tracker",
            direction="in",
            event_type="telemetry",
            status="success" if result["accepted"] > 0 or result["duplicates"] > 0 else ("failed" if total_rejected > 0 else "success"),
            error_message=f"Accepted: {result['accepted']}, Duplicates: {result['duplicates']}, Rejected: {result['rejected']}",
        )

        return Response(result, status=status.HTTP_200_OK)
