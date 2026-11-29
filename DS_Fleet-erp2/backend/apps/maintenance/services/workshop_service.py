from decimal import Decimal
import uuid
from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.platform.models import Branch, Company
from apps.masterdata.models import Location, Vendor
from apps.maintenance.models import ServiceCategory, Workshop, WorkshopCapability, WorkshopType
from .utils import get_user_uuid


def create_workshop(
    company_id: uuid.UUID,
    code: str,
    name: str,
    workshop_type: str,
    branch_id: uuid.UUID | None = None,
    vendor_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    labour_rate_per_hour: Decimal | None = None,
    user=None,
) -> Workshop:
    company = Company.objects.filter(id=company_id).first()
    if not company:
        raise NotFoundError(f"Company {company_id} not found.")

    if workshop_type == WorkshopType.IN_HOUSE:
        if not branch_id:
            raise BusinessRuleViolation("In-house workshop requires a branch.")
        branch = Branch.objects.filter(id=branch_id, company_id=company_id).first()
        if not branch:
            raise BusinessRuleViolation(f"Branch {branch_id} not found or does not belong to company {company_id}.")
        vendor = None
    elif workshop_type == WorkshopType.OUTSOURCED:
        if not vendor_id:
            raise BusinessRuleViolation("Outsourced workshop requires a vendor.")
        vendor = Vendor.objects.filter(id=vendor_id, company_id=company_id).first()
        if not vendor:
            raise BusinessRuleViolation(f"Vendor {vendor_id} not found or does not belong to company {company_id}.")
        if vendor.vendor_type != "workshop":
            raise BusinessRuleViolation(
                f"Vendor {vendor_id} for outsourced workshop must have vendor_type 'workshop' (found: {vendor.vendor_type})."
            )
        branch = None
    else:
        raise BusinessRuleViolation(f"Invalid workshop type: {workshop_type}.")

    location = None
    if location_id:
        location = Location.objects.filter(id=location_id, company_id=company_id).first()
        if not location:
            raise BusinessRuleViolation(f"Location {location_id} not found or does not belong to company {company_id}.")

    if labour_rate_per_hour is not None and labour_rate_per_hour < 0:
        raise BusinessRuleViolation("Labour rate per hour cannot be negative.")

    user_id = get_user_uuid(user)
    workshop = Workshop.objects.create(
        company=company,
        code=code,
        name=name,
        workshop_type=workshop_type,
        branch=branch,
        vendor=vendor,
        location=location,
        labour_rate_per_hour=labour_rate_per_hour,
        created_by=user_id,
        updated_by=user_id,
    )
    return workshop


def add_workshop_capability(
    workshop_id: uuid.UUID,
    service_category_id: uuid.UUID,
    user=None,
) -> WorkshopCapability:
    workshop = Workshop.objects.filter(id=workshop_id).first()
    if not workshop:
        raise NotFoundError(f"Workshop {workshop_id} not found.")

    category = ServiceCategory.objects.filter(id=service_category_id).first()
    if not category:
        raise NotFoundError(f"Service category {service_category_id} not found.")

    user_id = get_user_uuid(user)
    capability, created = WorkshopCapability.objects.get_or_create(
        workshop=workshop,
        service_category=category,
        defaults={"created_by": user_id, "updated_by": user_id},
    )
    return capability


def remove_workshop_capability(
    workshop_id: uuid.UUID,
    service_category_id: uuid.UUID,
    user=None,
) -> None:
    capability = WorkshopCapability.objects.filter(
        workshop_id=workshop_id,
        service_category_id=service_category_id,
    ).first()
    if not capability:
        raise NotFoundError("Workshop capability not found.")
    capability.delete()
