"""
URLs resolved when a request comes in on the public schema (no tenant
resolved, e.g. the bare root domain) — provider/control-plane routes only.
Django admin is exposed here too, for provider staff to manage tenants.
"""

from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
    # Phase 2+: path("api/provider/", include("apps.provider_api.urls")),
]
