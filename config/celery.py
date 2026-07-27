"""
Celery app for the Training Portal.

IMPORTANT multi-tenancy note: a Celery worker process is NOT running
inside any HTTP request, so django-tenants' request middleware never runs
for it. Every task that touches tenant-schema data (programs, enrolments,
notifications, etc.) MUST explicitly activate the right schema first with:

    from django_tenants.utils import schema_context
    with schema_context(schema_name):
        ... do the work ...

Forgetting this means the task silently operates on the PUBLIC schema
instead of the tenant's data — it won't error, it'll just be wrong.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
