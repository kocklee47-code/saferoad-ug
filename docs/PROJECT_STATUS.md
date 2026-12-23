# SafeRoad UG — Project Status

**Status date:** 2026-12-23  
**Repository:** `kocklee47-code/saferoad-ug`  
**Working branch:** `work/foundation-and-readiness`  
**Pull request:** [Draft PR #1](https://github.com/kocklee47-code/saferoad-ug/pull/1); `main` remains unchanged.

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is not government-approved, government-operated, partnered with an institution, or authorised for official crash-data collection.

## Verified engineering state

- D1 R14: the owner approved the six specified correction areas for the R14 correction/evidence-closure work. The consolidated R14 master candidate is **NOT APPROVED**; the original D1 V1.1 source has not been recovered, independent review remains outstanding, and database-test evidence does not constitute specification approval.
- D2–D10 working consolidations are present in the repository, but remain gated pending the required D1 approval and must not be represented as an owner-approved final specification set.
- Django 5.2 / GeoDjango service foundation and core domain schema are implemented.
- PostgreSQL 16 / PostGIS 3.4 migrations 0001–0009 apply in CI.
- Forced row-level security is enabled across 24 core domain tables; capability-scoped organisation isolation is tested.
- Least-privilege runtime role, session authentication, CSRF protection, Redis login throttling, trusted actor context and session revocation are implemented.
- Authenticated report list/detail and report-create APIs are implemented.
- Report creation validates and normalises input, assigns test/simulated classification server-side, preserves initial report/location provenance, requires idempotency keys, and commits report/version/location/audit/outbox/idempotency state through the controlled database procedure.
- Commit-time idempotency fencing checks the database wall clock, owner token and fencing generation.
- A responsive Django-served web shell provides sign-in, organisation-scoped report listing, test report submission and an embedded MAYA chat panel.
- SafeRoad's authenticated, rate-limited MAYA gateway forwards only chat text and short history; it does not forward report records, evidence, user IDs or organisation IDs.
- The separate private MAYA backend has a SafeRoad-specific assistant profile. Its Python compile and 4 profile tests passed in GitHub Actions run **51191407464**. Draft PR #1 remains unmerged and undeployed.
- SafeRoad GitHub Actions run **51242914288** passed **53/53 tests** on source commit `f1733081e044cdfdb324a40513df0b8de0dfda0c`, using PostgreSQL 16 / PostGIS 3.4 and Redis. Migrations 0001–0009, Django system checks and migration-drift checks passed. All steps in the `django-postgis` job completed successfully, including runtime-role verification.

## Implemented versus outstanding

| Capability | Status |
|---|---|
| Core domain schema and migrations | Implemented and CI-tested |
| Forced RLS and capability-scoped reads | Implemented and CI-tested |
| Authentication, CSRF, login throttling and trusted DB actor context | Implemented and CI-tested |
| Report list/detail API | Implemented and CI-tested |
| Report create, idempotency, immutable initial version/location and paired audit/outbox write | Implemented and CI-tested in run 51242914288 |
| Initial browser workspace and MAYA chat panel | Implemented in source; browser/device runtime test pending |
| SafeRoad MAYA server-side gateway | Implemented in source; upstream service PR and environment configuration pending |
| Independent verification/rejection workflow | Not implemented |
| Offline PWA queue and synchronisation | Not implemented |
| Evidence upload and secure object storage | Not implemented |
| Imports, validation and rollback APIs | Not implemented |
| Black-spot computation and geospatial analytics | Not implemented |
| Full dashboards and controlled exports | Not implemented |
| Independent external audit-store operations | Not implemented |
| Runtime/device qualification | Not performed |
| Production deployment | Not ready |

The earlier v1.2.1 synthetic demonstrator remains a separate non-persistent browser-side prototype; it is not the current backend or web workspace.

## Phase 1 scope

Structured incident reporting and provenance; offline-capable reporting and synchronisation; independent verification and rejection; duplicate suggestions without automatic merging; geospatial risk mapping and black-spot analysis; dashboards and controlled exports; import validation and rollback; organisation-scoped access and auditable operations; data-quality, backup and security controls.

Excluded from initial scope: camera AI, driver monitoring, fines/payments, mandatory native Android, USSD, a public statistics portal and punitive enforcement.

## Integrity requirements

1. Server-controlled data classification; only real + verified records may enter official analytics.
2. Submitters cannot verify their own reports, including through break-glass.
3. Organisation access derives from active memberships and capability grants, not geography.
4. Preserve original submissions, locations and material snapshots.
5. Business changes and outbox events commit atomically; independent audit retention is separately administered.
6. Anonymous intake must not expose reporter identifiers or infer identity from persistent fingerprints.
7. Raw vehicle registration numbers must not appear in ordinary crash tables or routine exports.
8. Duplicate detection suggests matches; it never automatically merges records.

## Current blockers

- The Codespaces configuration is committed and its exact commit passes Backend CI, but the Codespace launch/rebuild and browser runtime check remain unverified. Local Chromebook Linux remains infeasible under the available storage. Use the configured cloud development environment only within confirmed included quota; paid overage is not authorised.
- Verification, offline sync, evidence, imports, black-spot analytics, dashboards and exports remain to be built and tested.
- The MAYA backend draft PR must be reviewed and merged before its service branch is used for deployment. A MAYA service URL and matching server-side `MAYA_SERVICE_TOKEN` must be configured in both environments. A provider key is required for full generative responses; deterministic SafeRoad responses remain available without it.
- Browser and Android-device runtime tests have not been performed.
- D1 V1.1 source recovery and independent review remain outstanding; open legal/domain decisions remain gated.
- Legal basis, controller/processor allocation, retention, institutional agreements and required permissions remain unresolved.
- No real crash or personal data may be used in development or demonstrations.
- No production host, operational owner, production credentials, tested backups or incident-response capability are established.

## Evidence standard

Distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. CI evidence applies only to the exact commit and environment tested. Documentation is not proof of runtime functionality.

## Change control

Continue on the working branch and preserve `main` until code and checks are reviewed. No paid infrastructure, real-data processing, institutional commitments or production deployment without the relevant separate authorisation and release qualification.
