# SafeRoad UG — Project Status

**Status date:** 2026-12-22  
**Repository:** kocklee47-code/saferoad-ug  
**Working branch:** work/foundation-and-readiness  
**Default branch:** main (preserved)

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is not government-approved, government-operated, partnered with an institution, or authorised for official data collection.

## Verified repository state

- Work is isolated on work/foundation-and-readiness; main remains unchanged.
- Complete D1 Revision 13 baseline, D1 Revision 14 correction addendum and D2–D10 implementation consolidations are committed.
- Django/GeoDjango service foundation, initial domain model definitions and initial database migration are committed.
- R14-01 audit-hash encoder and vehicle-registration HMAC reference utility are implemented with tests.
- Docker Compose, Codespaces devcontainer, Dependabot and GitHub Actions PostgreSQL/PostGIS CI are configured.
- CI run 50924105482 passed 18 tests, applied the committed initial migration, ran Django checks and reported no model changes.
- A newer CI run for additional import, session, black-spot and data-subject/export models is pending.

## Delivery status

| Area | Status | Meaning |
|---|---|---|
| D1–D10 specifications | Owner-approved scope and implementation consolidations committed | D2–D10 are implementation consolidations, not verbatim recovery of every earlier chat draft. Legal/domain decisions remain open. |
| Synthetic demonstrator | v1.2.1 previously verified, 603/603 checks | Browser-side demo only; not production software. |
| Backend service | Implemented in source | Django/GeoDjango settings, health probes and container setup. |
| Initial domain schema | CI-tested | Organisations, users, roles/grants, reports, locations, versions, verification, parties/casualties, evidence, audit/outbox and idempotency. |
| Database migration | CI-tested | Initial migration applied successfully on PostgreSQL/PostGIS. |
| Audit integrity | CI-tested | R14 canonical SHA-256 vector, NULL-vs-empty framing and vehicle-reference HMAC tests passed. |
| Additional domain models | Implemented in source; CI pending | Import batches, session/JTI, audit allocator, black-spot runs/inputs, data-subject requests and sensitive exports. |
| RLS and controlled procedures | Not implemented | Tenant policies, helper functions, immutable triggers, idempotency fencing and deferred audit/outbox equality remain. |
| Interactive development environment | Configured; owner launch required | Codespaces devcontainer committed; actual Codespace not yet created or runtime-tested. |
| Production deployment | Not ready | No complete domain API, RLS qualification, operational infrastructure or pilot authorisation. |

## Phase 1 scope

Structured incident reporting and provenance; offline-capable reporting and synchronisation; verification and rejection; duplicate suggestions without automatic merging; geospatial risk mapping and black-spot analysis; dashboards and controlled exports; import validation and rollback; organisation-scoped access and auditable operations; data quality, backup and security.

Excluded from initial scope: camera AI, driver monitoring, fines/payments, mandatory native Android, USSD, public statistics portal and punitive enforcement.

## Integrity requirements

1. Server-controlled data classification; only real + verified records enter official analytics.
2. Submitter cannot verify own report, including break-glass.
3. Organisation access derives from active memberships/roles, not geography.
4. Preserve original submissions, locations and material snapshots.
5. Business changes and outbox events commit atomically; independent audit retention is separately administered.
6. Anonymous intake uses a short-lived random opaque token, not persistent fingerprint or IP-derived identity.
7. Raw vehicle registration numbers do not appear in ordinary crash tables or routine exports.
8. No automatic duplicate merging.

## Current blockers

- Additional model migration and tests are pending CI.
- RLS, identity/session trust procedures, controlled writes, report APIs and audit persistence remain to be implemented.
- Codespaces configuration is committed but the owner must launch the Codespace from GitHub UI.
- Legal basis, controller/processor allocation, retention, institutional agreements and independent oversight remain unresolved.
- No real crash or personal data may be used before legal, security and governance controls are implemented and separately qualified.

## Evidence standard

Distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. CI results apply only to the exact commit and environment tested.

## Change control

Continue on the working branch. Preserve main until code and checks are reviewed. No spending, real data, institutional commitments or production deployment without required separate authorisation and release qualification.
