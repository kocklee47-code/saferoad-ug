# SafeRoad UG — Phase 1 Architecture Baseline

**Status:** Provisional architecture; backend foundation and first web workspace are partially implemented and CI-verified. This is not a production authorisation.

## Technology baseline

| Layer | Technology | Current state |
|---|---|---|
| API/backend | Django 5.2 + Django REST Framework | Service foundation, authentication, report read/create and MAYA gateway implemented |
| Geospatial backend | GeoDjango | Configured |
| Database | PostgreSQL 16 + PostGIS 3.4 | Migrations, RLS and controlled report-write path CI-tested |
| Web client | Django-served HTML/CSS/JavaScript | Initial responsive workspace implemented; not a complete PWA |
| Map rendering | MapLibre | Not implemented |
| Offline operation | Progressive Web App with local queue | Not implemented |
| Background processing | Celery + Redis | Redis cache configured; Celery workflows not implemented |
| File/evidence storage | S3-compatible object storage | Not configured |
| Development | Docker Compose and Codespaces devcontainer | Configuration committed; Codespace not yet launched |

## Logical components

1. **Identity and organisation access** — users, organisations, active memberships, role assignments, capability bundles and session lifecycle.
2. **Incident intake** — authenticated report submission, validation, idempotency and provenance. Anonymous public intake remains unimplemented.
3. **Verification workflow** — independent review, decisions, reasons and immutable decision history.
4. **Geospatial intelligence** — validated coordinates, spatial queries, risk areas and black-spot computations.
5. **Analytics and exports** — policy-controlled queries, verified-only official views and export audit records.
6. **Import pipeline** — staged upload, validation report, explicit commit, rollback and provenance.
7. **Audit subsystem** — transactional outbox, canonical event encoding, tamper-evident chaining and independent retention.
8. **Offline synchronisation** — client queue, retry handling, server idempotency and conflict resolution.
9. **MAYA assistant** — an optional authenticated server-side integration. The chat gateway receives only text/history and does not grant MAYA database or report access.

## Authentication and database context

The application validates the server-side Django session before establishing transaction-local PostgreSQL actor context. The middleware switches to the restricted application role, establishes a short-lived trusted actor context and fails closed if the session is invalid. Login is CSRF-protected and rate-limited through Redis. Report creation uses a controlled database procedure and an idempotency fence checked at transaction commit.

## Data-classification boundary

The server assigns `real`, `simulated` or `test` classification. The browser must never be trusted to assert that a record is real. Official analytics must require both real classification and an approved verified state. Simulated and test data must remain visibly labelled and excluded from official outputs.

## Organisation isolation

All organisation-owned resources must be scoped through active user-role records and explicit capabilities. Unassigned and anonymous reports must not be exposed to arbitrary organisations. Database-level RLS, application-level permission checks and executable cross-organisation tests are complementary controls.

## Geospatial provenance

- Preserve the original submitted location and subsequent corrected or reviewed versions.
- Record source, accuracy, capture method, timestamp and review provenance where available and approved.
- Do not silently overwrite original coordinates.
- Black-spot calculations must be reproducible from immutable/versioned input snapshots and a versioned algorithm.
- Do not use geography as a substitute for organisation membership or authorisation.

## Audit design direction

- Report, version, original location, audit log, outbox event and idempotency response commit atomically in the controlled create path.
- Events need stable identifiers and stream sequence.
- Canonical bytes are specified and implemented in the R14 hash utility.
- Consumers must be idempotent.
- The independent audit store must have separate administrative credentials.
- Independent outbox delivery/retention operations remain outstanding.

## MAYA integration boundary

SafeRoad calls the separate MAYA service server-to-server after user authentication. The provider key and shared service token remain server-side. Only chat text and short history are forwarded. The assistant cannot query SafeRoad data or perform report verification. Service URL/token configuration and upstream service deployment are still required before live chat works.

## Deployment direction

Begin with a single-region, small-footprint deployment only after the implementation and legal gates pass. Do not introduce Kubernetes or multi-region complexity for the pilot without evidence that it is required. Production architecture must include TLS, secrets management, backup and restore, monitoring, alerting, incident response and tested access controls.

## Current decision status

The backend schema, RLS, session authentication, report creation and initial web shell are implemented in source. Verification, offline PWA, evidence, imports, analytics, exports, object storage, MAYA runtime configuration, browser/device qualification and production infrastructure remain outstanding.
