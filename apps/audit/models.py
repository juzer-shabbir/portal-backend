import uuid

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """
    An append-only record of significant actions taken in the tenant.
    Never updated or deleted once written — it's the accountability trail.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    action = models.CharField(
        max_length=100, help_text="Dotted action name, e.g. 'program.created'"
    )
    object_type = models.CharField(max_length=100, blank=True)
    object_id = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "audit"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} by {self.actor} at {self.created_at}"


def log_action(actor, action, obj=None, **metadata):
    """
    Record an audit entry. `obj` (if given) supplies object_type/object_id
    automatically; anything else passed as a keyword goes into metadata.

    Example: log_action(request.user, "program.created", program, title=program.title)
    """
    object_type = obj.__class__.__name__ if obj is not None else ""
    object_id = str(getattr(obj, "id", "")) if obj is not None else ""
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        object_type=object_type,
        object_id=object_id,
        metadata=metadata,
    )
