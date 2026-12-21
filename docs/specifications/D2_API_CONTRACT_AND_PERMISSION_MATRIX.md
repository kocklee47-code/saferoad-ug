# D2 — API Contract and Permission Matrix

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved scope; implementation contract baseline  
**Applies to:** Phase 1 Road Intelligence

## 1. API principles

- REST/JSON over HTTPS; version all public routes under /api/v1.
- Server-side validation and authorisation are authoritative. UI hiding is never security.
- Every organisation-owned request is scoped to active user_roles membership and the requested organisation context.
- Anonymous intake is a narrow unauthenticated exception; it cannot read or enumerate reports.
- Clients cannot set verification state, organisation authority, data_class, audit fields or server-generated identifiers.
- Responses must minimise personal and sensitive data.
- Stable pagination, filtering and ordering; enforce maximum page size.
- All timestamps are UTC ISO-8601 with explicit Z suffix.
- Return machine-readable errors with a request correlation ID.

## 2. Authentication and actor context

Authenticated requests establish a trusted actor context through the approved signed assertion and protected session_identity flow in D1. The client-provided organisation selector is a requested scope, not proof of membership. The server resolves active roles and permitted organisations on every request.

Service identities use the same trusted-actor mechanism and are subject to the same organisation policies. Expired, revoked or invalid identity context fails closed.

## 3. Permission evaluation

Permission is the intersection of:
1. authenticated actor status;
2. active role grants;
3. organisation membership;
4. resource ownership/scope;
5. action-specific capability;
6. workflow state;
7. separation-of-duties restrictions.

A global privilege must be explicit and must not be inferred from a global-looking role name. Unassigned reports require a separate explicit capability. Verification always checks actor_id != reporter_id.

## 4. Request integrity

- Mutating endpoints accept an Idempotency-Key and bind it to actor/anonymous scope, endpoint and request hash.
- Reuse with identical request content returns the stored result; reuse with different content returns HTTP 409.
- Material report updates require an expected version (If-Match or explicit version field). Stale updates return HTTP 409 or 412 and never overwrite newer data.
- Server-generated data classification and audit fields are ignored/rejected if supplied by clients.
- Duplicate detection returns suggestions; it never silently merges records.
- Bulk imports use staged validation and explicit commit; no partial commit on invalid batch.

## 5. Response and error contract

Success responses use resource representations with stable IDs, version, timestamps and permitted fields. List responses include results and pagination metadata. Errors use a stable shape with code, safe message, request_id and optional field_errors. Do not expose stack traces, SQL, internal paths, credentials, raw assertion tokens or other organisations' identifiers.

Required status handling:
- 200/201/202 for successful read/create/accepted asynchronous work;
- 204 for successful no-content operations;
- 400 for malformed or invalid input;
- 401 for missing/invalid authentication;
- 403 for authenticated but unauthorised action;
- 404 where resource absence or scope denial must not disclose existence;
- 409 for idempotency conflict, stale version or invalid state transition;
- 413 for oversized uploads;
- 422 for semantically invalid import rows where a structured validation response is returned;
- 429 for rate limits;
- 503 for temporary dependency unavailability.

## 6. Data exposure classes

- Public: health and deliberately public static information only.
- Authenticated: ordinary organisation-scoped operational data.
- Restricted: personal data, evidence, sensitive exports, audit administration and privileged identity data.
- Internal: test fixtures, simulated records, diagnostics and system metadata.

No public statistics portal is included in Phase 1. Official analytics require real + verified records.

## 7. Approval and open decisions

This consolidation preserves the previously owner-approved D2 scope. Exact role codes, retention, lawful basis, production identity provider and external institutional access remain governed by D1/D5/D6/D9 open-decision registers. Do not invent institutional API clients or grant data access before written authority.
