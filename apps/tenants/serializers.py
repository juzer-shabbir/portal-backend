from rest_framework import serializers

from .models import Domain, Tenant


class DomainSerializer(serializers.ModelSerializer):
    class Meta:
        model = Domain
        fields = ["id", "domain", "is_primary", "is_verified"]


class TenantSerializer(serializers.ModelSerializer):
    """
    Read/update serializer. Creation goes through TenantCreateSerializer
    instead, since provisioning a tenant needs a `domain` value that isn't
    a direct field on the Tenant model.
    """

    domains = DomainSerializer(many=True, read_only=True)

    class Meta:
        model = Tenant
        fields = [
            "id", "name", "slug", "schema_name", "status", "isolation_mode",
            "plan", "enabled_modules", "feature_flags", "quotas",
            "created_at", "updated_at", "domains",
        ]
        read_only_fields = ["schema_name", "created_at", "updated_at"]


def invite_tenant_admin(tenant, email, first_name="", last_name=""):
    """
    Creates a Tenant Admin invitation inside the given tenant's own
    schema. Shared by both TenantCreateSerializer (invite while
    provisioning) and the standalone "invite admin" action on
    TenantViewSet (invite later — e.g. if it was skipped during creation,
    or a previous invitation was lost/expired).

    No invited_by — whoever is calling this (a Provider Admin) has no
    user row inside the tenant's own schema to reference.
    """
    from datetime import timedelta

    from django.utils import timezone
    from django_tenants.utils import schema_context

    from apps.accounts.models import Invitation, Role

    with schema_context(tenant.schema_name):
        invitation = Invitation.objects.create(
            email=email,
            role=Role.TENANT_ADMIN,
            expires_at=timezone.now() + timedelta(days=7),
        )
    # Stash the metadata the frontend needs to build a registration link,
    # since the Invitation object itself lives in the tenant's schema and
    # won't survive the switch back to public.
    return {
        "email": email,
        "first_name": first_name,
        "last_name": last_name,
        "token": str(invitation.token),
        "expires_at": invitation.expires_at,
    }


class TenantCreateSerializer(serializers.Serializer):
    """
    Provisions a brand new SCHEMA-mode tenant: creates the Tenant row
    (which triggers django-tenants to create + migrate the schema) and a
    primary Domain pointing at it — the API equivalent of the
    `provision_tenant` management command.

    Optionally also invites an initial Tenant Admin — without this, a
    freshly created tenant has zero users and nobody can log in to invite
    anyone else, since Users are tenant-scoped and the Provider Admin
    creating the tenant doesn't have a user row inside it. If skipped
    here, one can always be invited afterward via
    POST /api/tenants/{id}/invite_admin/.
    """

    name = serializers.CharField(max_length=255)
    slug = serializers.SlugField(max_length=63)
    domain = serializers.CharField(max_length=253)
    plan = serializers.CharField(max_length=100, required=False, default="standard")
    admin_email = serializers.EmailField(required=False, allow_blank=True, default="")
    admin_first_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    admin_last_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )

    def validate_slug(self, value):
        if Tenant.objects.filter(slug=value).exists():
            raise serializers.ValidationError(f"A tenant with slug '{value}' already exists.")
        return value

    def validate_domain(self, value):
        if Domain.objects.filter(domain=value).exists():
            raise serializers.ValidationError(f"Domain '{value}' is already in use.")
        return value

    def create(self, validated_data):
        from django.db import transaction

        from .models import TenantStatus

        with transaction.atomic():
            tenant = Tenant(
                name=validated_data["name"],
                slug=validated_data["slug"],
                schema_name=validated_data["slug"],
                plan=validated_data.get("plan", "standard"),
                status=TenantStatus.PROVISIONING,
            )
            tenant.save()  # triggers django-tenants schema creation + migration

            Domain.objects.create(
                domain=validated_data["domain"],
                tenant=tenant,
                is_primary=True,
                is_verified=True,
            )

            tenant.status = TenantStatus.ACTIVE
            tenant.provisioning_status = "complete"
            tenant.save()

        # Intentionally outside the transaction above — this writes to a
        # DIFFERENT database schema (the new tenant's own), which that
        # transaction (against the public schema) doesn't span anyway.
        admin_email = validated_data.get("admin_email")
        self.initial_invitation = None
        if admin_email:
            self.initial_invitation = invite_tenant_admin(
                tenant,
                admin_email,
                validated_data.get("admin_first_name", ""),
                validated_data.get("admin_last_name", ""),
            )

        return tenant


class InviteTenantAdminSerializer(serializers.Serializer):
    """Body for POST /api/tenants/{id}/invite_admin/."""

    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
