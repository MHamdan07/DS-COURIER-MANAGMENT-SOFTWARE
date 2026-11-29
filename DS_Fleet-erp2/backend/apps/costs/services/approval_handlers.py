import logging
from apps.platform.models import ApprovalRequest
from apps.costs.models import FuelTransaction, FuelStatus, Expense, ExpenseStatus, Incentive, IncentiveStatus
from apps.costs.services.closed_period_guard import check_closed_financial_period

logger = logging.getLogger(__name__)


def handle_fuel_approval_decision(req_or_doc, *args, **kwargs):
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        doc_id = getattr(req_or_doc, "id", req_or_doc)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    fuel = FuelTransaction.objects.filter(id=doc_id).first()
    if not fuel:
        logger.warning(f"Fuel approval handler references non-existent fuel transaction {doc_id}")
        return

    if status == "approved":
        check_closed_financial_period(fuel.company_id, fuel.transacted_at.date())
        fuel.status = FuelStatus.APPROVED
        fuel.save(update_fields=["status", "updated_at"])
        logger.info(f"Fuel transaction {fuel.fuel_no} approved by {actor}")

        from django.db import transaction
        from core.events import publish

        f_id = fuel.id
        transaction.on_commit(lambda: publish("fuel_approved", fuel_id=f_id))
    elif status == "rejected":
        fuel.status = FuelStatus.REJECTED
        fuel.save(update_fields=["status", "updated_at"])
        logger.info(f"Fuel transaction {fuel.fuel_no} rejected by {actor}")


def handle_expense_approval_decision(req_or_doc, *args, **kwargs):
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        doc_id = getattr(req_or_doc, "id", req_or_doc)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    expense = Expense.objects.filter(id=doc_id).first()
    if not expense:
        logger.warning(f"Expense approval handler references non-existent expense {doc_id}")
        return

    if status == "approved":
        check_closed_financial_period(expense.company_id, expense.expense_date)
        expense.status = ExpenseStatus.APPROVED
        expense.save(update_fields=["status", "updated_at"])
        if expense.driver_advance_id:
            from apps.costs.services.advance_service import refresh_advance_settlement
            refresh_advance_settlement(expense.driver_advance_id)
        logger.info(f"Expense {expense.expense_no} approved by {actor}")

        from django.db import transaction
        from core.events import publish

        e_id = expense.id
        transaction.on_commit(lambda: publish("expense_approved", expense_id=e_id))
    elif status == "rejected":
        expense.status = ExpenseStatus.REJECTED
        expense.save(update_fields=["status", "updated_at"])
        logger.info(f"Expense {expense.expense_no} rejected by {actor}")


def handle_incentive_approval_decision(req_or_doc, *args, **kwargs):
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        doc_id = getattr(req_or_doc, "id", req_or_doc)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    incentive = Incentive.objects.filter(id=doc_id).first()
    if not incentive:
        logger.warning(f"Incentive approval handler references non-existent incentive {doc_id}")
        return

    if status == "approved":
        check_closed_financial_period(incentive.company_id, incentive.incentive_date)
        incentive.status = IncentiveStatus.APPROVED
        incentive.save(update_fields=["status", "updated_at"])
        logger.info(f"Incentive {incentive.id} approved by {actor}")

        from django.db import transaction
        from core.events import publish

        i_id = incentive.id
        transaction.on_commit(lambda: publish("incentive_approved", incentive_id=i_id))
    elif status == "rejected":
        incentive.status = IncentiveStatus.REJECTED
        incentive.save(update_fields=["status", "updated_at"])
        logger.info(f"Incentive {incentive.id} rejected by {actor}")
