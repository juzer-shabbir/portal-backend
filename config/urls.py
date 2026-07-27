"""
URLs resolved when a request comes in on a tenant's domain
(e.g. acme.localhost). Business-domain API routes get included here as
each phase adds them.
"""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.programs.urls")),
    path("api/", include("apps.progress.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.audit.urls")),
    path("api/", include("apps.reports.urls")),
    path("api/", include("apps.files.urls")),
]
