"""
URLs resolved when a request comes in on a tenant's domain
(e.g. acme.localhost). Business-domain API routes get included here as
each phase adds them.
"""

from django.contrib import admin
from django.urls import path, include

from apps.accounts.urls import directory_urlpatterns as accounts_directory_urls

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include(accounts_directory_urls)),
    path("api/", include("apps.programs.urls")),
    path("api/", include("apps.progress.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.audit.urls")),
    path("api/", include("apps.reports.urls")),
    path("api/", include("apps.tenant_settings.urls")),
    path("api/", include("apps.ai_generator.urls")),
    path("api/", include("apps.lesson_viewer.urls")),
    path("api/", include("apps.files.urls")),
]
