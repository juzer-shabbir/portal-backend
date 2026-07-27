from rest_framework import viewsets
from rest_framework.response import Response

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
