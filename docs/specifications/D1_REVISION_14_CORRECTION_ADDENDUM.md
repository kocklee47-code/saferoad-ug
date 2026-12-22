# SafeRoad UG — Deliverable 1 Revision 14
## Canonical Correction and Implementation-Control Addendum

**Document ID:** SRUG-D1-R14-CMTR-001  
**Revision:** 14.0 — consolidated correction addendum to the complete Revision 13 baseline  
**Date:** 2026-12-22  
**Status:** CONSOLIDATED CANDIDATE — NOT APPROVED. The owner approved the six correction areas for the R14 correction/evidence-closure work; that approval did not approve this complete consolidated addendum.

## 1. Controlling document set and source limitations

This addendum is read together with the complete SafeRoad UG Deliverable 1 — Complete Core Database Model and Integrity Specification, Revision 13. Revision 13 remains the structural baseline for its 25-table inventory, relationships, constraints, RLS inventory, identity flow, report versioning, verification, black-spot provenance, audit/outbox, idempotency and open-decision register. This addendum supersedes conflicting Revision 13 text only in the six correction areas below.

The original Deliverable 1 Version 1.1 source remains unavailable. Revision 14 does not claim to reproduce or verify that missing source. The Revision 13 baseline and this addendum form the available controlled specification package.

The owner's direction authorises completion of the R14 correction and evidence-closure work for the six approved correction areas. It does not approve this complete consolidated candidate, approve Revision 13 or recover the missing Version 1.1 source. It does not represent independent external review, legal approval, institutional approval, or executed database-test evidence.

## 2. R14-01 — Canonical audit-hash byte framing

### 2.1 Problem corrected

Revision 13 described SQL NULL as a single 0x00 byte in the hash stream. That representation is ambiguous with an empty byte string and does not provide a self-delimiting encoding for arbitrary field values. Revision 14 replaces it with explicit length-prefixed binary framing.

### 2.2 Normative framing rule

For each non-NULL field, encode the field into its prescribed bytes, prefix those bytes with their byte length as an unsigned 32-bit big-endian integer (U32BE), then append the bytes.

For SQL NULL, append the reserved four-byte sentinel FF FF FF FF and no field bytes. This sentinel is not a valid non-NULL length. A non-NULL empty value is encoded as 00 00 00 00. NULL and empty are therefore distinct.

Reject a non-NULL field whose encoded byte length exceeds 0xFFFFFFFE. Do not truncate or silently coerce it. Apply the length prefix to every non-NULL field, including fixed-width binary fields.

### 2.3 Field order and byte representations

1. event_id: 16 raw UUID bytes in network byte order.
2. stream_id: UTF-8 bytes; no Unicode normalisation is performed by the hash layer. The stored identifier must already satisfy application validation.
3. sequence_number: exactly 8 bytes, unsigned big-endian; database values must be positive and within the unsigned 64-bit range.
4. previous_hash: 32 raw bytes decoded from exactly 64 lowercase hexadecimal characters.
5. actor_id: 16 raw UUID bytes, or SQL NULL.
6. executing_service: UTF-8 bytes, or SQL NULL.
7. action: UTF-8 bytes.
8. object_type: UTF-8 bytes, or SQL NULL.
9. object_id: 16 raw UUID bytes, or SQL NULL.
10. changes: UTF-8 bytes of RFC 8785 / JCS canonical JSON for the JSON value, or SQL NULL. JSON null is a non-NULL JSON value encoded as UTF-8 bytes for the four characters null.
11. created_at: UTF-8 bytes of UTC ISO-8601 timestamp with exactly three fractional-second digits and a literal Z, e.g. 2026-12-22T12:34:56.789Z.

The event hash is lowercase hexadecimal SHA-256 of the complete framed byte sequence. The genesis previous_hash is 32 zero bytes. Diagnostic fields ip_address and user_agent are excluded and must not be added without a new protocol version.

### 2.4 Reference encoder

frame(value):
- If value is SQL NULL, return FF FF FF FF.
- Otherwise encode value using the prescribed representation.
- If byte length exceeds 0xFFFFFFFE, fail.
- Return U32BE(byte_length) concatenated with encoded bytes.

preimage is the concatenation of frame(event_id), frame(stream_id), frame(sequence_number), frame(previous_hash), frame(actor_id), frame(executing_service), frame(action), frame(object_type), frame(object_id), frame(changes), and frame(created_at), in that exact order.

event_hash = lowercase_hex(SHA256(preimage)).

The implementation must have one authoritative encoder and an independently implemented test encoder.

### 2.5 Mandatory test vector

Fixture values:
- event_id: 00112233-4455-6677-8899-aabbccddeeff
- stream_id: crash:0001
- sequence_number: 7
- previous_hash: 64 zero hex characters
- actor_id: 11111111-2222-3333-4444-555555555555
- executing_service: SQL NULL
- action: report.verified
- object_type: crash_report
- object_id: aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee
- changes: JSON object {"status":"verified"}, canonical bytes exactly {"status":"verified"}
- created_at: 2026-12-22T12:34:56.789Z

Expected complete preimage hex:

0000001000112233445566778899aabbccddeeff0000000a63726173683a303030310000000800000000000000070000002000000000000000000000000000000000000000000000000000000000000000000000001011111111222233334444555555555555ffffffff0000000f7265706f72742e76657269666965640000000c63726173685f7265706f727400000010aaaaaaaabbbbccccddddeeeeeeeeeeee000000157b22737461747573223a227665726966696564227d00000018323032362d31322d32325431323a33343a35362e3738395a

Expected SHA-256:

e61a9f72aef253f7bda7f2fa94f8a17b3b6d798d5d17e0a3b7db07d1135ebcd5

Mandatory framing distinction tests:
- SQL NULL → ffffffff
- non-NULL empty byte string → 00000000
- these encodings must never compare equal.

The vector was generated from the stated fixture and framing rule. It must be independently reproduced by the production encoder and a separate test implementation before database release.

## 3. R14-02 — Least-privilege RLS helper access under FORCE ROW LEVEL SECURITY

### 3.1 Role requirements

The security_helpers_owner role is a dedicated NOLOGIN, NOBYPASSRLS role; it is not the owner of protected application tables. It receives only the minimum SELECT privileges required on session_identity, user_roles and roles. It receives no operational INSERT, UPDATE, DELETE, TRUNCATE, schema ownership or role-administration privilege. It owns only narrowly scoped identity and authorisation helper functions.

FORCE ROW LEVEL SECURITY remains enabled on protected tables. The helper owner must not bypass it.

### 3.2 Explicit helper-owner policies

Create explicit SELECT policies applying only to security_helpers_owner:

- session_identity: the helper may read only the active, non-revoked, unexpired identity row whose session_token equals the transaction-local opaque token supplied through the approved transport setting. A setting value is not itself proof of identity; the matching protected row is authoritative.
- user_roles: the helper may read only active role rows for the actor resolved from that one valid session identity.
- roles: the helper may read only role definitions referenced by those active role rows.
- No helper-owner policy grants unrestricted table scans or access to other users' identity/role rows.
- No policy grants helper-owner writes.
- Policy expressions must avoid recursive calls to the helper whose execution they authorise. Use a narrowly scoped, non-recursive predicate over the protected session row where actor identity is needed.

All object references must be schema-qualified. The design must avoid policy recursion and fail closed.

### 3.3 Function hardening

Every SECURITY DEFINER helper must use a fixed, non-writable search_path; schema-qualify referenced objects; be owned by the dedicated helper role; have PUBLIC EXECUTE revoked; grant EXECUTE only to exact required application roles; accept no caller-controlled organisation or actor identifier as an authority assertion; and fail closed for absent, expired, revoked, malformed or ambiguous session state.

Controlled-write procedures remain separately owned, subject to FORCE RLS, and independently enforce the same organisation and role predicates as the RLS policies. They must not acquire BYPASSRLS as a shortcut.

## 4. R14-03 — Commit-time idempotency fencing using the database wall clock

The idempotency row retains its unique scope/endpoint/key boundary, request hash, state, owner token, monotonically increasing fencing_generation, lease expiry and stored response.

1. Claim/takeover occurs under a row lock. A new owner receives a cryptographically random owner token and a strictly incremented fencing generation.
2. Before business mutation, the transaction locks and re-reads the idempotency row and validates request hash, owner token, generation, state and lease.
3. Lease validity uses PostgreSQL clock_timestamp(), not now() or transaction_timestamp(), because those transaction-stable timestamps do not advance while a transaction remains open.
4. Business mutation, audit/outbox event and idempotency finalisation are atomic when database-local.
5. A deferred constraint trigger runs at commit and re-locks/re-reads the authoritative idempotency row. It validates that the row still identifies the same owner token and fencing generation, remains in the permitted state, and lease_expires_at > clock_timestamp() at the deferred check.
6. If any validation fails, the transaction aborts and all business mutations in that transaction roll back.
7. Lease renewal is compare-and-swap on both owner token and fencing generation and uses database time.
8. A stale worker must never commit a business side effect after its lease has expired or a newer fencing generation has taken ownership.

The implementation must account for PostgreSQL row-lock ordering and deferred-trigger behaviour. Tests must prove the race, not merely test a helper function in isolation.

## 5. R14-04 — Deferred, bidirectional audit_log / audit_outbox correspondence

For every logical audit event, exactly one audit_log row and exactly one audit_outbox row must exist at commit. They must be written in the same business transaction.

Deferred constraint triggers must be installed on both tables:
- An inserted or changed audit_log row must have exactly one matching audit_outbox row at commit.
- An inserted or changed audit_outbox row must have exactly one matching audit_log row at commit.
- Operational roles cannot delete either counterpart. Any privileged maintenance path must be separately authorised and audited and cannot permit a committed unmatched event.
- Uniqueness constraints on event_id and (stream_id, sequence_number) remain in force on both tables.

The trigger must compare using NULL-safe equality: event_id, stream_id, sequence_number, actor identity, executing service, action, object type, object ID, changes payload and event creation timestamp.

The outbox payload must equal the defined canonical projection of the corresponding audit-log event. The hash must be computed from that same projection and the R14-01 framing protocol. Reject missing or duplicate counterparts, mismatched fields, mismatched payloads and attempted mutation of hashed fields.

The trigger is deferred so counterpart rows may be inserted in either order within one transaction, but neither may commit alone.

## 6. R14-05 — Privacy-safe anonymous intake scope

Do not derive or persist an anonymous scope identifier from a stable client fingerprint, IP address, user-agent, device identifier or other cross-session tracking value. Raw IP addresses and persistent fingerprints must not be stored as the idempotency scope key or as a hidden substitute.

Required mechanism:
- Generate a cryptographically random opaque token with at least 256 bits of entropy for an anonymous intake session.
- The token is a short-lived bearer capability used only to scope anonymous intake retries and idempotency. It is not a user identity and must not be used for analytics, advertising, device recognition or cross-session tracking.
- Store only a keyed digest or cryptographic hash of the token in the protected server-side scope record; never log the raw token.
- Transmit only over TLS using a Secure, HttpOnly, SameSite cookie or an equivalently protected PWA channel. Do not expose it in URLs, referrers or ordinary logs.
- Apply expiry, revocation and cleanup. Expiry must be short and configurable; the initial engineering default is 24 hours, subject to privacy/legal review. Expiry of the token does not delete the incident report or its lawful provenance.
- Rotate after expiry or suspected compromise. Rate-limit anonymous intake without retaining a stable fingerprint.
- Anonymous reports remain unassigned and unverified until authorised assignment and verification. Public responses must not disclose enumerable report identifiers or reporter metadata.

The token mechanism must support safe retries and offline queue synchronisation without creating a durable cross-session identity.

## 7. R14-06 — Executable PostgreSQL organisation-isolation tests

Security-critical RLS tests must execute against a real supported PostgreSQL instance with PostGIS installed and migrations applied. SQLite, mocked repositories, ORM-only permission tests and superuser sessions do not satisfy this requirement.

Tests must connect using actual application roles and a separate non-owner test actor. A privileged setup role may create roles and fixtures, but every security assertion must execute after SET ROLE or reconnect as the constrained role.

Minimum test matrix:
1. Organisation A cannot SELECT Organisation B crash reports, parties, casualties, evidence, versions, verification events, imports or sensitive exports.
2. Organisation A cannot INSERT a record assigned to Organisation B.
3. Organisation A cannot UPDATE or DELETE Organisation B records, including attempts to alter organisation_id.
4. Joins, subqueries, aggregates, pagination, exports and background/service queries do not leak cross-organisation rows.
5. Unassigned/anonymous reports are invisible to ordinary organisation users and visible only to explicit unassigned/global privileges.
6. Multi-organisation black-spot run metadata does not expose another organisation's input records.
7. security_helpers_owner can resolve only the current actor's valid identity and active role rows, cannot enumerate other identities, and cannot write protected data.
8. Expired, revoked, absent and malformed session tokens fail closed.
9. FORCE RLS remains effective for table owners and application roles; no application role has BYPASSRLS.
10. Submitter/verifier separation remains enforced, including privileged and break-glass paths.
11. Idempotency lease expiry during an open business transaction causes commit failure and complete rollback.
12. Audit/outbox missing counterpart, duplicate counterpart and payload mismatch each fail at commit.
13. Simulated/test records cannot enter official analytics or black-spot inputs.
14. Direct DML against immutable originals, versions, completed black-spot inputs and append-only audit structures is denied.

Each test must assert returned rows and absence of unintended side effects, include negative cases, and verify rollback.

## 8. Mandatory test evidence and release gate

The suite must include an independently implemented audit-hash encoder reproducing the R14-01 vector; NULL-versus-empty framing tests; PostgreSQL role/policy tests under FORCE RLS; concurrent idempotency takeover and commit-time expiry race tests; deferred bidirectional audit/outbox correspondence tests; and anonymous-token expiry, rotation, retry and log-redaction tests.

Record PostgreSQL/PostGIS versions, migration revision, role grants, commands, test output and commit SHA. A passing unit test is not a substitute for database integration evidence. A CI green check is evidence only for code and environment actually executed.

**Execution status at document creation: NOT EXECUTED.** The repository did not yet contain a backend, migrations or PostgreSQL test suite. No database security or deployment-readiness claim is made.

## 9. Black-spot hash protocol reconciliation

Revision 13's black-spot input-set hash and the later V3 PostgreSQL JSONB exact-text protocol are not assumed equivalent. The V3 protocol and exact test vector must be separately identified, frozen and tested before black-spot implementation. Do not silently reuse the audit-event framing rule for black-spot inputs or claim earlier vectors match V3. Keep input-set reproducibility distinct from calculation reproducibility.

## 10. Preserved requirements

All non-conflicting Revision 13 requirements remain in force: server-controlled data_class and verified-real-only official analytics; absolute submitter/verifier separation; immutable original locations and versioned material snapshots; organisation isolation on every access path; no automatic duplicate merging; restricted anonymous/unassigned intake; casualty-state semantics; black-spot input provenance and completed-run immutability; transactional outbox and independent append-only audit destination; HMAC vehicle-registration references with no raw registration values in ordinary crash records; separately audited legal-erasure exceptions; independent privileged-access monitoring and acknowledgement that one-person control does not provide genuine dual control; unchanged Phase 1 boundaries.

## 11. Open decisions retained

Do not fabricate the following: original Version 1.1 source verification; domain-controlled vocabularies and role codes; legal retention, erasure, lawful basis and legal-hold rules; concrete independent dual-administration arrangements; production channels permitted to create data_class = real; analyst visibility of under-review records and any Importer role; actor-assertion cryptographic library and key distribution; domain rules for casualty rows while not_assessed.

Where an open decision blocks a feature, keep that feature disabled or out of scope until resolved. The 24-hour anonymous-token TTL is an engineering default only, not a legal retention determination.

## 12. Approval and implementation disposition

The owner explicitly stated on 2026-12-22: "I've approved everything and authorized you to accomplish everything necessary..." This is recorded as owner approval of the pending SafeRoad UG proposals and this R14 correction package for the implementation baseline.

This approval does not constitute independent external review, legal advice, institutional permission, or evidence that PostgreSQL tests have passed. Implementation may proceed against the controlled Revision 13 + Revision 14 package while open legal/domain decisions remain gated. No real crash or personal data may be used before required legal and security controls are implemented and separately qualified.

**End of Revision 14 correction and implementation-control addendum.**
