from django_tenants.utils import schema_context
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole

from .models import Tenant
from .serializers import TenantCreateSerializer, TenantSerializer

IsProviderAdmin = HasRole.for_roles(Role.PROVIDER_ADMIN)


class TenantViewSet(viewsets.ModelViewSet):
    """
    Provider-only tenant management. Lives in the PUBLIC schema — there is
    no tenant-scoping here, this IS the control plane.
    """

    queryset = Tenant.objects.all().prefetch_related("domains")
    permission_classes = [IsProviderAdmin]

    def get_serializer_class(self):
        if self.action == "create":
            return TenantCreateSerializer
        return TenantSerializer

    def create(self, request, *args, **kwargs):
        serializer = TenantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tenant = serializer.save()
        return Response(TenantSerializer(tenant).data, status=201)


class PlatformUsersView(APIView):
    """
    GET /api/platform/users/

    Provider-only. Users live in each tenant's own isolated schema — there
    is no single "all users" table — so this iterates every tenant,
    switches into its schema, and aggregates the results. Fine at the scale
    of a handful of tenants; would need pagination/async work at real
    platform scale.
    """

    permission_classes = [IsProviderAdmin]

    def get(self, request):
        from apps.accounts.models import User

        results = []
        for tenant in Tenant.objects.exclude(schema_name="public"):
            with schema_context(tenant.schema_name):
                for user in User.objects.all().order_by("role", "first_name"):
                    results.append(
                        {
                            "tenant_slug": tenant.slug,
                            "tenant_name": tenant.name,
                            "id": str(user.id),
                            "email": user.email,
                            "first_name": user.first_name,
                            "last_name": user.last_name,
                            "role": user.role,
                            "is_active": user.is_active,
                            "created_at": user.created_at,
                        }
                    )
        return Response(results)


class PlatformAuditLogView(APIView):
    """
    GET /api/platform/audit-logs/

    Provider-only. Same cross-schema aggregation approach as
    PlatformUsersView, but for each tenant's audit trail. Sorted
    newest-first across all tenants combined.
    """

    permission_classes = [IsProviderAdmin]

    def get(self, request):
        from apps.audit.models import AuditLog

        results = []
        for tenant in Tenant.objects.exclude(schema_name="public"):
            with schema_context(tenant.schema_name):
                for entry in AuditLog.objects.select_related("actor").order_by("-created_at")[:200]:
                    results.append(
                        {
                            "tenant_slug": tenant.slug,
                            "tenant_name": tenant.name,
                            "id": str(entry.id),
                            "actor_email": entry.actor.email if entry.actor else None,
                            "action": entry.action,
                            "object_type": entry.object_type,
                            "object_id": entry.object_id,
                            "metadata": entry.metadata,
                            "created_at": entry.created_at,
                        }
                    )

        results.sort(key=lambda r: r["created_at"], reverse=True)
        return Response(results[:200])
