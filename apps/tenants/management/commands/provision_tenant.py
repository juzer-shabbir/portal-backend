"""
Provision a new SCHEMA-mode tenant end to end: creates the Tenant row
(which triggers django-tenants to create + migrate the PostgreSQL schema)
and a primary Domain pointing at it.

Usage:
    uv run manage.py provision_tenant --name "Acme Corp" --slug acme --domain acme.localhost
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.tenants.models import Tenant, Domain, TenantStatus


class Command(BaseCommand):
    help = "Provision a new schema-per-tenant SaaS tenant."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True, help="Display name, e.g. 'Acme Corp'")
        parser.add_argument("--slug", required=True, help="URL-safe slug, e.g. 'acme'")
        parser.add_argument("--domain", required=True, help="Subdomain/host to route to this tenant")

    def handle(self, *args, **options):
        name = options["name"]
        slug = options["slug"]
        domain = options["domain"]

        if Tenant.objects.filter(slug=slug).exists():
            raise CommandError(f"A tenant with slug '{slug}' already exists.")

        with transaction.atomic():
            tenant = Tenant(
                name=name,
                slug=slug,
                schema_name=slug,
                status=TenantStatus.PROVISIONING,
            )
            tenant.save()

            Domain.objects.create(
                domain=domain,
                tenant=tenant,
                is_primary=True,
                is_verified=True,
            )

            tenant.status = TenantStatus.ACTIVE
            tenant.provisioning_status = "complete"
            tenant.save()

        self.stdout.write(
            self.style.SUCCESS(f"Tenant '{name}' provisioned: schema='{slug}', domain='{domain}'")
        )
