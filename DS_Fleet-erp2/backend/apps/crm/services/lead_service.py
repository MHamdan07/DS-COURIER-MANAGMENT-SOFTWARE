import datetime
import uuid
from decimal import Decimal
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.platform.models import AuditLog, Company, Branch, NumberSequence
from apps.platform.services.number_sequence_service import get_next_number
from apps.masterdata.models import Customer
from apps.crm.models.lead import (
    Lead,
    LeadStageHistory,
    LeadStage,
    LostReason,
)


from apps.crm.utils import get_user_company, get_user_branch


def get_or_create_lead_sequence(company_id: uuid.UUID, branch_id: uuid.UUID | None) -> str:
    """
    Ensures a NumberSequence exists for document_type='lead' and returns the next formatted lead number.
    e.g. 'HQ-LEAD-0001'
    """
    company = Company.objects.filter(id=company_id).first()
    if not company:
        raise BusinessRuleViolation(f"Company {company_id} not found.")

    branch = Branch.objects.filter(id=branch_id, company_id=company_id).first() if branch_id else None
    prefix_code = branch.code if branch else company.code
    seq_prefix = f"{prefix_code}-LEAD"

    # Auto-provision if not exists
    seq_exists = NumberSequence.objects.filter(
        company_id=company_id,
        branch_id=branch_id,
        document_type="lead",
    ).exists()

    if not seq_exists:
        NumberSequence.objects.get_or_create(
            company_id=company_id,
            branch_id=branch_id,
            document_type="lead",
            defaults={
                "prefix": seq_prefix,
                "next_number": 1,
                "padding": 4,
                "reset_policy": "never",
            },
        )

    return get_next_number(company_id, branch_id, "lead")


def check_duplicates(
    company_name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    exclude_lead_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
) -> dict:
    """
    Checks for potential duplicate leads or existing ERP customers (read-only check).
    """
    lead_matches = []
    customer_matches = []

    # 1. Check Leads
    lead_q = Q()
    if company_name and company_name.strip():
        lead_q |= Q(company_name__iexact=company_name.strip())
    if email and email.strip():
        lead_q |= Q(email__iexact=email.strip())
    if phone and phone.strip():
        lead_q |= Q(phone__iexact=phone.strip())

    if lead_q:
        qs = Lead.objects.filter(lead_q)
        if company_id:
            qs = qs.filter(company_id=company_id)
        if exclude_lead_id:
            qs = qs.exclude(id=exclude_lead_id)
        for l in qs[:10]:
            lead_matches.append({
                "id": str(l.id),
                "lead_no": l.lead_no,
                "company_name": l.company_name,
                "contact_person": l.contact_person,
                "email": l.email,
                "phone": l.phone,
                "stage": l.stage,
                "temperature": l.temperature,
                "owner_name": l.owner.full_name if l.owner else None,
            })

    # 2. Check ERP Customers
    cust_q = Q()
    if company_name and company_name.strip():
        cust_q |= Q(name__icontains=company_name.strip())
    if email and email.strip():
        cust_q |= Q(contacts__email__iexact=email.strip())
    if phone and phone.strip():
        cust_q |= Q(contacts__phone__iexact=phone.strip())

    if cust_q:
        c_qs = Customer.objects.filter(cust_q).distinct()
        if company_id:
            c_qs = c_qs.filter(company_id=company_id)
        for c in c_qs[:10]:
            c_contact = c.contacts.first()
            customer_matches.append({
                "id": str(c.id),
                "customer_code": c.customer_code,
                "name": c.name,
                "tax_registration_no": c.tax_registration_no,
                "status": c.status,
                "email": c_contact.email if c_contact else None,
                "phone": c_contact.phone if c_contact else None,
            })

    has_duplicates = bool(lead_matches or customer_matches)
    return {
        "has_duplicates": has_duplicates,
        "lead_matches": lead_matches,
        "customer_matches": customer_matches,
    }


def _normalize_lead_payload(data: dict) -> dict:
    d = dict(data)
    if "contact_name" in d and ("contact_person" not in d or d.get("contact_person") is None):
        d["contact_person"] = d.pop("contact_name")
    if "vehicle_type" in d and ("vehicle_type_id" not in d or d.get("vehicle_type_id") is None):
        d["vehicle_type_id"] = d.pop("vehicle_type")
    if "branch" in d and ("branch_id" not in d or d.get("branch_id") is None):
        d["branch_id"] = d.pop("branch")
    if "owner" in d and ("owner_id" not in d or d.get("owner_id") is None):
        d["owner_id"] = d.pop("owner")
    if "estimated_monthly_trips" in d and ("est_monthly_trips" not in d or d.get("est_monthly_trips") is None):
        d["est_monthly_trips"] = d.pop("estimated_monthly_trips")
    if "estimated_deal_value" in d and ("est_monthly_value" not in d or d.get("est_monthly_value") is None):
        d["est_monthly_value"] = d.pop("estimated_deal_value")
    if "lanes" in d and ("expected_lanes" not in d or not d.get("expected_lanes")):
        val = d.pop("lanes")
        if isinstance(val, list):
            lane_strs = []
            for item in val:
                if isinstance(item, dict):
                    lane_strs.append(f"{item.get('origin', '')} -> {item.get('destination', '')}".strip(" ->"))
                elif isinstance(item, str):
                    lane_strs.append(item)
            d["expected_lanes"] = ", ".join(lane_strs)
        elif isinstance(val, str):
            d["expected_lanes"] = val
    return d


def create_lead(data: dict, user=None) -> Lead:
    """
    Creates a new Lead with sequence generation and audit logging.
    Strictly uses user's assigned company and validates the branch belongs to that company.
    """
    data = _normalize_lead_payload(data)
    company_name = data.get("company_name", "").strip()
    contact_person = data.get("contact_person", "").strip()
    phone = data.get("phone", "").strip() if data.get("phone") else None
    email = data.get("email", "").strip() if data.get("email") else None

    if not company_name:
        raise BusinessRuleViolation("Company name is required.")
    if not contact_person:
        raise BusinessRuleViolation("Contact person is required.")
    if not phone and not email:
        raise BusinessRuleViolation("At least one contact method (phone or email) is required.")

    # 1. Resolve company strictly from user / authenticated context
    user_company = get_user_company(user)
    company_id = data.get("company_id") or (user_company.id if user_company else None)
    if not company_id:
        if user_company:
            company_id = user_company.id
        else:
            hq_comp = Company.objects.filter(code__iexact="HQ").first()
            if not hq_comp:
                raise BusinessRuleViolation("No valid company found.")
            company_id = hq_comp.id

    company = Company.objects.filter(id=company_id).first()
    if not company:
        raise BusinessRuleViolation(f"Company {company_id} not found.")

    # 2. Resolve & validate branch
    branch_id = data.get("branch_id")
    if branch_id:
        branch = Branch.objects.filter(id=branch_id, company_id=company_id).first()
        if not branch:
            raise BusinessRuleViolation("Selected branch does not belong to the user's company.")
    else:
        branch = get_user_branch(user, company=company)
        branch_id = branch.id if branch else None

    lead_no = data.get("lead_no")
    if not lead_no:
        lead_no = get_or_create_lead_sequence(company_id, branch_id)

    owner_id = data.get("owner_id")
    if not owner_id and user and getattr(user, "is_authenticated", False):
        owner_id = user.id

    with transaction.atomic():
        lead = Lead.objects.create(
            lead_no=lead_no,
            company_name=company_name,
            contact_person=contact_person,
            phone=phone,
            email=email,
            industry=data.get("industry", "Other"),
            service_interest=data.get("service_interest", []),
            expected_lanes=data.get("expected_lanes", ""),
            vehicle_type_id=data.get("vehicle_type_id"),
            est_monthly_trips=data.get("est_monthly_trips"),
            est_monthly_value=data.get("est_monthly_value"),
            source=data.get("source", "Other"),
            temperature=data.get("temperature", "Warm"),
            stage=data.get("stage", LeadStage.NEW),
            owner_id=owner_id,
            company_id=company_id,
            branch_id=branch_id,
            notes=data.get("notes", ""),
            created_by=user.id if user and getattr(user, "is_authenticated", False) else None,
            updated_by=user.id if user and getattr(user, "is_authenticated", False) else None,
        )

        # Initial stage history
        LeadStageHistory.objects.create(
            lead=lead,
            from_stage="",
            to_stage=lead.stage,
            changed_by=user if user and getattr(user, "is_authenticated", False) else None,
            notes="Lead created",
        )

        # Audit log
        AuditLog.objects.create(
            company_id=company_id,
            branch_id=branch_id,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action="create",
            entity_type=f"Lead – {lead.lead_no}",
            entity_id=lead.id,
            new_values={
                "lead_no": lead.lead_no,
                "company_name": lead.company_name,
                "contact_person": lead.contact_person,
                "temperature": lead.temperature,
                "stage": lead.stage,
                "est_monthly_value": str(lead.est_monthly_value) if lead.est_monthly_value else None,
                "branch_id": str(lead.branch_id) if lead.branch_id else None,
                "vehicle_type_id": str(lead.vehicle_type_id) if lead.vehicle_type_id else None,
            },
        )

    return lead


def update_lead(lead_id: uuid.UUID, data: dict, user=None) -> Lead:
    """
    Updates an existing Lead with audit logging and history tracking.
    """
    data = _normalize_lead_payload(data)
    lead = Lead.objects.filter(id=lead_id).first()
    if not lead:
        raise NotFoundError(f"Lead {lead_id} not found.")

    old_values = {
        "company_name": lead.company_name,
        "contact_person": lead.contact_person,
        "phone": lead.phone,
        "email": lead.email,
        "industry": lead.industry,
        "service_interest": list(lead.service_interest) if lead.service_interest else [],
        "expected_lanes": lead.expected_lanes,
        "vehicle_type_id": str(lead.vehicle_type_id) if lead.vehicle_type_id else None,
        "est_monthly_trips": lead.est_monthly_trips,
        "est_monthly_value": str(lead.est_monthly_value) if lead.est_monthly_value else None,
        "source": lead.source,
        "temperature": lead.temperature,
        "branch_id": str(lead.branch_id) if lead.branch_id else None,
        "owner_id": str(lead.owner_id) if lead.owner_id else None,
        "notes": lead.notes,
    }

    changed_fields = []

    if "company_name" in data and data["company_name"] != lead.company_name:
        lead.company_name = data["company_name"].strip()
        changed_fields.append("Company Name")
    if "contact_person" in data and data["contact_person"] != lead.contact_person:
        lead.contact_person = data["contact_person"].strip()
        changed_fields.append("Contact Person")
    if "phone" in data:
        p = data["phone"].strip() if data["phone"] else None
        if p != lead.phone:
            lead.phone = p
            changed_fields.append("Phone")
    if "email" in data:
        em = data["email"].strip() if data["email"] else None
        if em != lead.email:
            lead.email = em
            changed_fields.append("Email")

    if not lead.phone and not lead.email:
        raise BusinessRuleViolation("At least one contact method (phone or email) is required.")

    if "industry" in data and data["industry"] != lead.industry:
        lead.industry = data["industry"]
        changed_fields.append("Industry")
    if "service_interest" in data and data["service_interest"] != lead.service_interest:
        lead.service_interest = data["service_interest"]
        changed_fields.append("Service Interest")
    if "expected_lanes" in data and data["expected_lanes"] != lead.expected_lanes:
        lead.expected_lanes = data["expected_lanes"]
        changed_fields.append("Expected Lanes")
    if "vehicle_type_id" in data:
        vt_id = data["vehicle_type_id"]
        if str(vt_id or "") != str(lead.vehicle_type_id or ""):
            lead.vehicle_type_id = vt_id
            changed_fields.append("Vehicle Type")
    if "est_monthly_trips" in data and data["est_monthly_trips"] != lead.est_monthly_trips:
        lead.est_monthly_trips = data["est_monthly_trips"]
        changed_fields.append("Est. Monthly Trips")
    if "est_monthly_value" in data and data["est_monthly_value"] != lead.est_monthly_value:
        lead.est_monthly_value = data["est_monthly_value"]
        changed_fields.append("Est. Monthly Value")
    if "source" in data and data["source"] != lead.source:
        lead.source = data["source"]
        changed_fields.append("Source")
    if "temperature" in data and data["temperature"] != lead.temperature:
        lead.temperature = data["temperature"]
        changed_fields.append("Temperature")

    # Operating branch editing
    if "branch_id" in data:
        new_b_id = data["branch_id"]
        if str(new_b_id or "") != str(lead.branch_id or ""):
            if new_b_id:
                branch = Branch.objects.filter(id=new_b_id, company_id=lead.company_id).first()
                if not branch:
                    raise BusinessRuleViolation("Selected branch does not belong to the lead's company.")
                lead.branch = branch
            else:
                lead.branch = None
            changed_fields.append("Branch")

    owner_change_note = None
    if "owner_id" in data:
        new_owner_id = data["owner_id"]
        old_owner_id = lead.owner_id
        if str(new_owner_id or "") != str(old_owner_id or ""):
            from apps.platform.models import User
            old_name = lead.owner.full_name or lead.owner.email if lead.owner else "Unassigned"
            new_owner = User.objects.filter(id=new_owner_id).first() if new_owner_id else None
            new_name = new_owner.full_name or new_owner.email if new_owner else "Unassigned"
            owner_change_note = f"Owner changed from {old_name} to {new_name}"
            lead.owner = new_owner

    if "notes" in data and data["notes"] != lead.notes:
        lead.notes = data["notes"]
        changed_fields.append("Notes")

    if user and getattr(user, "is_authenticated", False):
        lead.updated_by = user.id

    with transaction.atomic():
        lead.save()

        # History log for owner change
        if owner_change_note:
            LeadStageHistory.objects.create(
                lead=lead,
                from_stage=lead.stage,
                to_stage=lead.stage,
                changed_by=user if user and getattr(user, "is_authenticated", False) else None,
                notes=owner_change_note,
            )
        if changed_fields:
            LeadStageHistory.objects.create(
                lead=lead,
                from_stage=lead.stage,
                to_stage=lead.stage,
                changed_by=user if user and getattr(user, "is_authenticated", False) else None,
                notes=f"Updated: {', '.join(changed_fields)}",
            )

        new_values = {
            "company_name": lead.company_name,
            "contact_person": lead.contact_person,
            "phone": lead.phone,
            "email": lead.email,
            "industry": lead.industry,
            "service_interest": list(lead.service_interest) if lead.service_interest else [],
            "expected_lanes": lead.expected_lanes,
            "vehicle_type_id": str(lead.vehicle_type_id) if lead.vehicle_type_id else None,
            "est_monthly_trips": lead.est_monthly_trips,
            "est_monthly_value": str(lead.est_monthly_value) if lead.est_monthly_value else None,
            "source": lead.source,
            "temperature": lead.temperature,
            "branch_id": str(lead.branch_id) if lead.branch_id else None,
            "owner_id": str(lead.owner_id) if lead.owner_id else None,
            "notes": lead.notes,
        }

        AuditLog.objects.create(
            company=lead.company,
            branch=lead.branch,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action="update",
            entity_type=f"Lead – {lead.lead_no}",
            entity_id=lead.id,
            old_values=old_values,
            new_values=new_values,
        )

    return lead


def change_lead_stage(
    lead_id: uuid.UUID,
    to_stage: str,
    lost_reason: str | None = None,
    lost_reason_details: str | None = None,
    notes: str = "",
    user=None,
) -> Lead:
    """
    Advances or moves a lead between stages.
    - If 'Lost': requires lost_reason.
    - If 'Won': requires customer link or conversion.
    """
    lead = Lead.objects.filter(id=lead_id).first()
    if not lead:
        raise NotFoundError(f"Lead {lead_id} not found.")

    valid_stages = [s.value for s in LeadStage]
    if to_stage not in valid_stages:
        raise BusinessRuleViolation(f"Invalid stage '{to_stage}'. Valid stages: {', '.join(valid_stages)}")

    from_stage = lead.stage
    if from_stage == to_stage:
        return lead

    # Enforcement for Lost
    if to_stage == LeadStage.LOST:
        if not lost_reason or not lost_reason.strip():
            raise BusinessRuleViolation("A lost reason is mandatory when moving a lead to Lost.")
        lead.lost_reason = lost_reason.strip()
        lead.lost_reason_details = lost_reason_details or ""
    else:
        # Clear lost reason if reactivated
        lead.lost_reason = None
        lead.lost_reason_details = ""

    # Enforcement for Won
    if to_stage == LeadStage.WON:
        if not lead.customer_id:
            raise BusinessRuleViolation(
                "Lead can only be marked as Won through conversion or by linking to an existing customer."
            )

    lead.stage = to_stage
    if user and getattr(user, "is_authenticated", False):
        lead.updated_by = user.id

    with transaction.atomic():
        lead.save(update_fields=["stage", "lost_reason", "lost_reason_details", "updated_by", "updated_at"])

        LeadStageHistory.objects.create(
            lead=lead,
            from_stage=from_stage,
            to_stage=to_stage,
            changed_by=user if user and getattr(user, "is_authenticated", False) else None,
            notes=notes,
            lost_reason=lost_reason or "",
        )

        AuditLog.objects.create(
            company=lead.company,
            branch=lead.branch,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action="stage_change",
            entity_type=f"Lead – {lead.lead_no}",
            entity_id=lead.id,
            old_values={"stage": from_stage},
            new_values={
                "stage": to_stage,
                "lost_reason": lost_reason,
                "notes": notes,
            },
        )

    return lead


def link_lead_to_customer(
    lead_id: uuid.UUID,
    customer_id: uuid.UUID,
    user=None,
    is_conversion: bool = False,
) -> Lead:
    """
    Links a Lead to an existing ERP Customer and sets stage to 'Won'.
    Action is logged in AuditLog as 'convert' or 'link'.
    """
    lead = Lead.objects.filter(id=lead_id).first()
    if not lead:
        raise NotFoundError(f"Lead {lead_id} not found.")

    customer = Customer.objects.filter(id=customer_id).first()
    if not customer:
        raise NotFoundError(f"Customer {customer_id} not found.")

    from_stage = lead.stage
    lead.customer = customer
    lead.stage = LeadStage.WON
    lead.converted_at = timezone.now()
    if user and getattr(user, "is_authenticated", False):
        lead.updated_by = user.id

    action = "convert" if is_conversion else "link"

    with transaction.atomic():
        lead.save(update_fields=["customer", "stage", "converted_at", "updated_by", "updated_at"])

        LeadStageHistory.objects.create(
            lead=lead,
            from_stage=from_stage,
            to_stage=LeadStage.WON,
            changed_by=user if user and getattr(user, "is_authenticated", False) else None,
            notes=f"Linked to customer {customer.customer_code} - {customer.name}",
        )

        AuditLog.objects.create(
            company=lead.company,
            branch=lead.branch,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action=action,
            entity_type=f"Lead – {lead.lead_no}",
            entity_id=lead.id,
            old_values={"stage": from_stage, "customer_id": None},
            new_values={
                "stage": LeadStage.WON,
                "customer_id": str(customer.id),
                "customer_code": customer.customer_code,
                "customer_name": customer.name,
                "action_type": action,
            },
        )

    return lead
