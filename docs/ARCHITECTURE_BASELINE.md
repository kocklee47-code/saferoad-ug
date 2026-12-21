# SafeRoad UG — Phase 1 Architecture Baseline

**Status:** Provisional architecture; partial backend implementation is CI-verified. This is not a production authorisation.

## Technology baseline

| Layer | Technology | Current state |
|---|---|---|
| API/backend | Django 5.2 + Django REST Framework | Service foundation, authentication and read-only APIs implemented |
| Geospatial backend | GeoDjango | Configured |
| Database | PostgreSQL 16 + PostGIS 3.4 | Migrations and RLS CI-tested |
| Web client | React + TypeScript | Not implemented |
| Map rendering | MapLibre | Not implemented |
| Offline operation | Progressive Web App with local queue | Not implemented |
| Background processing | Celery + Redis | Redis cache configured; Celery workflows not implemented |
| File/evidence storage | S3-compatible object storage | Not configured |
| Development | Docker Compose and Codespaces devcontainer | Configuration committed; Codespace not yet launched |

## Logical components

1. **Identity and organisation access** — users, organisations, active memberships, role assignments, capability bundles and session lifecycle.
2. **Incident intake** — authenticated and anonymous report submission, validation, idempotency and provenance.
3. **Verification workflow** — independent review, decisions, reasons and immutable decision history.
4. **Geospatial intelligence** — validated coordinates, spatial queries, risk areas and black-spot computations.
5. **Analytics and exports** — policy-controlled queries, verified-only official views and export audit records.
6. **Import pipeline** — staged upload, validation report, explicit commit, rollback and provenance.
7. **Audit subsystem** — transactional outbox, canonical event encoding, tamper-evident chaining and independent retention.
8. **Offline synchronisation** — client queue, retry handling, server idempotency and conflict resolution.

## Authentication and database context

The application validates the server-side Django session before establishing transaction-local PostgreSQL actor context. The middleware switches to the restricted application role, establishes a short-lived trusted actor context and fails closed if the session is invalid. Login is CSRF-protected and rate-limited through Redis. The current report API is read-only.

## Data-classification boundary

The server must assign `real`, `simulated` or `test` classification. The browser must never be trusted to assert that a record is real. Official analytics must require both real classification and an approved verified state. Simulated and test data must remain visibly labelled and excluded from official outputs.

## Organisation isolation

All organisation-owned resources must be scoped through active user-role records and explicit capabilities. Unassigned and anonymous reports must not be exposed to arbitrary organisations. Database-level RLS, application-level permission checks and executable cross-organisation tests are complementary controls.

## Geospatial provenance

- Preserve the original submitted location and subsequent corrected or reviewed versions.
- Record source, accuracy, capture method, timestamp and review provenance where available and approved.
- Do not silently overwrite original coordinates.
- Black-spot calculations must be reproducible from immutable/versioned input snapshots and a versioned algorithm.
- Do not use geography as a substitute for organisation membership or authorisation.

## Audit design direction

- Business changes and outbox events must commit atomically.
- Events need stable identifiers and stream sequence.
- Specify canonical bytes exactly, including encoding, field order, null representation, number representation, timestamps and hash algorithm.
- Consumers must be idempotent.
- The independent audit store must have separate administrative credentials.
- The production write path and independent audit store are outstanding.

## Deployment direction

Begin with a single-region, small-footprint deployment only after the implementation and legal gates pass. Do not introduce Kubernetes or multi-region complexity for the pilot without evidence that it is required. Production architecture must include TLS, secrets management, backup and restore, monitoring, alerting, incident response and tested access controls.

## Current decision status

The backend schema, RLS, session authentication and read-only APIs are implemented and CI-tested. The frontend/PWA, report-write workflows, verification, audit/outbox delivery, imports, analytics, exports, object storage, runtime/device qualification and production infrastructure remain outstanding.
