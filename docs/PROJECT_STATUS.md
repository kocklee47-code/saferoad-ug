# SafeRoad UG — Project Status

**Status date:** 2026-12-22  
**Repository:** kocklee47-code/saferoad-ug  
**Working branch:** work/foundation-and-readiness  
**Default branch:** main (preserved)

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is intended to support structured crash reporting, data verification, road-risk analysis and evidence-based decision-making. It is not government-approved, government-operated, partnered with an institution, or authorised for official data collection.

## Verified repository state

- Work is isolated on work/foundation-and-readiness; main remains unchanged.
- Complete D1 Revision 13 baseline and D1 Revision 14 correction addendum are committed.
- D2–D10 implementation consolidations and specification register are committed.
- Django/GeoDjango service foundation, R14 audit-hash encoder/tests, Docker Compose, Codespaces devcontainer and GitHub Actions CI are committed.
- CI run 50921981977 completed successfully for the earlier service-foundation revision. A later run including the R14 hash utility was queued at last inspection; its result is not yet verified.

## Delivery status

| Area | Status | Meaning |
|---|---|---|
| D1–D10 specification set | Owner-approved scope and implementation consolidations committed | D2–D10 files consolidate previously approved scope; not verbatim recovery of every chat draft. Open legal/domain decisions remain open. |
| Synthetic demonstrator | v1.2.1 previously verified, 603/603 checks | Browser-side demo only; not production software. |
| Backend foundation | Implemented in source | Django project, health probes, R14-01 hash utility and tests. No domain API yet. |
| CI | Configured; initial run passed | One initial CI run passed before later hash utility additions; later full run pending verification. |
| Interactive development environment | Configured; owner launch required | Codespaces devcontainer committed; actual Codespace not yet launched. |
| Domain implementation | Not complete | Database models/migrations, RLS procedures, reporting, verification, offline sync, evidence, imports and analytics remain. |
| Production deployment | Not ready | No production infrastructure, security qualification or pilot authorisation. |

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

- Domain models, migrations, API endpoints and security-definer/RLS procedures remain to be implemented.
- Codespaces configuration is committed but the owner must launch the Codespace from GitHub UI.
- PostgreSQL RLS, audit/outbox, idempotency, anonymous-intake and isolation tests have not yet been executed.
- Legal basis, controller/processor allocation, retention, institutional agreements and independent oversight remain unresolved.
- No real crash or personal data may be used before legal, security and governance controls are implemented and separately qualified.

## Evidence standard

Distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. CI results apply only to the exact commit and environment tested.

## Change control

Continue on the working branch. Preserve main until changes and checks are reviewed. No spending, real data, institutional commitments or production deployment without required separate authorisation and release qualification.
