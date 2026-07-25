from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import User
from .permissions import IsTenantAdmin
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


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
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
