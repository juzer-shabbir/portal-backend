import uuid

from django.conf import settings
from django.db import models


class NotificationType(models.TextChoices):
    ENROLMENT = "enrolment", "Enrolment"
    QUIZ_RESULT = "quiz_result", "Quiz Result"
    ASSIGNMENT_GRADED = "assignment_graded", "Assignment Graded"
    SYSTEM = "system", "System"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    notification_type = models.CharField(max_length=30, choices=NotificationType.choices)
    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)

    # Optional lightweight link back to whatever this notification is about,
    # e.g. "/programs/<id>" — the frontend decides how to route it.
    link = models.CharField(max_length=500, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "notifications"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} — {self.title}"


def notify(recipient, notification_type, title, body="", link=""):
    """
    Create a Notification. Called from other apps at key events (enrolment
    created, quiz graded, assignment graded, etc.) — see
    docs/NOTIFICATIONS_AND_AUDIT.md for the full list of trigger points.

    Also enqueues a background task to (eventually) email the recipient,
    passing the CURRENT tenant schema explicitly since the Celery worker
    that picks it up has no request context to resolve it from.
    """
    if recipient is None:
        return None

    notification = Notification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        title=title,
        body=body,
        link=link,
    )

    from django.db import connection

    from .tasks import send_notification_email

    send_notification_email.delay(connection.schema_name, str(notification.id))

    return notification
