from rest_framework import serializers, viewsets
from rest_framework.routers import DefaultRouter

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole

from .models import AuditLog

CanViewAudit = HasRole.for_roles(Role.TENANT_ADMIN, Role.PROVIDER_ADMIN)


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "actor", "action", "object_type", "object_id", "metadata", "created_at"]
        read_only_fields = fields


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Staff-only, read-only view of the audit trail."""

    queryset = AuditLog.objects.select_related("actor").all()
    serializer_class = AuditLogSerializer
    permission_classes = [CanViewAudit]

    def get_queryset(self):
        qs = super().get_queryset()
        action_filter = self.request.query_params.get("action")
        if action_filter:
            qs = qs.filter(action=action_filter)
        object_type = self.request.query_params.get("object_type")
        if object_type:
            qs = qs.filter(object_type=object_type)
        return qs


router = DefaultRouter()
router.register("audit-logs", AuditLogViewSet, basename="audit-log")

urlpatterns = router.urls
