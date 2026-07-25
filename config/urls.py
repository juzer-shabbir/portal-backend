"""
URLs resolved when a request comes in on a tenant's domain
(e.g. acme.localhost). Business-domain API routes get included here as
each phase adds them.
"""

from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    # Phase 3+: path("api/programs/", include("apps.programs.urls")), etc.
]
