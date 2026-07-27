from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    CustomTokenObtainPairView,
    InvitationCreateView,
    MeView,
    RegisterView,
    UserViewSet,
)

# Mounted at /api/auth/ in config/urls.py — login/register/invite only.
urlpatterns = [
    path("token/", CustomTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("register/", RegisterView.as_view(), name="register"),
    path("me/", MeView.as_view(), name="me"),
    path("invitations/", InvitationCreateView.as_view(), name="invitation_create"),
]

# Mounted at /api/ (NOT /api/auth/) in config/urls.py — so this becomes
# /api/users/, matching the frontend's expectation and the pattern every
# other resource (programs, batches, etc.) follows.
_router = DefaultRouter()
_router.register("users", UserViewSet, basename="user")
directory_urlpatterns = _router.urls
