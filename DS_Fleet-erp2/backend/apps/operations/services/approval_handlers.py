import logging
from django.utils import timezone
from apps.platform.models import ApprovalRequest
from apps.platform.services.notification_service import notify_role
from apps.operations.models import Dispatch, DispatchStatus, Job, JobStatus, RRR, RRRStatus
from .utils import get_user_uuid

logger = logging.getLogger(__name__)


def handle_rrr_approval_decision(req_or_doc, *args, **kwargs):
    """
    Hook called after an RRR approval request reaches a terminal status ('approved' or 'rejected').
    Supports (req: ApprovalRequest, actor) or (rrr: RRR, status: str, actor).
    """
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        rrr_obj = req_or_doc
        doc_id = getattr(rrr_obj, "id", rrr_obj)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    rrr = RRR.objects.filter(id=doc_id).first()
    if not rrr:
        logger.warning(f"Approval handler references non-existent RRR {doc_id}")
        return

    if status == "approved":
        rrr.status = RRRStatus.APPROVED
        rrr.save(update_fields=["status", "updated_at"])

        # Generate jobs for this RRR
        from apps.operations.services.job_service import create_jobs_for_rrr

        create_jobs_for_rrr(rrr_id=rrr.id, user=actor)

        rrr.status = RRRStatus.JOB_CREATED
        rrr.save(update_fields=["status", "updated_at"])
        logger.info(f"RRR {rrr.rrr_no} approved and jobs created by approver {actor}")

    elif status == "rejected":
        rrr.status = RRRStatus.DRAFT
        rrr.save(update_fields=["status", "updated_at"])
        logger.info(f"RRR {rrr.rrr_no} rejected and returned to draft by {actor}")


def handle_job_approval_decision(req_or_doc, *args, **kwargs):
    """
    Hook called after a Job approval request reaches a terminal status ('approved' or 'rejected').
    Supports (req: ApprovalRequest, actor) or (job: Job, status: str, actor).
    """
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        job_obj = req_or_doc
        doc_id = getattr(job_obj, "id", job_obj)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    job = Job.objects.filter(id=doc_id).first()
    if not job:
        logger.warning(f"Approval handler references non-existent Job {doc_id}")
        return

    if status == "approved":
        job.status = JobStatus.READY
        job.save(update_fields=["status", "updated_at"])

        notify_role(
            alert_type_code="job_awaiting_assignment",
            company_id=job.company_id,
            branch_id=job.branch_id,
            title="Job Awaiting Assignment",
            message=f"Job {job.job_no} has been approved and is ready for dispatch assignment.",
            entity_type="jobs",
            entity_id=job.id,
        )
        logger.info(f"Job {job.job_no} approved and marked ready by {actor}")

    elif status == "rejected":
        job.status = JobStatus.NEW
        job.save(update_fields=["status", "updated_at"])
        logger.info(f"Job {job.job_no} rejected and retained in new status by {actor}")


def handle_dispatch_approval_decision(req_or_doc, *args, **kwargs):
    """
    Hook called after a Dispatch approval request reaches a terminal status ('approved' or 'rejected').
    Supports (req: ApprovalRequest, actor) or (dispatch: Dispatch, status: str, actor).
    """
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        status = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor")
    else:
        disp_obj = req_or_doc
        doc_id = getattr(disp_obj, "id", disp_obj)
        status = args[0] if args else kwargs.get("status", "approved")
        actor = args[1] if len(args) > 1 else kwargs.get("actor")

    dispatch = Dispatch.objects.filter(id=doc_id).first()
    if not dispatch:
        logger.warning(f"Approval handler references non-existent Dispatch {doc_id}")
        return

    if status == "approved":
        dispatch.status = DispatchStatus.AUTHORIZED
        dispatch.authorized_by_id = get_user_uuid(actor)
        dispatch.save(update_fields=["status", "authorized_by", "updated_at"])
        logger.info(f"Dispatch {dispatch.id} authorized by approver {actor}")

    elif status == "rejected":
        dispatch.status = DispatchStatus.CANCELLED
        dispatch.is_active = False
        dispatch.save(update_fields=["status", "is_active", "updated_at"])

        # Revert job status back to 'ready'
        job = dispatch.job
        job.status = JobStatus.READY
        job.save(update_fields=["status", "updated_at"])

        # Revert vehicle status back to 'available'
        vehicle = dispatch.vehicle
        if vehicle.current_status == "assigned":
            vehicle.current_status = "available"
            vehicle.save(update_fields=["current_status", "updated_at"])

        logger.info(f"Dispatch {dispatch.id} rejected, cancelled, and resources freed by {actor}")
