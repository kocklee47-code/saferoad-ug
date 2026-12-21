# SafeRoad UG

A privately operated road-safety intelligence platform concept for Uganda, intended to improve structured crash reporting, data verification, road-risk mapping and evidence-based decision-making.

**Project status:** Backend foundation implemented; product application remains incomplete. No production deployment, government approval, partnership or endorsement is claimed.

## Phase 1 — Road Intelligence

The initial scope covers structured incident reporting, provenance, verification workflows, offline-capable intake, geospatial risk analysis, dashboards, controlled exports, import validation, organisation-scoped access and auditable operations.

Camera AI, driver monitoring, fines/payments, mandatory native Android delivery, USSD and a public statistics portal are outside the initial scope.

## Documentation

- [Project status](docs/PROJECT_STATUS.md)
- [Architecture baseline](docs/ARCHITECTURE_BASELINE.md)
- [Security and data integrity](docs/SECURITY_AND_DATA_INTEGRITY.md)
- [Implementation and release gates](docs/IMPLEMENTATION_GATES.md)
- [Development environment](docs/DEVELOPMENT_ENVIRONMENT.md)
- [API contract](docs/API_CONTRACT.md)
- [Backend development guide](README-DEV.md)

## Verified engineering baseline

- Owner-approved D1 R14 implementation baseline and D2–D10 specification consolidations.
- Django/GeoDjango service foundation and core domain schema.
- PostgreSQL migrations and forced row-level security across 24 core domain tables.
- Capability-based organisation isolation and least-privilege runtime role.
- Server-side session authentication, CSRF protection, Redis login throttling and trusted actor context.
- Authenticated, organisation-scoped, read-only report list/detail API.
- **38 automated tests passed** in GitHub Actions on PostgreSQL 16 / PostGIS 3.4 with Redis. Django checks and migration-drift checks passed.

## Important limitations

Report submission, verification, audit/outbox transactional writes, offline PWA, evidence storage, imports, black-spot analytics, dashboards, exports and frontend remain unimplemented. The Codespaces environment is configured but has not yet been launched. No real crash or personal data should be used.

The earlier v1.2.1 synthetic demonstrator is a separate non-persistent browser-side prototype, not the production application. No government endorsement or approval is claimed.

See [Implementation and release gates](docs/IMPLEMENTATION_GATES.md) before treating any capability as release-ready.
