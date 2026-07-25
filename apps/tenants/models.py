"""
Control-plane models for the multi-tenant Training Portal.

These models live in the PUBLIC schema only (see SHARED_APPS in settings).
They must never contain tenant business data — only registry/metadata used
to resolve, provision, and govern tenants.

Isolation modes:
- SCHEMA:    standard SaaS tenant, isolated via a PostgreSQL schema
             (this is what django-tenants' TenantMixin manages for us).
- DEDICATED: enterprise tenant, isolated via a separate PostgreSQL database.
             The connection is resolved from `dedicated_db_alias`, which
             points to an entry in Django's DATABASES setting (populated at
             provisioning time from a secrets store, never plaintext here).
- ON_PREM:   single-tenant on-premises deployment. The entire application
             instance serves exactly one tenant; this record exists mainly
             for consistent auditing/reporting.
"""

from django.db import models
from django_tenants.models import TenantMixin, DomainMixin


class TenantStatus(models.TextChoices):
    PROVISIONING = "provisioning", "Provisioning"
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    ARCHIVED = "archived", "Archived"
    PENDING_PURGE = "pending_purge", "Pending Purge"
    PURGED = "purged", "Purged"


class IsolationMode(models.TextChoices):
    SCHEMA = "schema", "Shared DB, schema-per-tenant"
    DEDICATED = "dedicated", "Dedicated database"
    ON_PREM = "on_prem", "On-premises single tenant"


class Tenant(TenantMixin):
    """
    One row per tenant. `TenantMixin` (from django-tenants) supplies the
    `schema_name` field and schema create/drop lifecycle hooks used for
    SCHEMA-mode tenants. DEDICATED and ON_PREM tenants still get a row here
    (and still get a schema created, even if unused) to keep the registry
    and audit trail consistent.
    """

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=63, unique=True)

    status = models.CharField(
        max_length=20, choices=TenantStatus.choices, default=TenantStatus.PROVISIONING
    )
    isolation_mode = models.CharField(
        max_length=20, choices=IsolationMode.choices, default=IsolationMode.SCHEMA
    )

    # For DEDICATED tenants: name of the Django DATABASES alias to route to.
    # Never store plaintext credentials here — the alias resolves to a
    # DATABASES entry whose credentials come from environment/secrets.
    dedicated_db_alias = models.CharField(max_length=100, blank=True, default="")

    # Subscription / plan and feature gating.
    plan = models.CharField(max_length=100, blank=True, default="standard")
    enabled_modules = models.JSONField(default=dict, blank=True)
    feature_flags = models.JSONField(default=dict, blank=True)

    # Quotas and usage (summary only — detailed usage lives in tenant schema).
    quotas = models.JSONField(default=dict, blank=True)
    usage_summary = models.JSONField(default=dict, blank=True)

    # Lifecycle/provisioning tracking.
    migration_version = models.CharField(max_length=100, blank=True, default="")
    provisioning_status = models.CharField(max_length=100, blank=True, default="pending")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # django-tenants: auto-create/drop the PostgreSQL schema for this tenant.
    auto_create_schema = True
    auto_drop_schema = False  # never auto-drop; purge is an explicit, audited action

    class Meta:
        app_label = "tenants"

    def __str__(self):
        return f"{self.name} ({self.schema_name})"


class Domain(DomainMixin):
    """
    Maps a subdomain or verified custom domain to a Tenant.
    `DomainMixin` supplies `domain`, `tenant`, and `is_primary`.
    """

    is_verified = models.BooleanField(default=False)

    class Meta:
        app_label = "tenants"
