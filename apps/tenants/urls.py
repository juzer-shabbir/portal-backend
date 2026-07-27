from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import PlatformAuditLogView, PlatformUsersView, TenantViewSet

router = DefaultRouter()
router.register("tenants", TenantViewSet, basename="tenant")

urlpatterns = router.urls + [
    path("platform/users/", PlatformUsersView.as_view(), name="platform-users"),
    path("platform/audit-logs/", PlatformAuditLogView.as_view(), name="platform-audit-logs"),
]
