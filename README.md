# SafeRoad UG

A privately operated road-safety intelligence platform concept for Uganda, intended to improve structured crash reporting, data verification, road-risk mapping and evidence-based decision-making.

**Project status:** Backend foundation and database security baseline in development. No production application is deployed. No government approval, partnership or endorsement is claimed.

## Phase 1 — Road Intelligence

The initial scope covers structured incident reporting, provenance, verification workflows, offline-capable intake, geospatial risk analysis, dashboards, controlled exports, import validation, organisation-scoped access and auditable operations.

Camera AI, driver monitoring, fines/payments, mandatory native Android delivery, USSD and a public statistics portal are outside the initial scope.

## Documentation

- [Project status](docs/PROJECT_STATUS.md) — verified baseline, scope, current state and blockers.
- [Architecture baseline](docs/ARCHITECTURE_BASELINE.md) — provisional component and technology architecture.
- [Security and data integrity](docs/SECURITY_AND_DATA_INTEGRITY.md) — trust boundaries and non-negotiable integrity requirements.
- [Implementation gates](docs/IMPLEMENTATION_GATES.md) — approval, implementation, verification and release gates.
- [Development environment](docs/DEVELOPMENT_ENVIRONMENT.md) — zero-budget constraints and execution strategy.

## Current engineering baseline

- Owner-approved D1 Revision 14 implementation baseline and D2–D10 specification consolidations are preserved in the repository.
- Django/GeoDjango service foundation and core domain schema are implemented.
- PostgreSQL migrations and forced row-level security are applied in CI.
- Trusted database actor context and assertion-JTI replay protection are implemented.
- 28 automated tests pass in GitHub Actions on PostgreSQL 16 / PostGIS 3.4.

## Important limitations

The repository is not a production system. Application-side authentication and signed-assertion verification, report APIs, controlled write procedures, audit/outbox transactional enforcement, offline PWA, analytics, device testing, operational security and deployment qualification remain incomplete.

The earlier v1.2.1 synthetic demonstrator is not a production application. No real crash or personal data should be used. No government endorsement or approval is claimed.

See [Implementation gates](docs/IMPLEMENTATION_GATES.md) before treating any capability as implemented or release-ready.
