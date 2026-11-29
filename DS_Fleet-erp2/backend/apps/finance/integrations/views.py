import json
import logging
import uuid
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.finance.models import FinancialPosting
from apps.finance.services.inbound_service import upsert_ap_balances, upsert_ar_balances
from apps.finance.services.outbox_service import (
    fetch_pending_postings,
    mark_posting_result,
    reset_stuck_postings,
)
from apps.tracking.integrations.views import resolve_company_and_config
from core.exceptions import BusinessRuleViolation
from core.integrations.auth import verify_inbound_auth
from core.integrations.events import record_integration_event
from core.integrations.mapper import map_records

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_RECORDS = 5000


def _check_oracle_request(request):
    """
    Common validation for inbound Oracle bridge requests:
    Checks size, resolves company/config, checks auth.
    Returns (company, config, error_response).
    """
    body = getattr(request, "body", b"")
    if len(body) > MAX_BODY_BYTES:
        return None, None, Response(
            {"detail": f"Payload size exceeds 5 MB limit ({len(body)} bytes)."},
            status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    company, config = resolve_company_and_config(request, "oracle")
    if not company or not config or not config.enabled:
        return None, None, Response(
            {"detail": "Oracle integration is not configured or disabled for this company."},
            status=status.HTTP_404_NOT_FOUND,
        )

    auth_ok, auth_err = verify_inbound_auth(request, config.inbound_auth)
    if not auth_ok:
        return None, None, Response(
            {"detail": auth_err or "Authentication failed."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    return company, config, None


class OracleFetchPendingView(APIView):
    """
    POST /api/v1/integrations/oracle/fetch-pending
    Fetches pending postings marked as 'sent'.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        company, config, err_resp = _check_oracle_request(request)
        if err_resp:
            return err_resp

        try:
            body_data = json.loads(request.body.decode("utf-8")) if request.body else {}
        except Exception:
            body_data = {}

        limit = int(body_data.get("limit", 100))
        postings = fetch_pending_postings(company=company, limit=limit)

        record_integration_event(
            company=company,
            integration="oracle",
            direction="out",
            event_type="bridge_fetch_pending",
            status="success",
            error_message=f"Fetched {len(postings)} pending postings",
        )
        return Response({"postings": postings, "count": len(postings)}, status=status.HTTP_200_OK)


class OracleMarkResultView(APIView):
    """
    POST /api/v1/integrations/oracle/mark-result
    Updates the sync result for a posting from 'sent' to 'accepted' or 'failed'.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        company, config, err_resp = _check_oracle_request(request)
        if err_resp:
            return err_resp

        try:
            body_data = json.loads(request.body.decode("utf-8")) if request.body else {}
        except Exception as exc:
            return Response({"detail": f"Invalid JSON: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

        posting_id_str = body_data.get("posting_id")
        if not posting_id_str:
            return Response({"detail": "Field 'posting_id' is required."}, status=status.HTTP_400_BAD_REQUEST)

        accepted = body_data.get("accepted")
        if accepted is None:
            return Response({"detail": "Field 'accepted' (boolean) is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            posting_id = uuid.UUID(str(posting_id_str))
        except ValueError:
            return Response({"detail": f"Invalid posting_id UUID: {posting_id_str}"}, status=status.HTTP_400_BAD_REQUEST)

        posting = FinancialPosting.objects.filter(id=posting_id, company=company).first()
        if not posting:
            return Response({"detail": f"Posting {posting_id} not found."}, status=status.HTTP_404_NOT_FOUND)

        oracle_batch_ref = body_data.get("oracle_batch_ref")
        error_msg = body_data.get("error")

        try:
            updated_posting = mark_posting_result(
                posting=posting,
                accepted=bool(accepted),
                oracle_batch_ref=oracle_batch_ref,
                error=error_msg,
            )
        except BusinessRuleViolation as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "id": str(updated_posting.id),
                "posting_no": updated_posting.posting_no,
                "status": updated_posting.status,
                "oracle_batch_ref": updated_posting.oracle_batch_ref,
                "error_message": updated_posting.error_message,
            },
            status=status.HTTP_200_OK,
        )


class OracleARBalancesView(APIView):
    """
    POST /api/v1/integrations/oracle/ar-balances
    Ingests AR balances from Oracle.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        company, config, err_resp = _check_oracle_request(request)
        if err_resp:
            return err_resp

        try:
            raw_payload = json.loads(request.body.decode("utf-8")) if request.body else {}
        except Exception as exc:
            return Response({"detail": f"Invalid JSON: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

        if config.mapping:
            rows, rejected = map_records(raw_payload, config.mapping)
        else:
            if isinstance(raw_payload, list):
                rows = raw_payload
            elif isinstance(raw_payload, dict):
                rows = raw_payload.get("rows") or raw_payload.get("data") or [raw_payload]
            else:
                rows = []

        if len(rows) > MAX_RECORDS:
            return Response(
                {"detail": f"Record count exceeds 5,000 limit ({len(rows)} rows)."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        res = upsert_ar_balances(company=company, rows=rows)
        return Response(res, status=status.HTTP_200_OK)


class OracleAPBalancesView(APIView):
    """
    POST /api/v1/integrations/oracle/ap-balances
    Ingests AP balances from Oracle.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        company, config, err_resp = _check_oracle_request(request)
        if err_resp:
            return err_resp

        try:
            raw_payload = json.loads(request.body.decode("utf-8")) if request.body else {}
        except Exception as exc:
            return Response({"detail": f"Invalid JSON: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

        if config.mapping:
            rows, rejected = map_records(raw_payload, config.mapping)
        else:
            if isinstance(raw_payload, list):
                rows = raw_payload
            elif isinstance(raw_payload, dict):
                rows = raw_payload.get("rows") or raw_payload.get("data") or [raw_payload]
            else:
                rows = []

        if len(rows) > MAX_RECORDS:
            return Response(
                {"detail": f"Record count exceeds 5,000 limit ({len(rows)} rows)."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        res = upsert_ap_balances(company=company, rows=rows)
        return Response(res, status=status.HTTP_200_OK)


class OracleResetStuckView(APIView):
    """
    POST /api/v1/integrations/oracle/reset-stuck
    Resets postings stuck in 'sent' status longer than N minutes back to 'pending'.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        company, config, err_resp = _check_oracle_request(request)
        if err_resp:
            return err_resp

        try:
            body_data = json.loads(request.body.decode("utf-8")) if request.body else {}
        except Exception:
            body_data = {}

        minutes = int(body_data.get("minutes", 60))
        count = reset_stuck_postings(company=company, minutes=minutes)

        record_integration_event(
            company=company,
            integration="oracle",
            direction="out",
            event_type="reset_stuck_postings",
            status="success",
            error_message=f"Reset {count} stuck postings (threshold: {minutes} mins)",
        )
        return Response({"reset_count": count}, status=status.HTTP_200_OK)
