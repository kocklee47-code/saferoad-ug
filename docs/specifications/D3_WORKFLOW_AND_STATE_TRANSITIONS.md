# D3 — Workflow and State Transitions

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved scope; workflow implementation baseline

## 1. Incident report lifecycle

Core verification states:
- unverified — newly submitted and not yet reviewed;
- under_review — assigned to an authorised review process;
- verified — independently checked and accepted;
- rejected — reviewed and rejected with reason;
- duplicate — marked as a duplicate candidate/record through an authorised decision.

Only controlled server procedures may change verification state. Every transition records actor, role/organisation context, report version, reason and timestamp. A submitter cannot verify their own report, including break-glass. Duplicate relationships are suggestions or explicit reviewed links; records are never automatically merged.

## 2. Report creation and material versioning

Creation atomically records the report, exactly one original-location record (which may contain NULL location), version-1 full snapshot and corresponding audit/outbox event. Material changes lock the parent report, apply the change, increment version, write a complete snapshot and update the current version in one transaction.

Original submissions, original location and historical snapshots are immutable under ordinary and break-glass operational roles. Legal-erasure exceptions use separately audited procedures.

## 3. Casualty assessment

The four meanings are fixed:
- confirmed_none: explicitly assessed zero; exactly zero casualty rows;
- recorded: at least one casualty row;
- unknown: incomplete information; any row count;
- not_assessed: default, never interpreted as zero; any row count.

Casualty row changes and assessment-state changes use a parent-row lock and deferred commit-time consistency validation.

## 4. Location workflow

Preserve the first submitted location, source, accuracy and capture time. Corrections append a correction record with previous/new value, reason, actor and timestamp. The working location may change; the original must not. Location accuracy is not fabricated when unknown.

## 5. Offline submission and synchronisation

Offline clients maintain a local pending queue with client-generated idempotency keys. The server remains authoritative for IDs, data_class, organisation, verification, versions and audit. Retries are safe and deterministic. Conflicts return a resolvable response; the client must not silently overwrite a newer server version. Anonymous intake uses the short-lived opaque token in D1 R14, not a device fingerprint.

## 6. Evidence and import workflow

Evidence uploads are quarantined until type/size validation and malware scanning complete. Evidence access is restricted by the parent report and audit rules.

Imports progress through staged → validated or rejected → committed. A commit requires an explicit authorised action and atomic batch semantics. Invalid rows produce a validation report; a failed commit rolls back. Re-imports are idempotent and organisation consistency is enforced.

## 7. Black-spot workflow

A run records methodology version, cutoff, parameters, input set and reproducibility metadata. Only real + verified reports are eligible. Input records are immutable snapshots. Multi-organisation run metadata does not grant input-level access to other organisations. Completed runs and inputs cannot be edited or deleted through operational paths.

## 8. Analytics and export workflow

Official analytics include only real + verified records. Exploratory and simulated views are separately labelled and cannot be represented as official statistics. Sensitive exports require a purpose, scope, approval and audit record. Unknown casualty values remain distinct from deliberate zero.

## 9. Workflow invariants

Every transition is authorised server-side, version-aware, audited, idempotent where applicable and covered by negative tests. No workflow permits self-verification, client-side data-class escalation, cross-organisation access or automatic duplicate merging.
