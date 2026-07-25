# Multi-Tenancy

## Isolation modes

| Mode | Used for | How isolation works |
|------|----------|----------------------|
| `schema` | Standard SaaS tenants | One PostgreSQL schema per tenant, in the shared `portal_db` database. Managed by `django-tenants`. |
| `dedicated` | Enterprise tenants needing a separate database | Tenant row points at a `DATABASES` alias; routed with Django's multi-db support. Implemented in a later phase. |
| `on_prem` | Single-tenant on-prem installs | Entire app instance serves one tenant; registry row exists for audit consistency only. |

## Request flow (schema mode)

1. Request arrives at `acme.localhost:8000/api/...`.
2. `TenantMainMiddleware` looks up the host in the `Domain` table (public schema).
3. It finds the matching `Tenant`, sets PostgreSQL's `search_path` to that
   tenant's schema for the duration of the request, and resolves
   `ROOT_URLCONF` to `config.urls` (tenant routes).
4. If no domain matches, the request is treated as hitting the public
   schema, and `PUBLIC_SCHEMA_URLCONF` (`config.urls_public`) is used instead
   — this is where provider/control-plane endpoints live.

## Provisioning a tenant (dev)

```bash
uv run manage.py create_tenant --name "Acme Corp" --slug acme --domain acme.localhost
```

This creates the `Tenant` row, which triggers `django-tenants` to create and
migrate a new PostgreSQL schema named `acme`, plus a `Domain` row mapping
`acme.localhost` to it.

For local testing, add tenant domains to your hosts file (or use
`*.localhost`, which resolves automatically on most systems without any
hosts file edit) so `acme.localhost:8000` reaches your dev server.

## What's NOT yet implemented

- Dedicated-database tenant routing (Phase 2+)
- Tenant-level quota enforcement
- Cross-tenant reporting for provider staff
