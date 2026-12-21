# D4 — API Structure and Endpoint Inventory

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved scope; endpoint inventory baseline  
**Prefix:** /api/v1

This is a route inventory. Each endpoint must still be implemented and tested against D1–D3 and D5. An endpoint appearing here does not mean it exists in the current code.

## 1. Health

- GET /health/live/ — process liveness; no dependency details.
- GET /health/ready/ — dependency readiness; safe operational status only.

Health routes are outside the versioned domain API.

## 2. Identity and organisation context

- POST /api/v1/auth/session — establish trusted actor context from a validated assertion.
- DELETE /api/v1/auth/session — revoke current session.
- GET /api/v1/me — current actor and permitted organisation contexts.
- GET /api/v1/organisations — only organisations visible to the actor.
- GET /api/v1/organisations/{organisation_id}/roles — permitted role context only.

Do not expose assertion tokens or session secrets in responses.

## 3. Incident reporting

- POST /api/v1/reports — authenticated report creation.
- POST /api/v1/public/reports — restricted anonymous intake.
- GET /api/v1/reports — organisation-scoped list with filters and pagination.
- GET /api/v1/reports/{report_id} — scoped detail.
- PATCH /api/v1/reports/{report_id} — controlled material update with expected version.
- GET /api/v1/reports/{report_id}/versions — permitted version history.
- GET /api/v1/reports/{report_id}/locations — original location and authorised correction history.
- POST /api/v1/reports/{report_id}/location-corrections — append a reasoned correction.
- POST /api/v1/reports/{report_id}/duplicate-suggestions — create a suggestion; no automatic merge.

## 4. Verification

- POST /api/v1/reports/{report_id}/review — enter/assign review under role rules.
- POST /api/v1/reports/{report_id}/verify — controlled verification.
- POST /api/v1/reports/{report_id}/reject — controlled rejection with reason.
- POST /api/v1/reports/{report_id}/mark-duplicate — explicit reviewed duplicate decision.
- GET /api/v1/verification-queue — only assigned/permitted records.

Every write validates submitter/verifier separation and report version.

## 5. Evidence

- POST /api/v1/reports/{report_id}/evidence — restricted upload initiation.
- GET /api/v1/reports/{report_id}/evidence — scoped metadata.
- GET /api/v1/evidence/{evidence_id}/download — short-lived authorised retrieval only.
- POST /api/v1/evidence/{evidence_id}/review — quarantine/scan disposition.

## 6. Imports and exports

- POST /api/v1/imports — create staged batch.
- POST /api/v1/imports/{batch_id}/validate — validate and produce row-level report.
- POST /api/v1/imports/{batch_id}/commit — authorised atomic commit.
- GET /api/v1/imports/{batch_id} — scoped batch status.
- POST /api/v1/exports — request a scoped export.
- GET /api/v1/exports/{export_id} — request status and permitted download metadata.

## 7. Maps and analytics

- GET /api/v1/analytics/summary — verified-real-only official aggregate.
- GET /api/v1/analytics/trends — time series with safe aggregation.
- GET /api/v1/map/incidents — permission-filtered map features.
- POST /api/v1/black-spot-runs — request an authorised reproducible run.
- GET /api/v1/black-spot-runs — permitted run metadata.
- GET /api/v1/black-spot-runs/{run_id} — run metadata and authorised outputs.

Input-level visibility follows underlying report organisation access, not mere membership in a multi-organisation run.

## 8. Administration and audit

- GET /api/v1/admin/users — restricted user administration.
- POST /api/v1/admin/role-grants — controlled role grant/revoke.
- GET /api/v1/audit/events — restricted, audited audit access.
- GET /api/v1/data-subject-requests — restricted request queue.
- POST /api/v1/data-subject-requests — submit/record a data-subject request.

## 9. Endpoint-wide requirements

All routes enforce D2 contract, D5 capabilities, D6 protections and D1 integrity. Use idempotency for mutating operations, pagination limits for collections, safe errors, correlation IDs, explicit audit, request validation and server-controlled data classification. No route exposes unrestricted cross-organisation data.
