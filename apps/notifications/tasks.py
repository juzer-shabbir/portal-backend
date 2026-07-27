"""
Celery tasks for the notifications app.

Every task here is schema-aware: it's given the tenant's schema_name
explicitly (since a Celery worker has no request/middleware to resolve it
from a hostname) and activates it with schema_context before touching
any tenant data.
"""

from celery import shared_task
from django_tenants.utils import schema_context


@shared_task
def send_notification_email(schema_name, notification_id):
    """
    Placeholder for real email delivery. No SMTP is configured yet — this
    logs what WOULD be sent, so the async pipeline (create Notification ->
    enqueue task -> worker picks it up) is real and testable now, and
    swapping in django.core.mail.send_mail() later is a one-line change
    inside this function, not a pipeline redesign.
    """
    with schema_context(schema_name):
        from .models import Notification

        try:
            notification = Notification.objects.select_related("recipient").get(
                id=notification_id
            )
        except Notification.DoesNotExist:
            return

        print(
            f"[notification-email] To: {notification.recipient.email} | "
            f"Subject: {notification.title} | Body: {notification.body}"
        )
