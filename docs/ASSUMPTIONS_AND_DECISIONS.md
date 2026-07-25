# Assumptions and Decisions

This document records decisions made where the master implementation prompt's
specifics conflicted with, or were silent on, the already-established project
setup. Per project instruction, the existing setup takes precedence and new
requirements are adapted onto it.

## D-001: Backend framework — Django + DRF instead of FastAPI

**Conflict:** The master prompt specifies FastAPI, Pydantic v2, SQLAlchemy 2.x
async, asyncpg, and Alembic. The project had already committed to Django,
Django REST Framework, and the Django ORM before the prompt was provided.

**Decision:** Keep Django + DRF. All FastAPI/SQLAlchemy-specific instructions
in the prompt are translated to Django equivalents:

| Prompt (FastAPI world)              | This project (Django world)                  |
|--------------------------------------|-----------------------------------------------|
| SQLAlchemy 2.x async ORM             | Django ORM (sync)                             |
| `asyncpg` driver                     | `psycopg2-binary` (standard Django driver)    |
| Alembic migrations                   | Django's built-in migrations                  |
| Manual `search_path` tenant scoping  | `django-tenants` (schema-per-tenant package)  |
| FastAPI middleware for tenant resolution | Django middleware (`django-tenants` + custom) |
| Pydantic v2 schemas                  | DRF serializers                               |
| JWT via custom FastAPI dependency    | `djangorestframework-simplejwt`               |

Celery + Redis, PostgreSQL, S3-compatible storage via boto3, and OpenAPI
documentation (via `drf-spectacular`) remain as specified, since these are
framework-agnostic.

**Rationale:** Rebuilding the already-working, already-committed Django
backend on FastAPI would discard real progress for no functional gain — DRF
can satisfy every Phase 1 requirement in the prompt. This was confirmed
directly with the project owner rather than assumed silently.

## D-002: Schema-per-tenant implementation — `django-tenants`

**Decision:** Use the `django-tenants` package (actively maintained fork of
the earlier `django-tenant-schemas`) for standard SaaS tenants. It provides:

- PostgreSQL schema-per-tenant isolation
- A `TenantMixin` model for the control-plane tenant registry
- A `DomainMixin` model for subdomain/custom-domain resolution
- Middleware that resolves the tenant from the request host and sets the
  PostgreSQL `search_path` per-request in a way safe for pooled connections

Enterprise dedicated-database tenants and on-premises single-tenant
deployments will use Django's standard multi-database support
(`DATABASE_ROUTERS` + explicit `using()` calls), documented further in
`docs/MULTI_TENANCY.md` as that phase is implemented.

## D-003: Build approach — phased, verified increments

**Decision:** Per project owner's explicit choice, the implementation
proceeds phase by phase, with each phase verified (migrations run cleanly,
server starts, basic checks pass) before moving to the next, rather than
generating the entire scope in one pass. Progress is tracked in
`IMPLEMENTATION_STATUS.md`.

## D-004: Repository layout — separate frontend/backend repos

**Decision:** Frontend (`portal-frontend`, Next.js) and backend
(`portal-backend`, Django) remain in separate Git repositories, as already
set up, rather than a monorepo. Shared type contracts (if needed later) will
be documented in `docs/API.md` rather than a shared package.
