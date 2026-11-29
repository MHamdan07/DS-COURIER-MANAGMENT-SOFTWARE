from decimal import Decimal
import logging
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.models import Company, FinancialPeriod
from apps.platform.services.number_sequence_service import get_next_number
from apps.finance.models import (
    FinancialPosting,
    FinancialPostingLine,
    FinancialPostingSourceType,
    FinancialPostingStatus,
    PostingRule,
)

logger = logging.getLogger(__name__)


def generate_posting(source_type: str, source_id: uuid.UUID) -> FinancialPosting | None:
    """
    Generates a balanced financial journal entry for a business transaction.
    If an existing non-failed posting exists, returns it without re-processing.
    If an existing failed posting exists, it is rebuilt in place (same ID & posting_no).
    If any error occurs (missing rule, missing/closed period, unbalanced entries),
    a 'failed' posting is recorded with error_message and zero lines, never raised.
    """
    existing = FinancialPosting.objects.filter(source_type=source_type, source_id=source_id).first()
    if existing and existing.status != FinancialPostingStatus.FAILED:
        return existing

    company_id = None
    posting_date = timezone.now().date()
    currency_id = None
    period_id = None
    error_msg = None
    staged_lines: list[dict[str, Any]] = []

    try:
        if source_type == FinancialPostingSourceType.INVOICE:
            from apps.billing.models import Invoice
            inv = Invoice.objects.filter(id=source_id).select_related("company", "currency").prefetch_related("lines").first()
            if not inv:
                raise BusinessRuleViolation(f"Invoice {source_id} not found.")

            company_id = inv.company_id
            posting_date = inv.invoice_date
            currency_id = inv.currency_id

            for line in inv.lines.all():
                rev_amt = line.amount - line.discount_amount
                if rev_amt > Decimal("0.00"):
                    rule = PostingRule.objects.filter(
                        company_id=company_id,
                        event_type="invoice_revenue",
                        status="active",
                        charge_type=line.charge_type,
                    ).first()
                    if not rule:
                        rule = PostingRule.objects.filter(
                            company_id=company_id,
                            event_type="invoice_revenue",
                            status="active",
                            charge_type__isnull=True,
                        ).first()
                    if not rule:
                        raise BusinessRuleViolation(f"No active posting rule for invoice_revenue (charge_type: {line.charge_type})")

                    staged_lines.append({
                        "gl_account_id": rule.debit_gl_account_id,
                        "customer_id": inv.customer_id,
                        "debit": rev_amt,
                        "credit": Decimal("0.00"),
                        "description": f"Invoice AR: {inv.invoice_no}",
                    })
                    staged_lines.append({
                        "gl_account_id": rule.credit_gl_account_id,
                        "debit": Decimal("0.00"),
                        "credit": rev_amt,
                        "description": f"Invoice Revenue: {line.description or inv.invoice_no}",
                    })

                if line.tax_amount > Decimal("0.00"):
                    tax_rule = PostingRule.objects.filter(
                        company_id=company_id,
                        event_type="invoice_tax",
                        status="active",
                        charge_type__isnull=True,
                    ).first()
                    if not tax_rule:
                        raise BusinessRuleViolation("No active posting rule for invoice_tax")

                    staged_lines.append({
                        "gl_account_id": tax_rule.debit_gl_account_id,
                        "customer_id": inv.customer_id,
                        "debit": line.tax_amount,
                        "credit": Decimal("0.00"),
                        "description": f"Invoice Tax AR: {inv.invoice_no}",
                    })
                    staged_lines.append({
                        "gl_account_id": tax_rule.credit_gl_account_id,
                        "debit": Decimal("0.00"),
                        "credit": line.tax_amount,
                        "description": f"Invoice Sales Tax: {inv.invoice_no}",
                    })

        elif source_type == FinancialPostingSourceType.CREDIT_NOTE:
            from apps.billing.models import CreditDebitNote, NoteType
            note = CreditDebitNote.objects.filter(id=source_id, note_type=NoteType.CREDIT).select_related("invoice", "company").first()
            if not note:
                raise BusinessRuleViolation(f"Credit note {source_id} not found.")

            company_id = note.company_id
            posting_date = timezone.now().date()
            currency_id = note.invoice.currency_id

            if note.amount > Decimal("0.00"):
                rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="credit_note_revenue",
                    status="active",
                    charge_type__isnull=True,
                ).first()
                if not rule:
                    raise BusinessRuleViolation("No active posting rule for credit_note_revenue")

                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "debit": note.amount,
                    "credit": Decimal("0.00"),
                    "description": f"Credit Note: {note.note_no}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "customer_id": note.invoice.customer_id,
                    "debit": Decimal("0.00"),
                    "credit": note.amount,
                    "description": f"Credit Note AR: {note.note_no}",
                })

            if note.tax_amount > Decimal("0.00"):
                tax_rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="credit_note_tax",
                    status="active",
                    charge_type__isnull=True,
                ).first()
                if not tax_rule:
                    raise BusinessRuleViolation("No active posting rule for credit_note_tax")

                staged_lines.append({
                    "gl_account_id": tax_rule.debit_gl_account_id,
                    "debit": note.tax_amount,
                    "credit": Decimal("0.00"),
                    "description": f"Credit Note Tax: {note.note_no}",
                })
                staged_lines.append({
                    "gl_account_id": tax_rule.credit_gl_account_id,
                    "customer_id": note.invoice.customer_id,
                    "debit": Decimal("0.00"),
                    "credit": note.tax_amount,
                    "description": f"Credit Note Tax AR: {note.note_no}",
                })

        elif source_type == FinancialPostingSourceType.DEBIT_NOTE:
            from apps.billing.models import CreditDebitNote, NoteType
            note = CreditDebitNote.objects.filter(id=source_id, note_type=NoteType.DEBIT).select_related("invoice", "company").first()
            if not note:
                raise BusinessRuleViolation(f"Debit note {source_id} not found.")

            company_id = note.company_id
            posting_date = timezone.now().date()
            currency_id = note.invoice.currency_id

            if note.amount > Decimal("0.00"):
                rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="debit_note_revenue",
                    status="active",
                    charge_type__isnull=True,
                ).first()
                if not rule:
                    raise BusinessRuleViolation("No active posting rule for debit_note_revenue")

                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "customer_id": note.invoice.customer_id,
                    "debit": note.amount,
                    "credit": Decimal("0.00"),
                    "description": f"Debit Note AR: {note.note_no}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "debit": Decimal("0.00"),
                    "credit": note.amount,
                    "description": f"Debit Note: {note.note_no}",
                })

            if note.tax_amount > Decimal("0.00"):
                tax_rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="debit_note_tax",
                    status="active",
                    charge_type__isnull=True,
                ).first()
                if not tax_rule:
                    raise BusinessRuleViolation("No active posting rule for debit_note_tax")

                staged_lines.append({
                    "gl_account_id": tax_rule.debit_gl_account_id,
                    "customer_id": note.invoice.customer_id,
                    "debit": note.tax_amount,
                    "credit": Decimal("0.00"),
                    "description": f"Debit Note Tax AR: {note.note_no}",
                })
                staged_lines.append({
                    "gl_account_id": tax_rule.credit_gl_account_id,
                    "debit": Decimal("0.00"),
                    "credit": note.tax_amount,
                    "description": f"Debit Note Tax: {note.note_no}",
                })

        elif source_type == FinancialPostingSourceType.EXPENSE:
            from apps.costs.models import Expense
            exp = Expense.objects.filter(id=source_id).select_related("company").first()
            if not exp:
                raise BusinessRuleViolation(f"Expense {source_id} not found.")

            company_id = exp.company_id
            posting_date = exp.expense_date
            currency_id = exp.company.base_currency_id

            rule = None
            if exp.expense_category_id:
                rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="expense",
                    status="active",
                    expense_category_id=exp.expense_category_id,
                ).first()
            if not rule:
                rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="expense",
                    status="active",
                    expense_category_id__isnull=True,
                ).first()
            if not rule:
                raise BusinessRuleViolation(f"No active posting rule for expense (category: {exp.expense_category_id})")

            staged_lines.append({
                "gl_account_id": rule.debit_gl_account_id,
                "cost_centre_id": exp.cost_centre_id,
                "vehicle_id": exp.vehicle_id,
                "debit": exp.amount,
                "credit": Decimal("0.00"),
                "description": f"Expense: {exp.expense_no}",
            })
            staged_lines.append({
                "gl_account_id": rule.credit_gl_account_id,
                "vendor_id": exp.vendor_id,
                "debit": Decimal("0.00"),
                "credit": exp.amount,
                "description": f"Expense Payable: {exp.expense_no}",
            })

        elif source_type == FinancialPostingSourceType.FUEL:
            from apps.costs.models import FuelTransaction
            fuel = FuelTransaction.objects.filter(id=source_id).select_related("company").first()
            if not fuel:
                raise BusinessRuleViolation(f"Fuel transaction {source_id} not found.")

            company_id = fuel.company_id
            posting_date = fuel.transacted_at.date()
            currency_id = fuel.company.base_currency_id

            rule = PostingRule.objects.filter(
                company_id=company_id,
                event_type="fuel",
                status="active",
                charge_type__isnull=True,
                expense_category_id__isnull=True,
            ).first()
            if not rule:
                raise BusinessRuleViolation("No active posting rule for fuel")

            staged_lines.append({
                "gl_account_id": rule.debit_gl_account_id,
                "vehicle_id": fuel.vehicle_id,
                "debit": fuel.total_cost,
                "credit": Decimal("0.00"),
                "description": f"Fuel fill: {fuel.fuel_no}",
            })
            staged_lines.append({
                "gl_account_id": rule.credit_gl_account_id,
                "vendor_id": fuel.vendor_id,
                "debit": Decimal("0.00"),
                "credit": fuel.total_cost,
                "description": f"Fuel payable: {fuel.fuel_no}",
            })

        elif source_type == FinancialPostingSourceType.DRIVER_ADVANCE:
            from apps.costs.models import DriverAdvance
            adv = DriverAdvance.objects.filter(id=source_id).select_related("company").first()
            if not adv:
                raise BusinessRuleViolation(f"Driver advance {source_id} not found.")

            company_id = adv.company_id
            posting_date = adv.issued_at.date()
            currency_id = adv.company.base_currency_id

            rule = PostingRule.objects.filter(
                company_id=company_id,
                event_type="driver_advance",
                status="active",
                charge_type__isnull=True,
                expense_category_id__isnull=True,
            ).first()
            if not rule:
                raise BusinessRuleViolation("No active posting rule for driver_advance")

            staged_lines.append({
                "gl_account_id": rule.debit_gl_account_id,
                "debit": adv.amount,
                "credit": Decimal("0.00"),
                "description": f"Driver Advance: {adv.advance_no}",
            })
            staged_lines.append({
                "gl_account_id": rule.credit_gl_account_id,
                "debit": Decimal("0.00"),
                "credit": adv.amount,
                "description": f"Cash Disbursed Advance: {adv.advance_no}",
            })

        elif source_type == FinancialPostingSourceType.INCENTIVE:
            from apps.costs.models import Incentive
            inc = Incentive.objects.filter(id=source_id).select_related("company", "trip").first()
            if not inc:
                raise BusinessRuleViolation(f"Incentive {source_id} not found.")

            company_id = inc.company_id
            posting_date = inc.incentive_date
            currency_id = inc.company.base_currency_id
            vehicle_id = inc.trip.vehicle_id if inc.trip else None

            rule = PostingRule.objects.filter(
                company_id=company_id,
                event_type="incentive",
                status="active",
                charge_type__isnull=True,
                expense_category_id__isnull=True,
            ).first()
            if not rule:
                raise BusinessRuleViolation("No active posting rule for incentive")

            staged_lines.append({
                "gl_account_id": rule.debit_gl_account_id,
                "vehicle_id": vehicle_id,
                "debit": inc.amount,
                "credit": Decimal("0.00"),
                "description": f"Driver Incentive: {inc.incentive_type}",
            })
            staged_lines.append({
                "gl_account_id": rule.credit_gl_account_id,
                "debit": Decimal("0.00"),
                "credit": inc.amount,
                "description": f"Incentive Payable: {inc.incentive_type}",
            })

        elif source_type == FinancialPostingSourceType.MAINTENANCE_JOB:
            from apps.maintenance.models import MaintenanceJob
            job = MaintenanceJob.objects.filter(id=source_id).select_related("company").prefetch_related("external_services").first()
            if not job:
                raise BusinessRuleViolation(f"Maintenance job {source_id} not found.")

            company_id = job.company_id
            posting_date = job.end_at.date() if job.end_at else timezone.now().date()
            currency_id = job.company.base_currency_id

            ext_services = [s for s in job.external_services.all() if s.amount > Decimal("0.00")]
            if not ext_services:
                return None  # No external services -> no posting at all

            for ext in ext_services:
                rule = PostingRule.objects.filter(
                    company_id=company_id,
                    event_type="maintenance_external",
                    status="active",
                    charge_type__isnull=True,
                    expense_category_id__isnull=True,
                ).first()
                if not rule:
                    raise BusinessRuleViolation("No active posting rule for maintenance_external")

                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "vehicle_id": job.vehicle_id,
                    "debit": ext.amount,
                    "credit": Decimal("0.00"),
                    "description": f"Maintenance External: {job.job_card_no}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "vendor_id": ext.vendor_id,
                    "debit": Decimal("0.00"),
                    "credit": ext.amount,
                    "description": f"Maintenance AP: {ext.vendor_invoice_ref or job.job_card_no}",
                })

        elif source_type == FinancialPostingSourceType.STOCK_MOVEMENT:
            from apps.maintenance.models import StockMovement, StockMovementType
            sm = StockMovement.objects.filter(id=source_id).select_related("company", "purchase_request", "maintenance_job").first()
            if not sm:
                raise BusinessRuleViolation(f"Stock movement {source_id} not found.")

            company_id = sm.company_id
            posting_date = sm.moved_at.date()
            currency_id = sm.company.base_currency_id

            if sm.total_cost <= Decimal("0.00"):
                return None

            event_type = f"stock_{sm.movement_type}"
            rule = PostingRule.objects.filter(
                company_id=company_id,
                event_type=event_type,
                status="active",
            ).first()
            if not rule:
                raise BusinessRuleViolation(f"No active posting rule for {event_type}")

            if sm.movement_type == StockMovementType.RECEIPT:
                vendor_id = sm.purchase_request.vendor_id if sm.purchase_request else None
                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "vehicle_id": sm.vehicle_id,
                    "debit": sm.total_cost,
                    "credit": Decimal("0.00"),
                    "description": f"Stock Receipt: {sm.movement_no}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "vendor_id": vendor_id,
                    "debit": Decimal("0.00"),
                    "credit": sm.total_cost,
                    "description": f"Stock Receipt Clearing: {sm.movement_no}",
                })
            elif sm.movement_type == StockMovementType.ISSUE:
                job_desc = f" ({sm.maintenance_job.job_card_no})" if sm.maintenance_job else ""
                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "vehicle_id": sm.vehicle_id,
                    "debit": sm.total_cost,
                    "credit": Decimal("0.00"),
                    "description": f"Parts Issued: {sm.movement_no}{job_desc}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "debit": Decimal("0.00"),
                    "credit": sm.total_cost,
                    "description": f"Inventory Out: {sm.movement_no}{job_desc}",
                })
            elif sm.movement_type == StockMovementType.RETURN:
                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "debit": sm.total_cost,
                    "credit": Decimal("0.00"),
                    "description": f"Inventory Return In: {sm.movement_no}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "vehicle_id": sm.vehicle_id,
                    "debit": Decimal("0.00"),
                    "credit": sm.total_cost,
                    "description": f"Parts Returned: {sm.movement_no}",
                })
            elif sm.movement_type == StockMovementType.ADJUSTMENT:
                if sm.quantity < Decimal("0.00"):
                    # Negative adjustment swaps debit and credit
                    staged_lines.append({
                        "gl_account_id": rule.credit_gl_account_id,
                        "debit": sm.total_cost,
                        "credit": Decimal("0.00"),
                        "description": f"Inventory Adj (Loss): {sm.movement_no}",
                    })
                    staged_lines.append({
                        "gl_account_id": rule.debit_gl_account_id,
                        "debit": Decimal("0.00"),
                        "credit": sm.total_cost,
                        "description": f"Inventory Reduction: {sm.movement_no}",
                    })
                else:
                    staged_lines.append({
                        "gl_account_id": rule.debit_gl_account_id,
                        "debit": sm.total_cost,
                        "credit": Decimal("0.00"),
                        "description": f"Inventory Increase: {sm.movement_no}",
                    })
                    staged_lines.append({
                        "gl_account_id": rule.credit_gl_account_id,
                        "debit": Decimal("0.00"),
                        "credit": sm.total_cost,
                        "description": f"Inventory Adj (Gain): {sm.movement_no}",
                    })
            elif sm.movement_type == StockMovementType.SCRAP:
                staged_lines.append({
                    "gl_account_id": rule.debit_gl_account_id,
                    "debit": sm.total_cost,
                    "credit": Decimal("0.00"),
                    "description": f"Stock Scrapped: {sm.movement_no}",
                })
                staged_lines.append({
                    "gl_account_id": rule.credit_gl_account_id,
                    "debit": Decimal("0.00"),
                    "credit": sm.total_cost,
                    "description": f"Inventory Out (Scrap): {sm.movement_no}",
                })

        elif source_type == FinancialPostingSourceType.DEPRECIATION_ENTRY:
            from apps.maintenance.models import AssetType, DepreciationEntry
            dep = DepreciationEntry.objects.filter(id=source_id).select_related("vehicle_asset_book__vehicle__company", "financial_period").first()
            if not dep or dep.asset_type != AssetType.VEHICLE or dep.amount <= Decimal("0.00"):
                return None

            vehicle = dep.vehicle_asset_book.vehicle
            company_id = vehicle.company_id
            posting_date = dep.financial_period.end_date
            currency_id = vehicle.company.base_currency_id

            rule = PostingRule.objects.filter(
                company_id=company_id,
                event_type="depreciation",
                status="active",
            ).first()
            if not rule:
                raise BusinessRuleViolation("No active posting rule for depreciation")

            staged_lines.append({
                "gl_account_id": rule.debit_gl_account_id,
                "vehicle_id": vehicle.id,
                "debit": dep.amount,
                "credit": Decimal("0.00"),
                "description": f"Depreciation: {vehicle.unit_no}",
            })
            staged_lines.append({
                "gl_account_id": rule.credit_gl_account_id,
                "vehicle_id": vehicle.id,
                "debit": Decimal("0.00"),
                "credit": dep.amount,
                "description": f"Accum Depreciation: {vehicle.unit_no}",
            })
        else:
            raise BusinessRuleViolation(f"Unsupported source_type: {source_type}")

    except Exception as exc:
        error_msg = str(exc)

    # Filter out zero-amount lines
    staged_lines = [l for l in staged_lines if l["debit"] > Decimal("0.00") or l["credit"] > Decimal("0.00")]
    if not staged_lines and error_msg is None:
        return None

    # Resolve company & base currency if missing
    if not company_id:
        if existing:
            company_id = existing.company_id
        else:
            comp = Company.objects.first()
            company_id = comp.id if comp else None

    if company_id and not currency_id:
        comp = Company.objects.filter(id=company_id).first()
        currency_id = comp.base_currency_id if comp else None

    # Validate financial period
    if error_msg is None:
        period = FinancialPeriod.objects.filter(
            company_id=company_id,
            start_date__lte=posting_date,
            end_date__gte=posting_date,
        ).first()

        if not period:
            error_msg = f"No financial period found covering posting date {posting_date}"
        elif period.status == "closed":
            error_msg = f"Financial period covering posting date {posting_date} is closed"
            period_id = period.id
        else:
            period_id = period.id

    # Validate total debit == credit
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    if error_msg is None:
        total_debit = sum((l["debit"] for l in staged_lines), Decimal("0.00"))
        total_credit = sum((l["credit"] for l in staged_lines), Decimal("0.00"))
        if total_debit != total_credit:
            error_msg = f"Unbalanced journal entry: total debits {total_debit} <> total credits {total_credit}"
        elif total_debit <= Decimal("0.00"):
            error_msg = "Journal entry has zero total debit/credit"

    # Persist posting
    with transaction.atomic():
        if error_msg is not None:
            # Record failed posting
            if existing:
                existing.posting_date = posting_date
                existing.financial_period_id = period_id
                existing.currency_id = currency_id
                existing.total_debit = Decimal("0.00")
                existing.total_credit = Decimal("0.00")
                existing.status = FinancialPostingStatus.FAILED
                existing.error_message = error_msg
                existing.save(update_fields=[
                    "posting_date",
                    "financial_period_id",
                    "currency_id",
                    "total_debit",
                    "total_credit",
                    "status",
                    "error_message",
                    "updated_at",
                ])
                existing.lines.all().delete()
                notify_finance_posting_failure(existing)
                return existing
            else:
                posting_no = ""
                try:
                    posting_no = get_next_number(company_id, None, "posting", date=posting_date)
                except Exception:
                    posting_no = f"JV-FAIL-{uuid.uuid4().hex[:8].upper()}"

                posting = FinancialPosting.objects.create(
                    company_id=company_id,
                    posting_no=posting_no,
                    source_type=source_type,
                    source_id=source_id,
                    financial_period_id=period_id,
                    posting_date=posting_date,
                    currency_id=currency_id,
                    total_debit=Decimal("0.00"),
                    total_credit=Decimal("0.00"),
                    status=FinancialPostingStatus.FAILED,
                    error_message=error_msg,
                )
                notify_finance_posting_failure(posting)
                return posting
        else:
            # Record pending posting with lines
            if existing:
                existing.posting_date = posting_date
                existing.financial_period_id = period_id
                existing.currency_id = currency_id
                existing.total_debit = total_debit
                existing.total_credit = total_credit
                existing.status = FinancialPostingStatus.PENDING
                existing.error_message = None
                existing.save(update_fields=[
                    "posting_date",
                    "financial_period_id",
                    "currency_id",
                    "total_debit",
                    "total_credit",
                    "status",
                    "error_message",
                    "updated_at",
                ])
                existing.lines.all().delete()
                posting = existing
            else:
                posting_no = get_next_number(company_id, None, "posting", date=posting_date)
                posting = FinancialPosting.objects.create(
                    company_id=company_id,
                    posting_no=posting_no,
                    source_type=source_type,
                    source_id=source_id,
                    financial_period_id=period_id,
                    posting_date=posting_date,
                    currency_id=currency_id,
                    total_debit=total_debit,
                    total_credit=total_credit,
                    status=FinancialPostingStatus.PENDING,
                    error_message=None,
                )

            lines_to_create = [
                FinancialPostingLine(
                    financial_posting=posting,
                    gl_account_id=l["gl_account_id"],
                    cost_centre_id=l.get("cost_centre_id"),
                    vehicle_id=l.get("vehicle_id"),
                    customer_id=l.get("customer_id"),
                    vendor_id=l.get("vendor_id"),
                    debit=l["debit"],
                    credit=l["credit"],
                    description=l.get("description"),
                )
                for l in staged_lines
            ]
            FinancialPostingLine.objects.bulk_create(lines_to_create)

            # Post-hook for billing: mark invoice or note posted
            if source_type == FinancialPostingSourceType.INVOICE:
                try:
                    from apps.billing.services import mark_invoice_posted
                    mark_invoice_posted(source_id)
                except Exception as exc:
                    logger.warning("Could not mark invoice %s as posted: %s", source_id, exc)
            elif source_type in (FinancialPostingSourceType.CREDIT_NOTE, FinancialPostingSourceType.DEBIT_NOTE):
                try:
                    from apps.billing.services import mark_note_posted
                    mark_note_posted(source_id)
                except Exception as exc:
                    logger.warning("Could not mark note %s as posted: %s", source_id, exc)

            return posting


def notify_finance_posting_failure(posting: FinancialPosting) -> None:
    """
    Creates system notifications for users holding finance:post permission
    when an automated GL posting fails. Throttles duplicate unread notifications.
    """
    try:
        from apps.platform.models import Notification, RolePermission, User, UserRoleAssignment
        now = timezone.now().date()
        post_roles = RolePermission.objects.filter(
            permission__code="finance:post"
        ).values_list("role_id", flat=True)

        user_ids = set(
            UserRoleAssignment.objects.filter(
                role_id__in=post_roles,
                valid_from__lte=now,
            ).filter(
                Q(valid_to__isnull=True) | Q(valid_to__gte=now)
            ).values_list("user_id", flat=True)
        )
        super_admin_users = UserRoleAssignment.objects.filter(
            role__code="super_admin",
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        ).values_list("user_id", flat=True)
        user_ids.update(super_admin_users)

        active_users = User.objects.filter(id__in=user_ids, status="active")
        source_label = str(posting.source_type).replace("_", " ").title()
        title = "Financial Posting Failed"
        msg = f"Accounting entry failed for {source_label}: {posting.error_message or 'No active posting rule'}"

        for u in active_users:
            if not Notification.objects.filter(
                user=u,
                entity_type=posting.source_type,
                entity_id=posting.source_id,
                read_at__isnull=True,
            ).exists():
                Notification.objects.create(
                    user=u,
                    title=title,
                    message=msg,
                    entity_type=posting.source_type,
                    entity_id=posting.source_id,
                    channel="web",
                )
    except Exception as exc:
        logger.error("notify_finance_posting_failure failed for posting %s: %s", posting.id, exc)


def record_posting_failure(
    company_id: uuid.UUID,
    source_type: str,
    source_id: uuid.UUID,
    error: str,
) -> None:
    """
    Safely records a posting failure. Never raises an exception.
    """
    try:
        with transaction.atomic():
            existing = FinancialPosting.objects.filter(source_type=source_type, source_id=source_id).first()
            if existing:
                existing.status = FinancialPostingStatus.FAILED
                existing.error_message = error
                existing.save(update_fields=["status", "error_message", "updated_at"])
                notify_finance_posting_failure(existing)
            else:
                comp = Company.objects.filter(id=company_id).first()
                currency_id = comp.base_currency_id if comp else None
                try:
                    posting_no = get_next_number(company_id, None, "posting")
                except Exception:
                    posting_no = f"JV-FAIL-{uuid.uuid4().hex[:8].upper()}"

                posting = FinancialPosting.objects.create(
                    company_id=company_id,
                    posting_no=posting_no,
                    source_type=source_type,
                    source_id=source_id,
                    posting_date=timezone.now().date(),
                    currency_id=currency_id,
                    total_debit=Decimal("0.00"),
                    total_credit=Decimal("0.00"),
                    status=FinancialPostingStatus.FAILED,
                    error_message=error,
                )
                notify_finance_posting_failure(posting)
    except Exception as exc:
        logger.error("record_posting_failure failed for %s %s: %s", source_type, source_id, exc)


def retry_posting(posting: FinancialPosting, user: Any = None) -> FinancialPosting:
    """
    Retries a failed posting. Only postings with status 'failed' can be retried.
    Rebuilds the posting in place. Requires 'finance:post'.
    """
    if user and not can(user, "finance:post"):
        raise PermissionDeniedError("Permission finance:post required to retry postings.")

    if posting.status != FinancialPostingStatus.FAILED:
        raise BusinessRuleViolation(f"Only failed postings can be retried (current status: '{posting.status}').")

    result = generate_posting(posting.source_type, posting.source_id)
    if not result:
        raise BusinessRuleViolation(f"Retry yielded no posting for {posting.source_type}:{posting.source_id}")
    return result
