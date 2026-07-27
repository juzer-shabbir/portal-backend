from django.contrib import admin

from .models import TenantSettings


@admin.register(TenantSettings)
class TenantSettingsAdmin(admin.ModelAdmin):
    list_display = ["allowed_file_extensions", "max_upload_size_mb", "updated_at"]

    def has_add_permission(self, request):
        # Singleton — only ever one row, created lazily via get_solo().
        return not TenantSettings.objects.exists()
