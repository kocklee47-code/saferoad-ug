# SafeRoad UG — Security and Data-Integrity Invariants

**Status:** Requirements and partial implementation record; not a security certification.

## 1. Trust boundaries

Treat browsers, mobile devices, offline queues, uploaded files, imported spreadsheets and external integrations as untrusted. Validate all data at the server boundary. Never rely on client-supplied role, organisation, verification, data-classification or audit fields.

## 2. Identity and authentication

- Authentication uses the custom Django backend and the `UserIdentity` domain model.
- Login lookup is performed through narrow security-definer database functions owned by a non-login, non-BYPASSRLS authentication role. The application role cannot generally read all users without a valid actor context.
- Passwords use Django's password hashing framework; minimum password length is 12 characters.
- Session cookies are HttpOnly and SameSite=Lax; Secure is enabled outside DEBUG. CSRF protection is required for unsafe browser requests.
- Login failures are rate-limited through Redis using hashed IP/account keys; raw identifiers are not used as cache keys.
- Middleware validates the server-side session hash before establishing a transaction-local database actor context.
- The application sets `SET LOCAL ROLE saferoad_app`; PostgreSQL RLS remains the enforcement boundary. Context is transaction-local and fails closed when missing, malformed, expired or revoked.
- Logout revokes the current trusted database session and flushes the Django session.
- Authentication lookup functions return password hashes only to the trusted server-side application role; never expose them through API responses.

## 3. Identity and organisation authorisation

- Deny access by default.
- Require an active organisation membership and a role capability for organisation-scoped actions.
- Capabilities are stored as a JSONB array on role definitions and checked by database helper functions; membership alone does not grant report access.
- Re-check authorisation on every server request; do not trust UI visibility.
- Prevent cross-organisation reads, writes, exports and object-storage access.
- Separate administrative privileges from ordinary verification privileges.
- Anonymous intake must not create an authenticated organisation identity or expose records to an arbitrary organisation.

## 4. Verification independence

The original submitter must not verify or approve their own report. This restriction applies to normal and break-glass workflows. A break-glass path may change who can perform an otherwise permitted operation, but it must not remove the submitter/verifier separation rule. Record verifier identity, decision, reason and timestamp.

## 5. Data classification and analytics

The server assigns `real`, `simulated` or `test` classification. Clients cannot set or change this field. Official analytics require both `real` classification and an approved verified state. Exploratory or demonstration views must be labelled and isolated from official statistics. Unknown casualty values must remain distinct from deliberate zero values.

## 6. Personal and vehicle data

- Keep direct personal identifiers in a restricted data boundary separate from ordinary incident records.
- Do not store raw vehicle registration numbers in ordinary crash tables.
- Where the approved specification requires vehicle linkage, use a keyed HMAC reference with key rotation and access controls.
- Minimise collection and exposure in logs, exports, analytics and support tooling.
- Define retention, correction, access and erasure handling only after applicable legal requirements are reviewed.

## 7. Immutability and provenance

Preserve original submissions and subsequent versions rather than silently overwriting them. Preserve original location observations, evidence metadata and the exact/versioned inputs used for black-spot calculations. Corrections must be attributable, timestamped and reviewable.

## 8. Idempotency and concurrency

Idempotency must be enforced on the server and validated at commit time, not only during request parsing. Define the idempotency key scope, request fingerprint, uniqueness boundary, expiry/retention and concurrent-request behaviour. Tests must include concurrent duplicate submissions and conflicting payloads. Report-write endpoints are not yet implemented.

## 9. Database row-level security

- RLS is enabled and forced on all 24 core domain tables.
- The application role is non-login and non-BYPASSRLS; the runtime login role is a separate non-superuser member.
- RLS helper, writer and authentication owners are separate non-login, non-BYPASSRLS roles and are not table owners.
- Helper-owner SELECT policies are restricted to the trusted session, user-role and role tables.
- Capability functions derive global and organisation-scoped grants from the actor's active role assignments and role capability bundles.
- The application role has no direct domain-table DML privileges. Controlled write procedures must be added before write APIs are exposed.
- Tests execute under the restricted application role and cover cross-organisation visibility, capability denial, session expiry/revocation, replay rejection and direct-write denial.

## 10. Audit and outbox

- Business state and corresponding outbox events must commit in the same database transaction.
- Events need stable identifiers, stream ordering, canonical encoding and explicit schema versions.
- Consumers must be idempotent and tolerate at-least-once delivery.
- Hash-chain inputs must use a single fully specified canonical encoding and test vectors.
- The independent audit store must have separate administrative credentials and retention controls.
- Audit/outbox transactional production write path and independent audit-store delivery are not yet implemented.

## 11. Anonymous intake privacy

Do not expose reporter identifiers or contact details through public responses, ordinary incident endpoints, analytics, logs or exports. Anonymous submissions must remain unverified and unassigned until an authorised workflow handles them. Rate limiting, abuse controls and evidence upload protections must be designed before public intake is exposed.

## 12. Minimum security test categories

- unauthenticated and unauthorised access;
- cross-organisation isolation under real application roles;
- capability denial and least privilege;
- submitter/verifier separation, including break-glass;
- server-side data-classification enforcement;
- RLS helper privilege and search-path checks;
- idempotency under concurrent and conflicting requests;
- audit/outbox atomicity and correspondence;
- canonical audit-hash vectors and tamper detection;
- anonymous intake privacy and response minimisation;
- import validation, rollback and file handling;
- backup restoration and secrets/configuration checks.

No security claim should be made until relevant tests are executed and evidence is recorded. Current CI is a partial backend verification suite, not a penetration test or compliance assessment.
