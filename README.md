# SafeRoad UG

A privately operated road-safety intelligence platform concept for Uganda, intended to improve structured crash reporting, data verification, road-risk mapping and evidence-based decision-making.

**Project status:** Backend foundation implementation has started on a dedicated branch. No production application is complete. No government approval, partnership or endorsement is claimed.

## Phase 1 — Road Intelligence

Structured incident reporting, provenance, verification, offline-capable intake, geospatial risk analysis, dashboards, controlled exports, import validation, organisation-scoped access and auditable operations.

Out of initial scope: camera AI, driver monitoring, fines/payments, mandatory native Android, USSD, public statistics portal and punitive enforcement.

## Specifications and governance

- [Project status](docs/PROJECT_STATUS.md)
- [D1 Revision 13 complete database baseline](docs/specifications/D1_REVISION_13_BASELINE.md)
- [D1 Revision 14 approved correction addendum](docs/specifications/D1_REVISION_14_CORRECTION_ADDENDUM.md)
- [D2–D10 specification register](docs/specifications/README.md)
- [Architecture baseline](docs/ARCHITECTURE_BASELINE.md)
- [Security and data integrity](docs/SECURITY_AND_DATA_INTEGRITY.md)
- [Implementation gates](docs/IMPLEMENTATION_GATES.md)
- [Development environment](docs/DEVELOPMENT_ENVIRONMENT.md)

## Backend foundation

- [Backend development runbook](README-DEV.md)
- Django / GeoDjango service foundation
- PostgreSQL / PostGIS Compose stack
- GitHub Actions PostgreSQL/PostGIS CI workflow
- GitHub Codespaces development-container configuration
- R14-01 canonical audit-hash utility and test vector

The current API exposes health probes only. Incident reporting, identity, organisation isolation, verification, audit persistence, imports, analytics, evidence and black-spot workflows are not implemented yet.

## Important limitations

The synthetic demonstrator is not production software. The backend foundation and CI run are not yet verified as passing. D1 owner approval does not constitute independent review or executed PostgreSQL security-test evidence. No real crash or personal data should be used.
