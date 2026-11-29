import uuid
from decimal import Decimal
from django.db.models import Q
from core.permissions import can
from core.exceptions import NotFoundError
from apps.masterdata.models import Customer, CustomerContact, Contract, RateCard
from apps.operations.models import RRR, Job, Trip
from apps.billing.models import Invoice
from apps.finance.api.serializers import _calculate_customer_aging
from apps.crm.models import Lead, Activity


from apps.crm.utils import get_user_company


def get_customer_360_data(customer_id: uuid.UUID, user) -> dict:
    """
    Assembles comprehensive read-only Customer 360 profile.
    Strictly read-only with block-level permission scoping.
    """
    user_company = get_user_company(user)
    customer_qs = Customer.objects.filter(id=customer_id).select_related("company", "owner_branch")
    if user_company:
        customer_qs = customer_qs.filter(company=user_company)
    customer = customer_qs.first()
    if not customer:
        raise NotFoundError(f"Customer {customer_id} not found.")

    can_view_finance = can(user, "billing:read") or can(user, "finance:read")
    can_view_contracts = can(user, "contracts:read") or can(user, "customers:read")
    can_view_rrr = can(user, "rrr:read")
    can_view_jobs = can(user, "jobs:read")
    can_view_trips = can(user, "trips:read")
    can_view_billing = can(user, "billing:read")
    can_view_crm = can(user, "crm:read")

    # 1. Header & Credit Info
    aging_data = _calculate_customer_aging(customer) if can_view_finance else None
    outstanding_ar = Decimal(aging_data["erp_open_invoices_total"]) if aging_data else Decimal("0.00")
    credit_limit = customer.credit_limit or Decimal("0.00")
    available_credit = (credit_limit - outstanding_ar) if customer.credit_limit is not None else None

    first_contact = customer.contacts.first()
    header = {
        "id": str(customer.id),
        "code": customer.customer_code,
        "name": customer.name,
        "tax_registration_no": customer.tax_registration_no,
        "ntn": customer.ntn,
        "strn": customer.strn or customer.tax_registration_no,
        "cnic": customer.cnic,
        "status": customer.status,
        "payment_terms_days": customer.payment_terms_days,
        "billing_cycle": customer.billing_cycle,
        "email": first_contact.email if first_contact else None,
        "phone": first_contact.phone if first_contact else None,
        "branch_name": customer.owner_branch.name if customer.owner_branch else None,
        "credit_limit": str(customer.credit_limit) if (customer.credit_limit is not None and can_view_finance) else None,
        "outstanding_ar": str(outstanding_ar) if can_view_finance else None,
        "available_credit": str(available_credit) if (available_credit is not None and can_view_finance) else None,
        "can_view_finance": can_view_finance,
    }

    # 2. Key Contacts
    contacts = []
    for c in customer.contacts.all().order_by("name"):
        contacts.append({
            "id": str(c.id),
            "name": c.name,
            "contact_role": c.contact_role,
            "email": c.email,
            "phone": c.phone,
        })

    # 3. Contracts & Active Rate Cards
    contracts_data = []
    if can_view_contracts:
        for ct in Contract.objects.filter(customer=customer).order_by("-created_at")[:10]:
            all_rcs = list(RateCard.objects.filter(contract=ct).order_by("valid_from", "created_at"))
            active_rc = next((rc for rc in all_rcs if rc.status == "active"), None) or (all_rcs[-1] if all_rcs else None)
            rc_info = None
            if active_rc:
                v_num = all_rcs.index(active_rc) + 1
                date_str = active_rc.valid_from.strftime("%d %b %Y") if active_rc.valid_from else "N/A"
                formatted_label = f"{ct.contract_no} – v{v_num} (from {date_str})"
                rc_info = {
                    "id": str(active_rc.id),
                    "code": f"RC-{str(active_rc.id)[:8].upper()}",
                    "version": f"v{v_num}",
                    "version_number": v_num,
                    "label": formatted_label,
                    "tariff_display": formatted_label,
                    "status": active_rc.status,
                    "valid_from": active_rc.valid_from.isoformat() if active_rc.valid_from else None,
                    "valid_to": active_rc.valid_to.isoformat() if active_rc.valid_to else None,
                }
            contracts_data.append({
                "id": str(ct.id),
                "contract_code": ct.contract_no,
                "contract_no": ct.contract_no,
                "title": f"Contract {ct.contract_no}",
                "contract_type": ct.contract_type,
                "status": ct.status,
                "start_date": ct.start_date.isoformat() if ct.start_date else None,
                "end_date": ct.end_date.isoformat() if ct.end_date else None,
                "valid_from": ct.start_date.isoformat() if ct.start_date else None,
                "valid_to": ct.end_date.isoformat() if ct.end_date else None,
                "billing_cycle": customer.billing_cycle,
                "active_rate_card": rc_info,
            })

    # 4. Recent Operations: RRRs, Jobs, Trips
    recent_rrrs = []
    if can_view_rrr:
        for r in RRR.objects.filter(customer=customer).order_by("-created_at")[:5]:
            recent_rrrs.append({
                "id": str(r.id),
                "rrr_no": r.rrr_no,
                "rrr_number": r.rrr_no,
                "status": r.status,
                "priority": r.priority,
                "required_delivery_date": r.required_delivery_at.isoformat() if r.required_delivery_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })

    recent_jobs = []
    if can_view_jobs:
        for j in Job.objects.filter(customer=customer).order_by("-created_at")[:5]:
            recent_jobs.append({
                "id": str(j.id),
                "job_no": j.job_no,
                "job_number": j.job_no,
                "status": j.status,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            })

    recent_trips = []
    if can_view_trips:
        for tr in Trip.objects.filter(job__customer=customer).select_related(
            "job", "job__pickup_location", "job__delivery_location", "vehicle", "driver"
        ).order_by("-created_at")[:5]:
            origin_name = tr.job.pickup_location.name if (tr.job and tr.job.pickup_location) else ""
            dest_name = tr.job.delivery_location.name if (tr.job and tr.job.delivery_location) else ""
            recent_trips.append({
                "id": str(tr.id),
                "trip_no": tr.trip_no,
                "trip_number": tr.trip_no,
                "status": tr.status,
                "origin": origin_name,
                "destination": dest_name,
                "vehicle_unit_no": tr.vehicle.unit_no if tr.vehicle else None,
                "driver_name": tr.driver.full_name if tr.driver else None,
                "started_at": tr.created_at.isoformat() if tr.created_at else None,
                "created_at": tr.created_at.isoformat() if tr.created_at else None,
            })

    # 5. Recent Invoices & AR Aging
    recent_invoices = []
    ar_aging = None
    if can_view_billing:
        for inv in Invoice.objects.filter(customer=customer).order_by("-created_at")[:5]:
            invoice_dt = (
                inv.invoice_date.isoformat()
                if inv.invoice_date
                else (inv.created_at.isoformat() if inv.created_at else None)
            )
            recent_invoices.append({
                "id": str(inv.id),
                "invoice_no": inv.invoice_no,
                "invoice_number": inv.invoice_no,
                "status": inv.status,
                "issue_date": invoice_dt,
                "created_at": invoice_dt,
                "due_date": inv.due_date.isoformat() if inv.due_date else None,
                "total_amount": str(inv.total_amount),
                "balance_due": str(inv.total_amount),
            })
        if aging_data:
            ar_aging = {
                "current_amount": aging_data["current_amount"],
                "current": aging_data["current_amount"],
                "aging_1_30": aging_data["aging_1_30"],
                "bucket_1_30": aging_data["aging_1_30"],
                "aging_31_60": aging_data["aging_31_60"],
                "bucket_31_60": aging_data["aging_31_60"],
                "aging_61_90": aging_data["aging_61_90"],
                "bucket_61_90": aging_data["aging_61_90"],
                "aging_90_plus": aging_data["aging_90_plus"],
                "bucket_90_plus": aging_data["aging_90_plus"],
                "total": aging_data["erp_open_invoices_total"],
            }

    # 6. Linked CRM Leads and Activities
    linked_leads = []
    linked_activities = []
    if can_view_crm:
        for l in Lead.objects.filter(customer=customer).order_by("-created_at"):
            linked_leads.append({
                "id": str(l.id),
                "lead_no": l.lead_no,
                "company_name": l.company_name,
                "stage": l.stage,
                "temperature": l.temperature,
                "est_monthly_value": str(l.est_monthly_value) if l.est_monthly_value else None,
                "converted_at": l.converted_at.isoformat() if l.converted_at else None,
            })
        for act in Activity.objects.filter(Q(customer=customer) | Q(lead__customer=customer)).distinct().order_by("-due_at")[:10]:
            linked_activities.append({
                "id": str(act.id),
                "activity_type": act.activity_type,
                "subject": act.subject,
                "status": act.status,
                "due_at": act.due_at.isoformat() if act.due_at else None,
                "notes": act.notes,
            })

    return {
        "header": header,
        "contacts": contacts,
        "contracts": contracts_data,
        "recent_rrrs": recent_rrrs,
        "recent_jobs": recent_jobs,
        "recent_trips": recent_trips,
        "recent_invoices": recent_invoices,
        "ar_aging": ar_aging,
        "linked_leads": linked_leads,
        "linked_activities": linked_activities,
    }
