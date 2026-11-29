import logging
from apps.platform.models import ApprovalRequest
from apps.maintenance.models import (
    MaintenanceJob,
    MaintenanceJobStatus,
    PurchaseRequest,
    PurchaseRequestStatus,
    Requisition,
    RequisitionStatus,
)

logger = logging.getLogger(__name__)


def handle_maintenance_approval_decision(req_or_doc, *args, **kwargs):
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        doc_id = getattr(req_or_doc, "id", req_or_doc)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    job = MaintenanceJob.objects.filter(id=doc_id).first()
    if not job:
        logger.warning(f"Maintenance approval handler references non-existent Job {doc_id}")
        return

    if status == "approved":
        job.status = MaintenanceJobStatus.APPROVED
        job.save(update_fields=["status", "updated_at"])
        logger.info(f"Maintenance job {job.job_card_no} approved by {actor}")
    elif status == "rejected":
        job.status = MaintenanceJobStatus.REJECTED
        job.save(update_fields=["status", "updated_at"])
        logger.info(f"Maintenance job {job.job_card_no} rejected by {actor}")


def handle_requisition_approval_decision(req_or_doc, *args, **kwargs):
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        doc_id = getattr(req_or_doc, "id", req_or_doc)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    req = Requisition.objects.filter(id=doc_id).first()
    if not req:
        logger.warning(f"Requisition approval handler references non-existent Requisition {doc_id}")
        return

    if status == "approved":
        req.status = RequisitionStatus.APPROVED
        req.save(update_fields=["status", "updated_at"])
        logger.info(f"Requisition {req.requisition_no} approved by {actor}")
    elif status == "rejected":
        req.status = RequisitionStatus.REJECTED
        req.save(update_fields=["status", "updated_at"])
        logger.info(f"Requisition {req.requisition_no} rejected by {actor}")


def handle_purchase_approval_decision(req_or_doc, *args, **kwargs):
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        doc_id = getattr(req_or_doc, "id", req_or_doc)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    pr = PurchaseRequest.objects.filter(id=doc_id).first()
    if not pr:
        logger.warning(f"Purchase request approval handler references non-existent PR {doc_id}")
        return

    if status == "approved":
        pr.status = PurchaseRequestStatus.APPROVED
        pr.save(update_fields=["status", "updated_at"])
        logger.info(f"Purchase request {pr.pr_no} approved by {actor}")
    elif status == "rejected":
        pr.status = PurchaseRequestStatus.REJECTED
        pr.save(update_fields=["status", "updated_at"])
        logger.info(f"Purchase request {pr.pr_no} rejected by {actor}")
