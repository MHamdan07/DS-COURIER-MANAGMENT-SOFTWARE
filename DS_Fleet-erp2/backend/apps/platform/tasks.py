from celery import shared_task
from django.utils import timezone
from apps.platform.models import Notification


@shared_task
def purge_old_notifications_task(days: int = 90):
    """
    Celery periodic task to clean up old read notifications.
    """
    threshold = timezone.now() - timezone.timedelta(days=days)
    deleted_count, _ = Notification.objects.filter(
        read_at__isnull=False, read_at__lt=threshold
    ).delete()
    return f"Purged {deleted_count} old notifications."
