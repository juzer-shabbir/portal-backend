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


class TenantCreateSerializer(serializers.Serializer):
    """
    Provisions a brand new SCHEMA-mode tenant: creates the Tenant row
    (which triggers django-tenants to create + migrate the schema) and a
    primary Domain pointing at it — the API equivalent of the
    `provision_tenant` management command.
    """

    name = serializers.CharField(max_length=255)
    slug = serializers.SlugField(max_length=63)
    domain = serializers.CharField(max_length=253)
    plan = serializers.CharField(max_length=100, required=False, default="standard")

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

        return tenant
