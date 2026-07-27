"""
Celery tasks for the reports app.

Schema-aware, same reasoning as apps.notifications.tasks: a worker has no
request to resolve the tenant from, so the schema_name is passed in
explicitly and activated with schema_context before touching any data.
"""

import csv
import io
import uuid

from celery import shared_task
from django_tenants.utils import schema_context


@shared_task
def export_enrolments_async(schema_name, user_id, filters=None):
    """
    Generate the enrolments CSV, upload it to the configured storage
    backend (MinIO/S3), and notify the requesting user with a download
    link once it's ready. Intended for exports large enough that doing
    this synchronously in the request would be slow.
    """
    filters = filters or {}

    with schema_context(schema_name):
        from django.core.files.base import ContentFile
        from django.core.files.storage import default_storage

        from apps.accounts.models import User
        from apps.notifications.models import NotificationType, notify
        from apps.programs.models import Enrolment

        qs = Enrolment.objects.select_related("batch__program", "student")
        if filters.get("program"):
            qs = qs.filter(batch__program_id=filters["program"])
        if filters.get("batch"):
            qs = qs.filter(batch_id=filters["batch"])

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["student_email", "student_name", "program", "batch", "status",
             "enrolled_at", "completed_at"]
        )
        for e in qs:
            writer.writerow(
                [
                    e.student.email,
                    e.student.full_name,
                    e.batch.program.title,
                    e.batch.name,
                    e.status,
                    e.enrolled_at.isoformat() if e.enrolled_at else "",
                    e.completed_at.isoformat() if e.completed_at else "",
                ]
            )

        key = f"reports/enrolments-{uuid.uuid4()}.csv"
        default_storage.save(key, ContentFile(buffer.getvalue().encode("utf-8")))
        url = default_storage.url(key)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return

        notify(
            user,
            NotificationType.SYSTEM,
            title="Your enrolment export is ready",
            body=f"{qs.count()} rows exported.",
            link=url,
        )
