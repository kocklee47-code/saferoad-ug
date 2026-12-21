# SafeRoad UG — Security and Data-Integrity Invariants

**Status:** Requirements baseline for traceability; not a security certification.

## 1. Trust boundaries

Treat browsers, mobile devices, offline queues, uploaded files, imported spreadsheets and external integrations as untrusted. Validate all data at the server boundary. Never rely on client-supplied role, organisation, verification, data-classification or audit fields.

## 2. Identity and authorisation

- Deny access by default.
- Require an active organisation membership and role for organisation-scoped actions.
- Re-check authorisation on every server request; do not trust UI visibility.
- Prevent cross-organisation reads, writes, exports and object-storage access.
- Separate administrative privileges from ordinary verification privileges.
- Record privileged actions and access-control changes.
- Anonymous intake must not create an authenticated organisation identity or expose records to an arbitrary organisation.

## 3. Verification independence

The original submitter must not verify or approve their own report. This restriction applies to normal and break-glass workflows. A break-glass path may change who can perform an otherwise permitted operation, but it must not remove the submitter/verifier separation rule. Record verifier identity, decision, reason and timestamp.

## 4. Data classification and analytics

The server assigns `real`, `simulated` or `test` classification. Clients cannot set or change this field. Official analytics require both `real` classification and an approved verified state. Exploratory or demonstration views must be labelled and isolated from official statistics. Unknown casualty values must remain distinct from deliberate zero values.

## 5. Personal and vehicle data

- Keep direct personal identifiers in a restricted data boundary separate from ordinary incident records.
- Do not store raw vehicle registration numbers in ordinary crash tables.
- Where the approved specification requires vehicle linkage, use a keyed HMAC reference with key rotation and access controls.
- Minimise collection and exposure in logs, exports, analytics and support tooling.
- Define retention, correction, access and erasure handling only after applicable legal requirements are reviewed.

## 6. Immutability and provenance

Preserve original submissions and subsequent versions rather than silently overwriting them. Preserve original location observations, evidence metadata and the exact/versioned inputs used for black-spot calculations. Corrections must be attributable, timestamped and reviewable.

## 7. Idempotency and concurrency

Idempotency must be enforced on the server and validated at commit time, not only during request parsing. Define the idempotency key scope, request fingerprint, uniqueness boundary, expiry/retention and concurrent-request behaviour. Tests must include concurrent duplicate submissions and conflicting payloads.

## 8. Audit and outbox

- Persist business state and its outbox event in the same database transaction.
- Give each event a stable identifier and stream sequence.
- Specify canonical bytes exactly, including encoding, field order, null representation, number representation, timestamps and hash algorithm.
- Verify event-to-outbox correspondence and detect missing or duplicate events.
- Use an independently administered append-only audit store with separate credentials.
- Treat hash chains as tamper-evidence, not as proof against an administrator who controls both the source and verification keys.

## 9. Database row-level security

RLS helper functions must have carefully restricted ownership, schema qualification, search paths and execution grants. Application roles must not be able to bypass tenant policies. Tests must execute under realistic non-owner roles and prove isolation for reads, writes, updates, deletes and joins.

## 10. Anonymous intake privacy

Do not expose reporter identifiers or contact details through public responses, ordinary incident endpoints, analytics, logs or exports. Anonymous submissions must remain unverified and unassigned until an authorised workflow handles them. Rate limiting, abuse controls and evidence upload protections must be designed before public intake is exposed.

## 11. Minimum security test categories

- unauthenticated and unauthorised access;
- cross-organisation isolation under real application roles;
- submitter/verifier separation, including break-glass;
- server-side data-classification enforcement;
- official analytics exclusion of simulated and test records;
- RLS helper privilege and search-path checks;
- idempotency under concurrent and conflicting requests;
- audit/outbox atomicity and correspondence;
- canonical audit-hash vectors and tamper detection;
- anonymous intake privacy and response minimisation;
- import validation, rollback and file handling;
- backup restoration and secrets/configuration checks.

No security claim should be made until relevant tests are executed and evidence is recorded. This document is a requirements baseline, not proof of implementation or compliance.
