# SafeRoad UG — Phase 1 Architecture Baseline

**Status:** Approved planning baseline; implementation remains incremental and subject to D1 traceability  
**Applies to:** Module 1 — Road Intelligence

## Technology baseline

| Layer | Selected baseline | Notes |
|---|---|---|
| Runtime | Python 3.13 | Supported by selected Django release. |
| API/backend | Django 5.2 LTS + Django REST Framework 3.18.3 | Django pinned to 5.2.20; security support currently scheduled through April 2028. |
| Geospatial backend | GeoDjango | Spatial types and queries remain server-side. |
| Database | PostgreSQL 16 + PostGIS 3.4 | Existing target baseline; image and extension compatibility must be tested in CI. |
| PostgreSQL driver | Psycopg 3.3.10 | Binary extra used for reproducible installation. |
| Web client | React + TypeScript | Browser-first responsive PWA; not implemented yet. |
| Map rendering | MapLibre | Client map rendering; authoritative calculations remain server-side. |
| Offline operation | PWA with local queue | Conflict, retry, token and idempotency behaviour must follow D1. |
| Background processing | Celery + Redis | Add after asynchronous workloads and delivery semantics are specified. |
| File/evidence storage | S3-compatible object storage | No real evidence until privacy, retention and access controls are qualified. |
| Development | Docker Compose + GitHub Actions | Compose is for a supported workstation; Actions provides ephemeral CI, not persistent interactive development. |

Version selection is based on current upstream support information: Django lists 5.2.20 as the 5.2 LTS patch and April 2028 as its extended-support end; Django REST Framework lists compatibility with Django 5.2; Psycopg 3.3.10 is the current 3.3 release. Recheck and update security patches before each release.

## Logical components

1. Identity and organisation access — users, organisations, active memberships, role assignments and session lifecycle.
2. Incident intake — authenticated and anonymous report submission, validation, idempotency and provenance.
3. Verification workflow — independent review, decisions, reasons and immutable decision history.
4. Geospatial intelligence — validated coordinates, spatial queries, risk areas and black-spot computations.
5. Analytics and exports — policy-controlled queries, verified-only official views and export audit records.
6. Import pipeline — staged upload, validation report, explicit commit, rollback and provenance.
7. Audit subsystem — transactional outbox, canonical event encoding, tamper-evident chaining and independent retention.
8. Offline synchronisation — client queue, retry handling, server idempotency and conflict resolution.

## Data-classification boundary

The server assigns and enforces data_class values real, simulated and test. Clients cannot set or change this field. Official analytics require real classification and approved verified state. Simulated and test data remain labelled and excluded from official outputs.

## Organisation isolation

All organisation-owned resources are scoped through active user-role/membership records. Unassigned and anonymous reports are not exposed to arbitrary organisations. Database RLS, application permissions and executable cross-organisation tests are complementary controls.

## Geospatial provenance

Preserve original submitted locations and later corrections; record source, accuracy, capture method, timestamp and review provenance; never silently overwrite originals. Black-spot calculations must be reproducible from immutable/versioned input snapshots and a versioned algorithm. Geography is not an authorisation mechanism.

## Audit design

Business changes and outbox events commit atomically. Events have stable identifiers, stream ordering, the R14-01 canonical framing and explicit protocol versioning. Consumers are idempotent and tolerate at-least-once delivery. The independent audit store has separate administrative credentials and retention controls. Audit/outbox correspondence is deferred and bidirectional.

## Deployment direction

Start with a single-region, small-footprint deployment after implementation gates pass. Do not introduce Kubernetes or multi-region complexity without evidence. Production requires TLS, managed secrets, restricted DB roles, backups and tested restores, monitoring, alerting, incident response and independently reviewed access controls.

## Decision status

This is the selected engineering baseline. It does not itself establish that components are installed, configured, tested or deployed. Any conflict with D1 R13 + R14 must be resolved in the specification before implementation.
