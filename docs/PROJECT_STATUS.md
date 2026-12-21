# SafeRoad UG — Project Status

**Status date:** 2026-12-22  
**Repository:** kocklee47-code/saferoad-ug  
**Working branch:** work/foundation-and-readiness  
**Default branch:** main (preserved)

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is intended to support structured crash reporting, data verification, road-risk analysis and evidence-based decision-making. It is not government-approved, government-operated, partnered with an institution, or authorised for official data collection.

## Current verified repository state

- Repository is public and connected GitHub integration has repository write permission.
- Work is isolated on work/foundation-and-readiness; main has not been modified.
- Complete D1 Revision 13 baseline and Revision 14 correction addendum are stored in the repository.
- Foundation documentation, Django/GeoDjango service foundation, audit-hash utility/tests, Docker Compose and Codespaces configuration are committed.
- PostgreSQL/PostGIS GitHub Actions CI workflow is configured. Its first run was observed in progress; final conclusion has not yet been verified.

## Project delivery status

| Area | Status | Meaning |
|---|---|---|
| Product concept and Phase 1 scope | Defined | Road Intelligence is the initial module. |
| D1 specification package | Owner-approved implementation baseline, R13 + R14 | Original Version 1.1 source verification and independent review remain outstanding; PostgreSQL security tests not yet executed. |
| D2 and downstream specifications | Not yet completed | To be authored against approved D1; legal/domain decisions remain gated. |
| Synthetic demonstrator | Previously verified at v1.2.1, 603/603 checks | Browser-side demonstration only; not production software. |
| Backend foundation | Implemented in source | Django project, health probes, R14 audit-hash encoder and tests; no domain API yet. |
| PostgreSQL/PostGIS CI | Configured; first run in progress | No test pass or database security qualification claimed. |
| Interactive development environment | Configured; owner launch required | Codespaces devcontainer is committed; not yet created or runtime-tested. |
| Production deployment | Not ready | No complete domain application, production infrastructure, security qualification or pilot authorisation. |

## Phase 1 scope

Initial capabilities: structured incident reporting and evidence provenance; offline-capable reporting and later synchronisation; review/verification/rejection; duplicate suggestions without automatic merging; geospatial risk mapping and black-spot analysis; dashboards and controlled exports; import validation and rollback; organisation-scoped access and auditable operations; data-quality, backup and security controls.

Initial exclusions: camera AI, driver monitoring, fines/payments, mandatory native Android, USSD, public statistics portal and punitive enforcement.

## Non-negotiable integrity rules

1. Server-controlled data classification: clients cannot promote simulated/test data to real.
2. Only real, verified records may enter official analytics.
3. A report submitter cannot verify their own report, including break-glass.
4. Organisation access is based on active membership and roles, not geography.
5. Preserve original submissions, location observations and versioned material snapshots.
6. Business changes and outbox events commit atomically; independent audit retention is separately administered.
7. Anonymous intake uses a short-lived random opaque token, not a persistent fingerprint or IP-derived identity.
8. Raw vehicle registration numbers do not appear in ordinary crash tables or routine exports.

## Current blockers

- D2–D10 specifications have not yet been authored.
- The interactive Codespace requires owner launch from GitHub UI.
- The backend exposes only health probes and audit-hash utility; domain models, migrations, APIs and database security procedures remain to be implemented.
- PostgreSQL RLS, audit/outbox, idempotency and anonymous-intake controls have not been executed or tested.
- No real crash or personal data may be used before legal, security and governance controls are implemented and separately qualified.

## Evidence standard

Always distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. Documentation is not proof of software behaviour. CI results apply only to the exact source revision and environment actually tested.

## Change control

Continue on the working branch until code and checks are reviewed. Preserve main. Record decisions and evidence. No spending, real data, institutional commitments or production deployment without required separate authorisation and release qualification.
