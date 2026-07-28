from rest_framework import generics, permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import User
from .permissions import IsStaffRole, IsTenantAdmin
from .serializers import (
    CustomTokenObtainPairSerializer,
    InvitationCreateSerializer,
    RegisterSerializer,
    UserSerializer,
)


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


class RegisterView(generics.CreateAPIView):
    """
    Public endpoint: complete an account using a valid invitation token.
    """

    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """Deliberately narrow — a user can update their own name, nothing
    else (not email, not role) via this endpoint."""

    class Meta:
        model = User
        fields = ["first_name", "last_name"]


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)


class InvitationCreateView(generics.CreateAPIView):
    """
    Tenant Admin (or Provider Admin) sends an invitation for someone to
    join the current tenant with a given role.
    """

    serializer_class = InvitationCreateSerializer
    permission_classes = [IsTenantAdmin]

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Directory of everyone registered in the current tenant — visible to
    any staff role (Tenant Admin, Provider Admin, Instructor, Manager),
    never to students.
    """

    queryset = User.objects.all().order_by("role", "first_name", "last_name")
    serializer_class = UserSerializer
    permission_classes = [IsStaffRole]

    def get_queryset(self):
        qs = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        search = self.request.query_params.get("search")
        if search:
            from django.db.models import Q

            qs = qs.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return qs

    @action(detail=True, methods=["post"], permission_classes=[IsTenantAdmin])
    def set_active(self, request, pk=None):
        """POST /api/users/{id}/set_active/  body: {"is_active": true|false}"""
        user = self.get_object()
        user.is_active = bool(request.data.get("is_active", True))
        user.save(update_fields=["is_active"])
        return Response(UserSerializer(user).data)
