from decimal import Decimal
import logging
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import dateparse, timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.models import Company, IntegrationEvent
from apps.masterdata.models import Customer, Vendor
from apps.billing.models import Invoice, InvoiceStatus
from apps.finance.models import (
    APBalance,
    ARBalance,
    FinancialPosting,
    FinancialPostingStatus,
)

logger = logging.getLogger(__name__)


def upsert_ar_balances(
    company: Company | uuid.UUID,
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    """
    Ingests AR balances from Oracle.
    Matches customers by oracle_customer_ref within the company.
    Updates only if incoming as_of is strictly newer than existing as_of.
    Unknown or invalid rows increment the rejected count.
    Logs an IntegrationEvent recording accepted & rejected counts.
    """
    company_obj = company if isinstance(company, Company) else Company.objects.filter(id=company).first()
    if not company_obj:
        raise BusinessRuleViolation(f"Company {company} not found.")

    accepted = 0
    rejected = 0

    with transaction.atomic():
        for r in rows:
            ref = r.get("oracle_customer_ref")
            raw_amt = r.get("balance_amount")
            raw_overdue = r.get("overdue_amount", Decimal("0.00"))
            raw_as_of = r.get("as_of")

            if not ref or raw_amt is None or not raw_as_of:
                rejected += 1
                continue

            try:
                amt = Decimal(str(raw_amt))
                overdue = Decimal(str(raw_overdue))
            except Exception:
                rejected += 1
                continue

            if isinstance(raw_as_of, str):
                as_of = dateparse.parse_datetime(raw_as_of)
                if as_of and timezone.is_naive(as_of):
                    as_of = timezone.make_aware(as_of)
            else:
                as_of = raw_as_of

            if not as_of:
                rejected += 1
                continue

            customer = Customer.objects.filter(
                company=company_obj,
                oracle_customer_ref=ref,
            ).first()

            if not customer:
                rejected += 1
                continue

            ar_obj = ARBalance.objects.filter(customer=customer).first()
            if ar_obj:
                if as_of > ar_obj.as_of:
                    ar_obj.balance_amount = amt
                    ar_obj.overdue_amount = overdue
                    ar_obj.as_of = as_of
                    ar_obj.save(update_fields=["balance_amount", "overdue_amount", "as_of", "updated_at"])
                    accepted += 1
                else:
                    # Ignore older records
                    pass
            else:
                ARBalance.objects.create(
                    customer=customer,
                    balance_amount=amt,
                    overdue_amount=overdue,
                    as_of=as_of,
                )
                accepted += 1

        IntegrationEvent.objects.create(
            company=company_obj,
            integration="oracle",
            direction="in",
            event_type="ar_balances",
            status="success" if accepted > 0 else ("failed" if rejected > 0 else "success"),
            error_message=f"accepted: {accepted}, rejected: {rejected}",
        )

    return {"accepted": accepted, "rejected": rejected}


def upsert_ap_balances(
    company: Company | uuid.UUID,
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    """
    Ingests AP balances from Oracle.
    Matches vendors by oracle_vendor_ref within the company.
    Updates only if incoming as_of is strictly newer than existing as_of.
    Ignores overdue_amount.
    Unknown or invalid rows increment the rejected count.
    Logs an IntegrationEvent recording accepted & rejected counts.
    """
    company_obj = company if isinstance(company, Company) else Company.objects.filter(id=company).first()
    if not company_obj:
        raise BusinessRuleViolation(f"Company {company} not found.")

    accepted = 0
    rejected = 0

    with transaction.atomic():
        for r in rows:
            ref = r.get("oracle_vendor_ref")
            raw_amt = r.get("balance_amount")
            raw_as_of = r.get("as_of")

            if not ref or raw_amt is None or not raw_as_of:
                rejected += 1
                continue

            try:
                amt = Decimal(str(raw_amt))
            except Exception:
                rejected += 1
                continue

            if isinstance(raw_as_of, str):
                as_of = dateparse.parse_datetime(raw_as_of)
                if as_of and timezone.is_naive(as_of):
                    as_of = timezone.make_aware(as_of)
            else:
                as_of = raw_as_of

            if not as_of:
                rejected += 1
                continue

            vendor = Vendor.objects.filter(
                company=company_obj,
                oracle_vendor_ref=ref,
            ).first()

            if not vendor:
                rejected += 1
                continue

            ap_obj = APBalance.objects.filter(vendor=vendor).first()
            if ap_obj:
                if as_of > ap_obj.as_of:
                    ap_obj.balance_amount = amt
                    ap_obj.as_of = as_of
                    ap_obj.save(update_fields=["balance_amount", "as_of", "updated_at"])
                    accepted += 1
                else:
                    pass
            else:
                APBalance.objects.create(
                    vendor=vendor,
                    balance_amount=amt,
                    as_of=as_of,
                )
                accepted += 1

        IntegrationEvent.objects.create(
            company=company_obj,
            integration="oracle",
            direction="in",
            event_type="ap_balances",
            status="success" if accepted > 0 else ("failed" if rejected > 0 else "success"),
            error_message=f"accepted: {accepted}, rejected: {rejected}",
        )

    return {"accepted": accepted, "rejected": rejected}


def get_customer_credit_position(
    customer: Customer | uuid.UUID,
    user: Any = None,
) -> dict[str, Any]:
    """
    Returns the real-time credit position for a customer:
    {credit_limit, ar_balance, unposted_invoices, available}.
    Information-only, never blocks transactions.
    Requires 'finance:read' or 'billing:read'.
    """
    if user and not (can(user, "finance:read") or can(user, "billing:read")):
        raise PermissionDeniedError("Permission finance:read or billing:read required.")

    cust = customer if isinstance(customer, Customer) else Customer.objects.filter(id=customer).first()
    if not cust:
        raise BusinessRuleViolation(f"Customer {customer} not found.")

    credit_limit = cust.credit_limit or Decimal("0.00")

    ar_obj = ARBalance.objects.filter(customer=cust).first()
    oracle_ar = ar_obj.balance_amount if ar_obj else Decimal("0.00")

    from apps.finance.api.serializers import _calculate_customer_aging
    aging = _calculate_customer_aging(cust)
    erp_open_ar = Decimal(aging["erp_open_invoices_total"])
    ar_balance = (oracle_ar + erp_open_ar) if oracle_ar > 0 else erp_open_ar

    # Unposted invoices: approved invoices not yet posted
    unposted_invoices_agg = Invoice.objects.filter(
        customer=cust,
        status=InvoiceStatus.APPROVED,
    ).aggregate(total=Sum("total_amount"))

    unposted_invoices = unposted_invoices_agg["total"] or Decimal("0.00")
    available = credit_limit - ar_balance - unposted_invoices

    return {
        "customer_id": str(cust.id),
        "credit_limit": str(credit_limit),
        "ar_balance": str(ar_balance),
        "unposted_invoices": str(unposted_invoices),
        "available": str(available),
        "erp_open_invoices": aging["erp_open_invoices_total"],
        "oracle_last_sync": ar_obj.as_of.isoformat() if ar_obj and ar_obj.as_of else None,
        "current_amount": aging["current_amount"],
        "aging_1_30": aging["aging_1_30"],
        "aging_31_60": aging["aging_31_60"],
        "aging_61_90": aging["aging_61_90"],
        "aging_90_plus": aging["aging_90_plus"],
    }
