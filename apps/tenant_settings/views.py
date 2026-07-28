from rest_framework import generics, permissions, serializers

from apps.accounts.permissions import IsTenantAdmin

from .models import TenantSettings


class TenantSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantSettings
        fields = ["allowed_file_extensions", "max_upload_size_mb", "logo_url", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_allowed_file_extensions(self, value):
        parts = [p.strip() for p in value.split(",") if p.strip()]
        if not parts:
            raise serializers.ValidationError("At least one file extension must be allowed.")
        for p in parts:
            if not p.startswith("."):
                raise serializers.ValidationError(
                    f"'{p}' should start with a dot, e.g. '.pdf'."
                )
        return value

    def validate_max_upload_size_mb(self, value):
        if value < 1 or value > 500:
            raise serializers.ValidationError("Must be between 1 and 500 MB.")
        return value


class TenantSettingsView(generics.RetrieveUpdateAPIView):
    """
    GET  /api/settings/  — any authenticated tenant member can read the
                           limits (needed client-side before choosing a file
                           to upload).
    PATCH /api/settings/ — Tenant Admin / Provider Admin only.
    """

    serializer_class = TenantSettingsSerializer

    def get_permissions(self):
        if self.request.method in ("PATCH", "PUT"):
            return [IsTenantAdmin()]
        return [permissions.IsAuthenticated()]

    def get_object(self):
        return TenantSettings.get_solo()
