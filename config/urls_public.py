"""
URLs resolved when a request comes in on the public schema (no tenant
resolved, e.g. the bare root domain / localhost) — provider/control-plane
routes only. Django admin is exposed here too, for provider staff to
manage tenants without the API.
"""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.tenants.urls")),
]
