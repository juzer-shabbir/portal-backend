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
    # Phase 3+: path("api/programs/", include("apps.programs.urls")), etc.
]
