# SafeRoad UG — Phase 1 Architecture Baseline

**Status:** Provisional planning baseline; not an implementation authorisation  
**Applies to:** Module 1 — Road Intelligence

## Proposed technology baseline

| Layer | Proposed technology | Notes |
|---|---|---|
| API/backend | Django 5 + Django REST Framework | Version pinning and compatibility must be verified before implementation. |
| Geospatial backend | GeoDjango | Use PostGIS-backed spatial types and queries. |
| Database | PostgreSQL 16 + PostGIS 3.4 | Final versions and supported deployment image must be verified. |
| Web client | React + TypeScript | Responsive browser-first application. |
| Map rendering | MapLibre | Client map rendering; authoritative spatial calculations remain server-side. |
| Offline operation | Progressive Web App with a local queue | Define conflict, retry, idempotency and data-retention rules before implementation. |
| Background processing | Celery + Redis | Introduce only where asynchronous workloads require it. |
| File/evidence storage | S3-compatible object storage | No real evidence files until privacy, retention and access controls are approved. |
| Local development | Docker Compose | Requires a supported workstation or remote development environment. |

This is a proposed architecture, not evidence that any of these components are installed, configured, tested or deployed.

## Logical components

1. **Identity and organisation access** — users, organisations, active memberships, role assignments and session lifecycle.
2. **Incident intake** — authenticated and anonymous report submission, validation, idempotency and provenance.
3. **Verification workflow** — independent review, decisions, reasons and immutable decision history.
4. **Geospatial intelligence** — validated coordinates, spatial queries, risk areas and black-spot computations.
5. **Analytics and exports** — policy-controlled queries, verified-only official views and export audit records.
6. **Import pipeline** — staged upload, validation report, explicit commit, rollback and provenance.
7. **Audit subsystem** — transactional outbox, canonical event encoding, tamper-evident chaining and independent retention.
8. **Offline synchronisation** — client queue, retry handling, server idempotency and conflict resolution.

## Data-classification boundary

The server must assign and enforce `data_class` values such as `real`, `simulated` and `test`. The browser must never be trusted to assert that a record is real. Official analytics must require both real classification and an approved verified state. Simulated and test data must remain visibly labelled and excluded from official outputs.

## Organisation isolation

All organisation-owned resources must be scoped through active user-role or membership records. Unassigned and anonymous reports must not be exposed to arbitrary organisations. Database-level row security, application-level permission checks and executable cross-organisation tests are complementary controls; none should be treated as a substitute for the others.

## Geospatial provenance

- Preserve the original submitted location and subsequent corrected or reviewed versions.
- Record source, accuracy, capture method, timestamp and review provenance where available and approved.
- Do not silently overwrite original coordinates.
- Black-spot calculations must be reproducible from immutable/versioned input snapshots and a versioned algorithm.
- Do not use geography as a substitute for organisation membership or authorisation.

## Audit design direction

- Business changes and corresponding outbox events must commit atomically.
- Events need stable identifiers, stream ordering, canonical encoding and explicit schema versions.
- Consumers must be idempotent and tolerate at-least-once delivery.
- Hash-chain inputs must use a single fully specified canonical encoding and test vectors.
- The independent audit store must have separate administrative credentials and retention controls.
- Audit/outbox correspondence must be testable, including missing, duplicated and reordered events.

## Deployment direction

Begin with a single-region, small-footprint deployment once the implementation gates are passed. Do not introduce Kubernetes or multi-region complexity for the pilot without evidence that it is required. Production architecture must include TLS, secrets management, backup and restore, monitoring, alerting, incident response and tested access controls.

## Decision status

This document records a provisional architecture baseline for planning and traceability. It does not approve D1 R14, approve D2, authorise implementation of gated database features, authorise production deployment or authorise processing real data. Any conflict with the approved D1 specification must be resolved in the specification before implementation.
