from django.contrib import admin

from .models import Tenant, Domain


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "schema_name", "status", "isolation_mode", "plan")
    list_filter = ("status", "isolation_mode", "plan")
    search_fields = ("name", "slug", "schema_name")


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("domain", "tenant", "is_primary", "is_verified")
    list_filter = ("is_primary", "is_verified")
    search_fields = ("domain",)
