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
- The complete D1 Revision 13 source baseline and the D1 Revision 14 correction addendum are now stored in the repository.
- Five foundation documents, README updates, a Django/GeoDjango service foundation, Docker files and a PostgreSQL/PostGIS GitHub Actions workflow have been committed.
- The GitHub Actions workflow was observed in queued state at the time of this update. No CI pass is claimed.

## Project delivery status

| Area | Status | Meaning |
|---|---|---|
| Product concept and Phase 1 scope | Defined | Road Intelligence is the initial module. |
| D1 specification package | Owner-approved implementation baseline, R13 + R14 | Original Version 1.1 source verification and independent review remain outstanding; PostgreSQL security tests are not yet executed. |
| D2 and downstream specifications | Not yet completed | To be authored against the approved D1 package; unresolved legal/domain decisions remain gated. |
| Synthetic demonstrator | Previously verified at v1.2.1, 603/603 checks | Browser-side demonstration only; not production software. |
| Backend foundation | Implemented in source | Django project, configuration, health probes, container and Compose setup; domain functionality not yet implemented. |
| PostgreSQL/PostGIS CI | Configured; first run queued | No test pass or database security qualification claimed. |
| Interactive development environment | Not established | CI provides ephemeral build/test runners, not a persistent interactive workspace. |
| Production deployment | Not ready | No domain application, production infrastructure, security qualification or pilot authorisation. |

## Phase 1 scope

Initial capabilities:
- structured incident reporting and evidence provenance;
- offline-capable reporting and later synchronisation;
- review, verification and rejection workflows;
- duplicate suggestions without automatic merging;
- geospatial risk mapping and black-spot analysis;
- dashboards and controlled exports;
- import validation and rollback;
- organisation-scoped access control and auditable operations;
- data-quality, backup and security controls.

Initial exclusions: camera AI, driver monitoring, fines/payments, mandatory native Android, USSD, a public statistics portal and punitive enforcement.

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

- D2–D10 specifications have not yet been authored and reviewed.
- The current Chromebook is end-of-life and lacks the storage needed for a local Linux stack.
- GitHub Actions can execute ephemeral CI jobs, but a persistent interactive development environment is not established.
- The backend currently exposes only liveness/readiness endpoints; domain models, migrations, APIs and security procedures remain to be implemented.
- PostgreSQL RLS, audit/outbox, idempotency and anonymous-intake controls have not been executed or tested.
- No real crash or personal data may be used before legal, security and governance controls are implemented and separately qualified.

## Evidence standard

Always distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. Documentation is not proof of software behaviour. CI results apply only to the exact source revision and environment actually tested.

## Change control

Continue on the working branch until code and checks are reviewed. Preserve main. Record material decisions and test evidence. Do not spend money, use real crash/personal data, make institutional commitments or deploy production without the required separate authorisation and release qualification.
