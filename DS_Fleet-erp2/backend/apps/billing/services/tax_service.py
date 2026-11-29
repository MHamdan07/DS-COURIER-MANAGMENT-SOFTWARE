import datetime
from decimal import Decimal
import uuid
from django.db.models import Q
from apps.platform.models import TaxCode
from core.exceptions import BusinessRuleViolation


def resolve_tax_code_for_date(
    company_id: uuid.UUID,
    tax_code: TaxCode | None,
    invoice_date: datetime.date,
) -> TaxCode | None:
    """
    Validates that tax_code belongs to company_id and is valid on invoice_date.
    If expired/invalid on invoice_date, looks up an active TaxCode with the same
    code for the company that is valid on invoice_date.
    Raises BusinessRuleViolation if no valid tax code is found.
    """
    if not tax_code:
        return None

    if tax_code.company_id != company_id:
        raise BusinessRuleViolation(
            f"Tax code {tax_code.code} does not belong to company {company_id}."
        )

    # Check if the given tax_code row is valid on invoice_date
    is_valid = (
        tax_code.status == "active"
        and tax_code.valid_from <= invoice_date
        and (tax_code.valid_to is None or tax_code.valid_to >= invoice_date)
    )
    if is_valid:
        return tax_code

    # Fallback to the same-code row valid on invoice_date
    fallback = (
        TaxCode.objects.filter(
            company_id=company_id,
            code=tax_code.code,
            status="active",
            valid_from__lte=invoice_date,
        )
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=invoice_date))
        .order_by("-valid_from")
        .first()
    )
    if not fallback:
        raise BusinessRuleViolation(
            f"Tax code '{tax_code.code}' has no active definition valid on invoice date {invoice_date}."
        )
    return fallback


def resolve_line_tax(
    company_id: uuid.UUID,
    customer,
    invoice_date: datetime.date,
    specified_tax_code: TaxCode | None = None,
    amount: Decimal = Decimal("0.00"),
    discount_amount: Decimal = Decimal("0.00"),
) -> tuple[TaxCode | None, Decimal]:
    """
    Resolves applicable tax code and calculates tax amount for an invoice line.
    Rule 5:
    - customer default tax code if valid on the invoice date, else the same-code row valid on that date,
      else raise; no tax code -> no tax.
    - tax = round((amount - discount) * rate / 100, 2)
    """
    target_tax_code = specified_tax_code
    if target_tax_code is None and customer:
        target_tax_code = getattr(customer, "default_tax_code", None)

    if not target_tax_code:
        return None, Decimal("0.00")

    resolved_code = resolve_tax_code_for_date(company_id, target_tax_code, invoice_date)
    if not resolved_code:
        return None, Decimal("0.00")

    taxable_amount = amount - discount_amount
    if taxable_amount < Decimal("0.00"):
        taxable_amount = Decimal("0.00")

    rate = Decimal(str(resolved_code.rate_percent))
    tax_amount = round((taxable_amount * rate) / Decimal("100"), 2)
    return resolved_code, tax_amount
