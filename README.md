# SafeRoad UG

A privately operated road-safety intelligence platform concept for Uganda, intended to improve structured crash reporting, data verification, road-risk mapping and evidence-based decision-making.

**Project status:** Backend foundation implementation has started on a dedicated branch. No production application is complete. No government approval, partnership or endorsement is claimed.

## Phase 1 — Road Intelligence

The initial scope covers structured incident reporting, provenance, verification workflows, offline-capable intake, geospatial risk analysis, dashboards, controlled exports, import validation, organisation-scoped access and auditable operations.

Camera AI, driver monitoring, fines/payments, mandatory native Android delivery, USSD and a public statistics portal are outside the initial scope.

## Specifications and governance

- [Project status](docs/PROJECT_STATUS.md)
- [D1 Revision 13 complete database baseline](docs/specifications/D1_REVISION_13_BASELINE.md)
- [D1 Revision 14 approved correction addendum](docs/specifications/D1_REVISION_14_CORRECTION_ADDENDUM.md)
- [Architecture baseline](docs/ARCHITECTURE_BASELINE.md)
- [Security and data integrity](docs/SECURITY_AND_DATA_INTEGRITY.md)
- [Implementation gates](docs/IMPLEMENTATION_GATES.md)
- [Development environment](docs/DEVELOPMENT_ENVIRONMENT.md)

## Backend foundation

- [Backend development runbook](README-DEV.md)
- Django / GeoDjango service foundation
- PostgreSQL / PostGIS connection and readiness probe
- Dockerfile and Docker Compose development stack
- GitHub Actions PostgreSQL/PostGIS CI workflow

The current API exposes health probes only. Incident reporting, identity, organisation isolation, verification, audit, imports, analytics, evidence and black-spot workflows are not implemented yet.

## Important limitations

The synthetic demonstrator is not a production system. The backend foundation is not yet runtime-tested. D1 owner approval does not constitute independent review or executed PostgreSQL security-test evidence. No real crash or personal data should be used. See [implementation gates](docs/IMPLEMENTATION_GATES.md) before treating any capability as complete or release-ready.
