# SafeRoad UG

A privately operated road-safety intelligence platform concept for Uganda. It is not government-approved or authorised for official crash-data collection.

**Project status:** Backend foundation, report-create path and initial authenticated web workspace are implemented in source. This is not a production release.

## Phase 1 — Road Intelligence

The intended scope covers structured incident reporting, provenance, independent verification, offline synchronisation, geospatial risk mapping, black-spot analysis, dashboards, controlled exports, import validation, organisation-scoped access and auditable operations.

Camera AI, driver monitoring, fines/payments, mandatory native Android delivery, USSD and a public statistics portal are outside the initial scope.

## Implemented foundation

- Owner-approved D1 R14 implementation baseline and D2–D10 specification consolidations.
- Django 5.2 / GeoDjango with PostgreSQL 16 + PostGIS 3.4.
- Forced row-level security across 24 core domain tables and capability-based organisation isolation.
- Server-side session authentication, CSRF protection, Redis login throttling and trusted actor context.
- Authenticated report list/detail and idempotent report-create APIs.
- Controlled report creation with immutable initial report/location provenance and paired audit/outbox write.
- Transaction-commit idempotency lease/fencing checks.
- Initial responsive browser workspace: sign-in, incident register, test-report submission and embedded MAYA chat panel.
- Authenticated, rate-limited server-side MAYA gateway. The separate MAYA backend SafeRoad profile is in draft PR #1 and passed its own compile/unit-test workflow.

## Verification

- SafeRoad CI run **50933171130** passed **48 tests** on PostgreSQL 16 / PostGIS 3.4 with Redis, including migrations, Django checks and migration-drift checks.
- The expanded SafeRoad suite now contains **53 tests**. The latest CI run is being used to verify the new MAYA gateway and web-shell tests.
- MAYA backend CI run **51191407464** passed Python compilation and **4 SafeRoad profile tests**.

## Not yet complete

Independent verification/rejection, offline PWA and sync, evidence storage, imports/rollback, black-spot computation, GIS maps, full analytics/dashboards/exports, independent audit-store operations, runtime/device qualification and production operations remain outstanding.

The MAYA panel is in the web source, but live chat remains disabled until the MAYA service is deployed and its URL/shared token are configured server-side. A provider key is needed for full generative responses.

The Codespaces environment is configured but not yet launched. No real crash or personal data should be used. No government endorsement, institutional partnership or production deployment is claimed.

See [Project status](docs/PROJECT_STATUS.md), [Implementation gates](docs/IMPLEMENTATION_GATES.md) and [MAYA integration](docs/MAYA_INTEGRATION.md) for the current release boundaries.
