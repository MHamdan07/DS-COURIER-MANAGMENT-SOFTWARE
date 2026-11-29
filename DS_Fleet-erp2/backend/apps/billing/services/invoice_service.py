import calendar
import datetime
from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone
from apps.billing.models import (
    BillingBasis,
    ChargeType,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
)
from apps.billing.services.closed_period_guard import check_closed_financial_period
from apps.billing.services.tax_service import resolve_line_tax
from apps.masterdata.models import Contract, Customer, RateCard
from apps.operations.models import Job, JobCharge, JobStatus, Trip, TripStatus
from apps.operations.services.job_service import mark_jobs_invoiced
from apps.platform.models import ApprovalRequest, Branch, Company, Currency, TaxCode
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.notification_service import notify_role
from apps.platform.services.number_sequence_service import get_next_number
from core.exceptions import BusinessRuleViolation


def recalc_invoice_totals(invoice_id: uuid.UUID) -> Invoice:
    """
    Recalculates subtotal, discount_amount, and tax_amount from lines.
    Note: total_amount is a DB GeneratedField so it automatically computes.
    """
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")

    lines_agg = invoice.lines.aggregate(
        subtotal=Sum(F("quantity") * F("rate")),
        discount=Sum("discount_amount"),
        tax=Sum("tax_amount"),
    )

    subtotal = lines_agg["subtotal"] or Decimal("0.00")
    discount = lines_agg["discount"] or Decimal("0.00")
    tax = lines_agg["tax"] or Decimal("0.00")

    invoice.subtotal = round(subtotal, 2)
    invoice.discount_amount = round(discount, 2)
    invoice.tax_amount = round(tax, 2)
    invoice.save(update_fields=["subtotal", "discount_amount", "tax_amount", "updated_at"])
    invoice.refresh_from_db()
    return invoice


def create_blank_invoice(
    customer: Customer | uuid.UUID,
    branch: Branch | uuid.UUID,
    billing_basis: str,
    invoice_date: datetime.date | None = None,
    currency: Currency | uuid.UUID | None = None,
    contract: Contract | uuid.UUID | None = None,
    period_from: datetime.date | None = None,
    period_to: datetime.date | None = None,
    user: Any = None,
    customer_po_reference: str | None = None,
) -> Invoice:
    """
    Creates a new blank draft invoice.
    """
    if isinstance(customer, uuid.UUID):
        customer = Customer.objects.get(id=customer)
    if isinstance(branch, uuid.UUID):
        branch = Branch.objects.get(id=branch)
    if isinstance(contract, uuid.UUID):
        contract = Contract.objects.get(id=contract)
    if isinstance(currency, uuid.UUID):
        currency = Currency.objects.get(id=currency)

    if branch.company_id != customer.company_id:
        raise BusinessRuleViolation("Branch and Customer must belong to the same company.")

    if customer.status == "pending_finance_review":
        raise BusinessRuleViolation(
            f"Cannot create invoice: Customer '{customer.name}' is pending finance review."
        )

    if contract and (contract.company_id != customer.company_id or contract.customer_id != customer.id):
        raise BusinessRuleViolation("Contract does not belong to the invoice customer or company.")

    if invoice_date is None:
        invoice_date = timezone.now().date()

    check_closed_financial_period(customer.company_id, invoice_date)

    if billing_basis == BillingBasis.MONTHLY_RENTAL:
        if not period_from or not period_to or period_to < period_from:
            raise BusinessRuleViolation("Monthly rental invoices require valid period_from and period_to.")

    if customer.payment_terms_days is not None and customer.payment_terms_days > 0:
        due_days = customer.payment_terms_days
    else:
        from apps.platform.services.settings_service import get_setting
        default_terms = get_setting("default_payment_terms_days", company_id=customer.company_id)
        due_days = int(default_terms) if default_terms is not None else 30
    due_date = invoice_date + datetime.timedelta(days=due_days)

    resolved_currency = currency or customer.currency or customer.company.base_currency
    if not resolved_currency:
        raise BusinessRuleViolation("No currency could be determined for invoice.")

    user_uid = getattr(user, "id", None) if user else None

    invoice_no = get_next_number(
        company_id=customer.company_id,
        branch_id=branch.id,
        document_type="invoice",
        date=invoice_date,
    )

    invoice = Invoice.objects.create(
        company_id=customer.company_id,
        branch=branch,
        invoice_no=invoice_no,
        customer=customer,
        contract=contract,
        billing_basis=billing_basis,
        invoice_date=invoice_date,
        due_date=due_date,
        period_from=period_from,
        period_to=period_to,
        currency=resolved_currency,
        subtotal=Decimal("0.00"),
        discount_amount=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        status=InvoiceStatus.DRAFT,
        customer_po_reference=customer_po_reference,
        created_by_id=user_uid,
        updated_by_id=user_uid,
    )
    return invoice


def add_invoice_line(
    invoice_id: uuid.UUID,
    description: str,
    quantity: Decimal,
    rate: Decimal,
    charge_type: str = ChargeType.OTHER,
    other_charge_label: str | None = None,
    tax_code: TaxCode | uuid.UUID | None = None,
    discount_amount: Decimal = Decimal("0.00"),
    job_id: uuid.UUID | None = None,
    trip_id: uuid.UUID | None = None,
    job_charge_id: uuid.UUID | None = None,
    rate_card_line_id: uuid.UUID | None = None,
    user: Any = None,
) -> InvoiceLine:
    """
    Adds a manual or referenced line item to a draft invoice.
    Recalculates totals afterwards.
    """
    invoice = Invoice.objects.select_related("customer", "company").filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")

    if invoice.status != InvoiceStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Invoice {invoice.invoice_no} is not in draft status ({invoice.status}); line modifications prohibited."
        )

    if isinstance(tax_code, uuid.UUID):
        tax_code = TaxCode.objects.get(id=tax_code)

    if quantity <= Decimal("0.00"):
        raise BusinessRuleViolation("Line quantity must be greater than zero.")
    if rate < Decimal("0.00"):
        raise BusinessRuleViolation("Line rate must be non-negative.")

    base_amount = round(quantity * rate, 2)
    if discount_amount < Decimal("0.00") or discount_amount > base_amount:
        raise BusinessRuleViolation(
            f"Discount amount ({discount_amount}) cannot be negative or exceed line amount ({base_amount})."
        )

    if charge_type == ChargeType.OTHER:
        if not other_charge_label or not str(other_charge_label).strip():
            raise BusinessRuleViolation("Specify charge is required when charge type is 'Other'.")
        if len(str(other_charge_label).strip()) > 100:
            raise BusinessRuleViolation("Specify charge cannot exceed 100 characters.")
        other_charge_label = str(other_charge_label).strip()
    else:
        other_charge_label = None

    # Job charge unbilled guard
    if job_charge_id:
        with transaction.atomic():
            jc = JobCharge.objects.select_for_update().filter(id=job_charge_id).first()
            if not jc:
                raise BusinessRuleViolation(f"Job charge {job_charge_id} not found.")

            already_billed = (
                InvoiceLine.objects.filter(job_charge_id=job_charge_id)
                .exclude(invoice__status=InvoiceStatus.CANCELLED)
                .exists()
            )
            if already_billed:
                raise BusinessRuleViolation(
                    f"Job charge {job_charge_id} is already billed on an active invoice."
                )

    resolved_tax_code, tax_amount = resolve_line_tax(
        company_id=invoice.company_id,
        customer=invoice.customer,
        invoice_date=invoice.invoice_date,
        specified_tax_code=tax_code,
        amount=base_amount,
        discount_amount=discount_amount,
    )
    tax_rate = resolved_tax_code.rate_percent if resolved_tax_code else Decimal("0.0000")

    user_uid = getattr(user, "id", None) if user else None

    line = InvoiceLine.objects.create(
        invoice=invoice,
        job_id=job_id,
        trip_id=trip_id,
        job_charge_id=job_charge_id,
        rate_card_line_id=rate_card_line_id,
        charge_type=charge_type,
        other_charge_label=other_charge_label,
        description=description,
        quantity=quantity,
        rate=rate,
        discount_amount=discount_amount,
        tax_code=resolved_tax_code,
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        created_by_id=user_uid,
        updated_by_id=user_uid,
    )


    recalc_invoice_totals(invoice.id)
    line.refresh_from_db()
    return line


def set_line_discount(
    line_id: uuid.UUID,
    discount_amount: Decimal,
    user: Any = None,
) -> InvoiceLine:
    """
    Sets discount on an invoice line while the invoice is draft.
    Recalculates tax and invoice totals.
    """
    line = InvoiceLine.objects.select_related("invoice", "invoice__customer", "tax_code").filter(id=line_id).first()
    if not line:
        raise BusinessRuleViolation(f"Invoice line {line_id} not found.")

    invoice = line.invoice
    if invoice.status != InvoiceStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Cannot modify discount: invoice {invoice.invoice_no} is '{invoice.status}' (only draft allowed)."
        )

    base_amount = round(line.quantity * line.rate, 2)
    if discount_amount < Decimal("0.00") or discount_amount > base_amount:
        raise BusinessRuleViolation(
            f"Discount amount ({discount_amount}) cannot be negative or exceed line amount ({base_amount})."
        )

    # Re-calculate tax with the new discount
    resolved_tc, tax_amount = resolve_line_tax(
        company_id=invoice.company_id,
        customer=invoice.customer,
        invoice_date=invoice.invoice_date,
        specified_tax_code=line.tax_code,
        amount=base_amount,
        discount_amount=discount_amount,
    )

    line.discount_amount = discount_amount
    line.tax_amount = tax_amount
    line.tax_rate = resolved_tc.rate_percent if resolved_tc else Decimal("0.0000")
    user_uid = getattr(user, "id", None) if user else None
    if user_uid:
        line.updated_by_id = user_uid
    line.save(update_fields=["discount_amount", "tax_amount", "tax_rate", "updated_by", "updated_at"])


    recalc_invoice_totals(invoice.id)
    line.refresh_from_db()
    return line


def create_invoice_from_jobs(
    customer: Customer | uuid.UUID,
    job_ids: list[uuid.UUID],
    invoice_date: datetime.date | None = None,
    billing_basis: str = BillingBasis.JOB,
    user: Any = None,
) -> Invoice:
    """
    Creates an invoice from a set of trip_closed jobs.
    Rule 1:
    - all jobs same company, customer and branch, status 'trip_closed', none of their charges already billed;
    - contract = shared contract or null;
    - one line per job charge (rate copied from the charge, trip = the job's verified trip);
    - raise if a job has no charges.
    """
    if billing_basis not in [BillingBasis.JOB, BillingBasis.TRIP]:
        raise BusinessRuleViolation(f"Billing basis for jobs must be 'job' or 'trip' (got '{billing_basis}').")

    if not job_ids:
        raise BusinessRuleViolation("At least one job ID must be provided to create an invoice.")

    if isinstance(customer, uuid.UUID):
        customer = Customer.objects.get(id=customer)

    if customer.status == "pending_finance_review":
        raise BusinessRuleViolation(
            f"Cannot create invoice: Customer '{customer.name}' is pending finance review."
        )

    if invoice_date is None:
        invoice_date = timezone.now().date()

    check_closed_financial_period(customer.company_id, invoice_date)

    with transaction.atomic():
        # Fetch jobs
        jobs = list(
            Job.objects.filter(id__in=job_ids).select_related("customer", "contract", "branch", "company")
        )
        if len(jobs) != len(set(job_ids)):
            found_ids = {j.id for j in jobs}
            missing = set(job_ids) - found_ids
            raise BusinessRuleViolation(f"Jobs not found: {missing}")

        first_job = jobs[0]
        branch_id = first_job.branch_id
        company_id = first_job.company_id

        # Verify same company, customer, branch
        for j in jobs:
            if j.company_id != company_id:
                raise BusinessRuleViolation("All jobs must belong to the same company.")
            if j.customer_id != customer.id:
                raise BusinessRuleViolation("All jobs must belong to the specified customer.")
            if j.branch_id != branch_id:
                raise BusinessRuleViolation("All jobs must belong to the same branch.")
            if j.status != JobStatus.TRIP_CLOSED:
                raise BusinessRuleViolation(
                    f"Job {j.job_no} cannot be invoiced: status is '{j.status}' (expected 'trip_closed')."
                )

        # Shared contract resolution
        contract_ids = {j.contract_id for j in jobs if j.contract_id is not None}
        shared_contract = None
        if len(contract_ids) == 1 and all(j.contract_id is not None for j in jobs):
            shared_contract = first_job.contract

        # Lock charges and verify unbilled
        charge_ids = list(JobCharge.objects.filter(job__in=jobs).values_list("id", flat=True))
        list(JobCharge.objects.select_for_update().filter(id__in=charge_ids))
        charges = list(
            JobCharge.objects.filter(id__in=charge_ids)
            .select_related("job", "rate_card_line")
        )

        job_charges_map: dict[uuid.UUID, list[JobCharge]] = {j.id: [] for j in jobs}
        for ch in charges:
            job_charges_map[ch.job_id].append(ch)

        for j in jobs:
            if not job_charges_map[j.id]:
                raise BusinessRuleViolation(f"Job {j.job_no} has no charges and cannot be invoiced.")

        # Check if any charge is already billed on an active invoice
        charge_ids = [ch.id for ch in charges]
        already_billed_line = (
            InvoiceLine.objects.filter(job_charge_id__in=charge_ids)
            .exclude(invoice__status=InvoiceStatus.CANCELLED)
            .select_related("invoice", "job_charge")
            .first()
        )
        if already_billed_line:
            raise BusinessRuleViolation(
                f"Job charge {already_billed_line.job_charge_id} on job {already_billed_line.job_charge.job.job_no} "
                f"is already billed on invoice {already_billed_line.invoice.invoice_no}."
            )

        # Extract customer PO reference from first job RRR if present
        first_job_rrr = getattr(first_job, "rrr", None)
        po_ref = first_job_rrr.customer_reference if (first_job_rrr and first_job_rrr.customer_reference) else None

        # Create draft invoice
        invoice = create_blank_invoice(
            customer=customer,
            branch=first_job.branch,
            billing_basis=billing_basis,
            invoice_date=invoice_date,
            currency=customer.currency,
            contract=shared_contract,
            user=user,
            customer_po_reference=po_ref,
        )

        # Cache verified trips for jobs
        verified_trips = {
            t.job_id: t
            for t in Trip.objects.filter(
                job__in=jobs,
                status__in=[TripStatus.VERIFIED, TripStatus.FINANCIALLY_CLOSED],
            ).order_by("-updated_at")
        }
        # Fallback to any trip if verified not yet found
        any_trips = {
            t.job_id: t
            for t in Trip.objects.filter(job__in=jobs).order_by("-updated_at")
        }

        # Create one line per job charge
        user_uid = getattr(user, "id", None) if user else None
        for ch in charges:
            qty = ch.quantity
            rate = ch.rate
            base_amt = round(qty * rate, 2)
            c_type = ch.charge_type if ch.charge_type in ChargeType.values else ChargeType.FREIGHT
            desc = ch.description or f"Job {ch.job.job_no} {c_type} charge"

            trip = verified_trips.get(ch.job_id) or any_trips.get(ch.job_id)

            tax_code, tax_amt = resolve_line_tax(
                company_id=company_id,
                customer=customer,
                invoice_date=invoice_date,
                amount=base_amt,
                discount_amount=Decimal("0.00"),
            )
            tax_rate = tax_code.rate_percent if tax_code else Decimal("0.0000")

            InvoiceLine.objects.create(
                invoice=invoice,
                job=ch.job,
                trip=trip,
                job_charge=ch,
                rate_card_line=ch.rate_card_line,
                charge_type=c_type,
                description=desc,
                quantity=qty,
                rate=rate,
                discount_amount=Decimal("0.00"),
                tax_code=tax_code,
                tax_rate=tax_rate,
                tax_amount=tax_amt,
                created_by_id=user_uid,
                updated_by_id=user_uid,
            )


        recalc_invoice_totals(invoice.id)
        invoice.refresh_from_db()
        return invoice


def create_monthly_invoices(
    company: Company | uuid.UUID,
    period_from: datetime.date,
    period_to: datetime.date,
    invoice_date: datetime.date | None = None,
    user: Any = None,
) -> list[Invoice]:
    """
    Generates monthly invoices for customers with billing_cycle 'monthly'.
    Finds their 'trip_closed' jobs with unbilled charges whose verified trip
    end_at is inside the period [period_from, period_to].
    Creates one invoice per customer + branch.
    """
    company_id = getattr(company, "id", company)
    if invoice_date is None:
        invoice_date = timezone.now().date()

    check_closed_financial_period(company_id, invoice_date)

    start_dt = datetime.datetime.combine(period_from, datetime.time.min, tzinfo=datetime.timezone.utc)
    end_dt = datetime.datetime.combine(period_to, datetime.time.max, tzinfo=datetime.timezone.utc)

    # Find candidate verified trips completed in the period
    candidate_trips = Trip.objects.filter(
        company_id=company_id,
        status__in=[TripStatus.VERIFIED, TripStatus.FINANCIALLY_CLOSED],
        end_at__gte=start_dt,
        end_at__lte=end_dt,
        job__status=JobStatus.TRIP_CLOSED,
        job__customer__billing_cycle="monthly",
    ).select_related("job", "job__customer", "job__branch")

    job_ids = list(candidate_trips.values_list("job_id", flat=True).distinct())
    if not job_ids:
        return []

    # Filter out jobs whose charges are already billed
    billed_charge_job_ids = set(
        InvoiceLine.objects.filter(
            job_id__in=job_ids,
            job_charge_id__isnull=False,
        )
        .exclude(invoice__status=InvoiceStatus.CANCELLED)
        .values_list("job_id", flat=True)
    )

    eligible_jobs = (
        Job.objects.filter(id__in=job_ids)
        .exclude(id__in=billed_charge_job_ids)
        .select_related("customer", "branch")
    )

    # Group by (customer_id, branch_id)
    grouped: dict[tuple[uuid.UUID, uuid.UUID], list[Job]] = {}
    for j in eligible_jobs:
        key = (j.customer_id, j.branch_id)
        grouped.setdefault(key, []).append(j)

    created_invoices = []
    for (cust_id, _), j_list in grouped.items():
        customer = j_list[0].customer
        j_ids = [j.id for j in j_list]
        inv = create_invoice_from_jobs(
            customer=customer,
            job_ids=j_ids,
            invoice_date=invoice_date,
            billing_basis=BillingBasis.JOB,
            user=user,
        )
        inv.period_from = period_from
        inv.period_to = period_to
        inv.save(update_fields=["period_from", "period_to", "updated_at"])
        inv.refresh_from_db()
        created_invoices.append(inv)

    return created_invoices


def create_rental_invoice(
    contract: Contract | uuid.UUID,
    period_from: datetime.date,
    period_to: datetime.date,
    invoice_date: datetime.date | None = None,
    branch: Branch | uuid.UUID | None = None,
    user: Any = None,
) -> Invoice:
    """
    Creates a dedicated rental invoice for a rental contract.
    Rule 3:
    - contract active and 'rental';
    - active rate card valid on period_from;
    - lines from its rental/parking rate lines;
    - per_month = whole calendar months only (period must start on 1st and end on month end),
      per_day = inclusive days;
    - branch = parameter, else the customer's owner_branch, else raise;
    - refuse overlapping non-cancelled rental invoices for the same contract.
    """
    if isinstance(contract, uuid.UUID):
        contract = Contract.objects.select_related("customer", "company").get(id=contract)

    if contract.customer.status == "pending_finance_review":
        raise BusinessRuleViolation(
            f"Cannot create invoice: Customer '{contract.customer.name}' is pending finance review."
        )

    if contract.status != "active":
        raise BusinessRuleViolation(f"Contract {contract.contract_no} is not active ({contract.status}).")

    if contract.contract_type != "rental":
        raise BusinessRuleViolation(
            f"Contract {contract.contract_no} is not a rental contract ({contract.contract_type})."
        )

    if invoice_date is None:
        invoice_date = timezone.now().date()

    check_closed_financial_period(contract.company_id, invoice_date)

    if period_to < period_from:
        raise BusinessRuleViolation("period_to cannot precede period_from.")

    # Branch resolution
    if isinstance(branch, uuid.UUID):
        branch = Branch.objects.get(id=branch)
    if not branch:
        branch = getattr(contract.customer, "owner_branch", None)
    if not branch:
        raise BusinessRuleViolation("Branch not provided and customer has no owner branch.")
    if branch.company_id != contract.company_id:
        raise BusinessRuleViolation("Branch does not belong to the contract company.")

    # Guard against overlapping rental invoices
    overlap_exists = (
        Invoice.objects.filter(
            contract=contract,
            billing_basis=BillingBasis.MONTHLY_RENTAL,
            period_from__lte=period_to,
            period_to__gte=period_from,
        )
        .exclude(status=InvoiceStatus.CANCELLED)
        .exists()
    )
    if overlap_exists:
        raise BusinessRuleViolation(
            f"Overlapping rental invoice already exists for contract {contract.contract_no} "
            f"covering period {period_from} to {period_to}."
        )

    # Active rate card valid on period_from
    rate_card = (
        RateCard.objects.filter(
            contract=contract,
            status="active",
            valid_from__lte=period_from,
        )
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=period_from))
        .order_by("-valid_from")
        .first()
    )
    if not rate_card:
        raise BusinessRuleViolation(
            f"No active rate card valid on {period_from} found for contract {contract.contract_no}."
        )

    # Rental & parking lines
    rate_lines = list(
        rate_card.lines.filter(charge_type__in=[ChargeType.RENTAL, ChargeType.PARKING])
    )
    if not rate_lines:
        raise BusinessRuleViolation(
            f"No rental or parking lines found on rate card {rate_card.id} for contract {contract.contract_no}."
        )

    with transaction.atomic():
        # Pre-validate line units before creating draft invoice
        for r_line in rate_lines:
            if r_line.unit == "per_month":
                if period_from.day != 1:
                    raise BusinessRuleViolation(
                        "Rental period for 'per_month' rate must start on the 1st of the month."
                    )
                last_day = calendar.monthrange(period_to.year, period_to.month)[1]
                if period_to.day != last_day:
                    raise BusinessRuleViolation(
                        "Rental period for 'per_month' rate must end on the last day of the month."
                    )

        # Create draft invoice
        invoice = create_blank_invoice(
            customer=contract.customer,
            branch=branch,
            billing_basis=BillingBasis.MONTHLY_RENTAL,
            invoice_date=invoice_date,
            currency=contract.customer.currency,
            contract=contract,
            period_from=period_from,
            period_to=period_to,
            user=user,
        )

    user_uid = getattr(user, "id", None) if user else None

    for r_line in rate_lines:
        if r_line.unit == "per_month":
            if period_from.day != 1:
                raise BusinessRuleViolation(
                    "Rental period for 'per_month' rate must start on the 1st of the month."
                )
            last_day = calendar.monthrange(period_to.year, period_to.month)[1]
            if period_to.day != last_day:
                raise BusinessRuleViolation(
                    "Rental period for 'per_month' rate must end on the last day of the month."
                )
            months = (period_to.year - period_from.year) * 12 + (period_to.month - period_from.month) + 1
            if months <= 0:
                raise BusinessRuleViolation("Calculated months must be positive.")
            qty = Decimal(str(months))
        elif r_line.unit == "per_day":
            days = (period_to - period_from).days + 1
            if days <= 0:
                raise BusinessRuleViolation("Calculated days must be positive.")
            qty = Decimal(str(days))
        else:
            qty = Decimal("1.00")

        rate = r_line.rate
        base_amt = round(qty * rate, 2)
        desc = f"Contract {contract.contract_no} {r_line.charge_type} ({r_line.unit})"

        tax_code, tax_amt = resolve_line_tax(
            company_id=contract.company_id,
            customer=contract.customer,
            invoice_date=invoice_date,
            amount=base_amt,
            discount_amount=Decimal("0.00"),
        )
        tax_rate = tax_code.rate_percent if tax_code else Decimal("0.0000")

        InvoiceLine.objects.create(
            invoice=invoice,
            rate_card_line=r_line,
            charge_type=r_line.charge_type,
            description=desc,
            quantity=qty,
            rate=rate,
            discount_amount=Decimal("0.00"),
            tax_code=tax_code,
            tax_rate=tax_rate,
            tax_amount=tax_amt,
            created_by_id=user_uid,
            updated_by_id=user_uid,
        )


    recalc_invoice_totals(invoice.id)
    invoice.refresh_from_db()
    return invoice


def submit_invoice(invoice_id: uuid.UUID, user: Any = None) -> Invoice:
    """
    Submits a draft invoice for approval or auto-approves if no approval rule applies.
    Rule 8:
    - at least one line;
    - closed period check on invoice_date;
    - approval engine: 'invoice' (amount = total_amount);
    - auto-approve when no rule applies -> invoice 'approved' and jobs -> 'invoiced';
    - notify 'invoice_pending_approval' when approval request is created.
    """
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")

    if invoice.status != InvoiceStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Cannot submit invoice {invoice.invoice_no}: current status is '{invoice.status}' (expected 'draft')."
        )

    check_closed_financial_period(invoice.company_id, invoice.invoice_date)

    if not invoice.lines.exists():
        raise BusinessRuleViolation("Invoice must have at least one line item before submitting.")

    recalc_invoice_totals(invoice.id)
    invoice.refresh_from_db()

    total_amount = invoice.total_amount
    rule_exists = has_applicable_rule(
        company_id=invoice.company_id,
        document_type="invoice",
        amount=total_amount,
    )

    user_uid = getattr(user, "id", None) if user else None

    if rule_exists:
        submit_for_approval(
            company_id=invoice.company_id,
            branch_id=invoice.branch_id,
            document_type="invoice",
            document_id=invoice.id,
            amount=total_amount,
            requested_by=user,
        )
        invoice.status = InvoiceStatus.PENDING_APPROVAL
        if user_uid:
            invoice.updated_by_id = user_uid
        invoice.save(update_fields=["status", "updated_by", "updated_at"])

        notify_role(
            alert_type_code="invoice_pending_approval",
            company_id=invoice.company_id,
            branch_id=invoice.branch_id,
            title="Invoice Pending Approval",
            message=f"Invoice {invoice.invoice_no} requires approval ({invoice.total_amount} {invoice.currency.code}).",
            entity_type="invoices",
            entity_id=invoice.id,
        )
    else:
        # Auto-approve
        handle_missing_approval_rule(
            company_id=invoice.company_id,
            branch_id=invoice.branch_id,
            document_type="invoice",
            document_id=invoice.id,
            amount=total_amount,
            requested_by=user,
        )
        invoice.status = InvoiceStatus.APPROVED
        if user_uid:
            invoice.updated_by_id = user_uid
        invoice.save(update_fields=["status", "updated_by", "updated_at"])

        job_ids = list(
            invoice.lines.filter(job_id__isnull=False)
            .values_list("job_id", flat=True)
            .distinct()
        )
        if job_ids:
            mark_jobs_invoiced(job_ids, user=user)

        from core.events import publish

        inv_id = invoice.id
        transaction.on_commit(lambda: publish("invoice_approved", invoice_id=inv_id))

    invoice.refresh_from_db()
    return invoice


def cancel_invoice(invoice_id: uuid.UUID, user: Any = None) -> Invoice:
    """
    Cancels an invoice in draft or pending_approval status.
    Rule 8: only draft/pending_approval; close a pending approval as rejected;
    its charges become billable again.
    """
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")

    if invoice.status not in [InvoiceStatus.DRAFT, InvoiceStatus.PENDING_APPROVAL]:
        raise BusinessRuleViolation(
            f"Cannot cancel invoice {invoice.invoice_no}: status is '{invoice.status}' "
            "(only draft or pending_approval can be cancelled)."
        )

    if invoice.status == InvoiceStatus.PENDING_APPROVAL:
        pending_req = ApprovalRequest.objects.filter(
            company_id=invoice.company_id,
            document_type="invoice",
            document_id=invoice.id,
            status="pending",
        ).first()
        if pending_req:
            pending_req.status = "rejected"
            pending_req.decision_notes = "Cancelled by user"
            pending_req.decided_at = timezone.now()
            pending_req.save(update_fields=["status", "decision_notes", "decided_at", "updated_at"])

    user_uid = getattr(user, "id", None) if user else None
    invoice.status = InvoiceStatus.CANCELLED
    if user_uid:
        invoice.updated_by_id = user_uid
    invoice.save(update_fields=["status", "updated_by", "updated_at"])
    invoice.refresh_from_db()
    return invoice


def mark_invoice_posted(invoice_id: uuid.UUID, user: Any = None) -> Invoice:
    """Internal hook for Finance module (Stage 8) when accounting posting is created."""
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")
    if invoice.status != InvoiceStatus.APPROVED:
        raise BusinessRuleViolation(f"Only approved invoices can be marked posted (current: '{invoice.status}').")

    # Freeze line tax rate on posting so history shows exactly what was charged
    for line in invoice.lines.all():
        if line.tax_rate is None:
            line.tax_rate = line.effective_tax_rate
            line.save(update_fields=["tax_rate"])

    invoice.status = InvoiceStatus.POSTED
    user_uid = getattr(user, "id", None) if user else None
    if user_uid:
        invoice.updated_by_id = user_uid
    invoice.save(update_fields=["status", "updated_by", "updated_at"])
    invoice.refresh_from_db()
    return invoice

