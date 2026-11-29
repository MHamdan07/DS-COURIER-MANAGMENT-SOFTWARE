from core.exceptions import BusinessRuleViolation


def check_trip_job_invoiced_before_financial_close(trip, user=None) -> None:
    """
    Guard function executed when transitioning a trip to 'financially_closed'.
    Refuses action unless the trip's linked job status is 'invoiced'.
    """
    job = getattr(trip, "job", None)
    if not job and hasattr(trip, "job_id"):
        from apps.operations.models import Job

        job = Job.objects.filter(id=trip.job_id).first()

    if job and job.status != "invoiced":
        trip_no = getattr(trip, "trip_no", str(getattr(trip, "id", trip)))
        job_no = getattr(job, "job_no", str(getattr(job, "id", job)))
        raise BusinessRuleViolation(
            f"Cannot financially close trip {trip_no}: linked job {job_no} is not invoiced (current status: '{job.status}')."
        )
