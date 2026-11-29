from django.db.models import QuerySet
from apps.operations.models import Dispatch, Job, OperationException, RRR, Trip


def get_rrr_queryset() -> QuerySet:
    return RRR.objects.select_related(
        "company",
        "branch",
        "customer",
        "pickup_location",
        "destination_location",
        "route",
        "contract",
    ).prefetch_related("lines__vehicle_type")


def get_job_queryset() -> QuerySet:
    return Job.objects.select_related(
        "company",
        "branch",
        "rrr",
        "customer",
        "contract",
        "route",
        "pickup_location",
        "delivery_location",
    ).prefetch_related("charges", "communications")


def get_dispatch_queryset() -> QuerySet:
    return Dispatch.objects.select_related(
        "job",
        "job__company",
        "job__branch",
        "vehicle",
        "vehicle__vehicle_type",
        "trailer",
        "driver",
        "authorized_by",
    )


def get_trip_queryset() -> QuerySet:
    return Trip.objects.select_related(
        "company",
        "branch",
        "job",
        "dispatch",
        "vehicle",
        "trailer",
        "driver",
        "route",
        "start_location",
        "end_location",
        "verified_by",
    ).prefetch_related("readings", "events")


def get_exception_queryset() -> QuerySet:
    return OperationException.objects.select_related(
        "company",
        "branch",
        "vehicle",
        "driver",
        "job",
        "trip",
        "resolved_by",
    )
