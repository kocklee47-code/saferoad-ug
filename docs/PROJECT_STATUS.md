# SafeRoad UG — Project Status

**Status date:** 2026-12-22  
**Repository:** kocklee47-code/saferoad-ug  
**Working branch:** work/foundation-and-readiness  
**Default branch:** main (preserved)

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is intended to support structured crash reporting, data verification, road-risk analysis and evidence-based decision-making. It is not government-approved, government-operated, partnered with an institution, or authorised for official data collection.

## Verified repository state

- Work is isolated on work/foundation-and-readiness; main remains unchanged.
- Complete D1 Revision 13 baseline, D1 Revision 14 correction addendum and D2–D10 implementation consolidations are committed.
- Django/GeoDjango service foundation and initial Road Intelligence domain model classes are committed.
- R14-01 audit-hash utility and reference-vector tests are committed.
- Docker Compose, Codespaces devcontainer, Dependabot and GitHub Actions PostgreSQL/PostGIS CI are configured.
- CI run 50922732098 passed 7 tests (health probes and R14 audit-hash tests) and Django checks/migration-state check on commit f8b84faa0f4bd3339405d44723c15b6be0118a06.
- A newer CI run for domain-model migration generation is queued; no result is claimed for those models yet.

## Delivery status

| Area | Status | Meaning |
|---|---|---|
| D1–D10 specification set | Owner-approved scope and implementation consolidations committed | D2–D10 are implementation consolidations, not claimed as verbatim recovery of earlier chat drafts. Legal/domain decisions remain open. |
| Synthetic demonstrator | v1.2.1 previously verified, 603/603 checks | Browser-side demo only; not production software. |
| Backend service | Implemented in source | Django/GeoDjango settings, health/readiness endpoints and container setup. |
| Core domain models | Implemented in source; migration candidate pending | Organisations, user identities, roles/grants, crash reports, location originals/corrections, report versions, verification events, parties/casualties, evidence, audit log/outbox and idempotency model definitions. |
| Audit hash | CI-tested | R14-01 encoder passed its test vector and null/empty distinction in the successful 7-test CI run. |
| Database security | Not implemented | RLS policies, controlled SECURITY DEFINER procedures, immutable-table triggers, idempotency fencing and audit/outbox commit constraints remain. |
| CI | Initial run passed; domain-model run pending | Evidence applies only to the exact commit tested. |
| Interactive development environment | Configured; owner launch required | Codespaces devcontainer committed; actual Codespace not yet created or runtime-tested. |
| Production deployment | Not ready | No complete application, RLS qualification, operational infrastructure or pilot authorisation. |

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

- Core models still need a committed initial migration and PostgreSQL integration verification.
- RLS, identity/session trust, controlled write procedures, report workflows and audit persistence remain to be implemented.
- Codespaces configuration is committed but the owner must launch the Codespace from GitHub UI.
- Legal basis, controller/processor allocation, retention, institutional agreements and independent oversight remain unresolved.
- No real crash or personal data may be used before legal, security and governance controls are implemented and separately qualified.

## Evidence standard

Distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. CI results apply only to the exact commit and environment tested.

## Change control

Continue on the working branch. Preserve main until code and checks are reviewed. No spending, real data, institutional commitments or production deployment without required separate authorisation and release qualification.
