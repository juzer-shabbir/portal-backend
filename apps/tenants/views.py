from django_tenants.utils import schema_context
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.accounts.models import Role
from apps.accounts.permissions import HasRole
from .models import Tenant
from .serializers import (
    InviteTenantAdminSerializer,
    TenantCreateSerializer,
    TenantSerializer,
    invite_tenant_admin,
)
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
        data = TenantSerializer(tenant).data
        # Present if an admin_email was supplied — lets the Provider Admin
        # immediately share a registration link with the new tenant's
        # first Tenant Admin, rather than needing the CLI workaround.
        if getattr(serializer, "initial_invitation", None):
            data["initial_admin_invitation"] = serializer.initial_invitation
        return Response(data, status=201)

    def destroy(self, request, *args, **kwargs):
        """
        Permanently deletes the tenant AND drops its entire database
        schema — every program, user, enrolment, submission, everything.
        django-tenants refuses to drop a schema on a plain .delete() call
        (a deliberate safety guard in the library), so this explicitly
        opts in with force_drop=True. The frontend is responsible for
        showing a clear "this cannot be undone" warning before calling
        this — there is no recovery once this returns.
        """
        tenant = self.get_object()
        tenant.delete(force_drop=True)
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def invite_admin(self, request, pk=None):
        """
        POST /api/tenants/{id}/invite_admin/
        Body: {email, first_name, last_name}

        Invites a Tenant Admin into this (already-existing) tenant —
        covers the case where no admin was invited during creation, a
        previous invitation expired or was lost, or the Provider Admin
        just wants to add another one.
        """
        tenant = self.get_object()
        serializer = InviteTenantAdminSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = invite_tenant_admin(
            tenant,
            serializer.validated_data["email"],
            serializer.validated_data.get("first_name", ""),
            serializer.validated_data.get("last_name", ""),
        )
        return Response(invitation, status=201)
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
