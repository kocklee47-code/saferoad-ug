# SafeRoad UG — Project Status

**Status date:** 2026-12-22  
**Repository:** `kocklee47-code/saferoad-ug`  
**Working branch:** `work/foundation-and-readiness`  
**Pull request:** Draft PR #1; `main` remains unchanged.

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is not government-approved, government-operated, partnered with an institution, or authorised for official data collection.

## Verified engineering state

- D1 R14 implementation baseline and D2–D10 specification consolidations are owner-approved for implementation. The original D1 V1.1 source has not been recovered, and independent review evidence remains outstanding.
- Django 5.2 / GeoDjango service foundation and core domain schema are implemented.
- Migrations 0001–0005 apply successfully on PostgreSQL 16 / PostGIS 3.4.
- Role capability bundles are stored as JSONB and enforced by capability-scoped RLS policies.
- Forced row-level security is enabled across all 24 core domain tables.
- The runtime database role is a non-superuser member of the application role. CI verifies its login and ability to set the restricted role.
- Server-side session authentication, CSRF protection, login rate limiting via Redis, transaction-local trusted actor context and controlled session revocation are implemented.
- Read-only authenticated incident list/detail APIs are implemented and organisation/capability scoped.
- Codespaces devcontainer, Docker Compose, separate migration service, Redis and GitHub Actions CI are configured.
- CI run **50928652589** passed **38 tests**, Django system checks, all migrations and migration-drift checks.

## Implemented versus outstanding

| Capability | Status |
|---|---|
| Core domain schema and migrations | Implemented and CI-tested |
| Forced RLS and capability-scoped reads | Implemented and CI-tested |
| Authentication, CSRF, rate limiting and trusted DB actor context | Implemented and CI-tested |
| Read-only incident list/detail API | Implemented and CI-tested |
| Report submission and idempotent writes | Not implemented |
| Independent verification/rejection workflow | Not implemented |
| Audit/outbox transactional write path and independent audit store | Not implemented |
| Offline PWA and synchronisation | Not implemented |
| Evidence upload and secure object storage | Not implemented |
| Imports, rollback and validation APIs | Not implemented |
| Black-spot computation and geospatial analytics | Not implemented |
| Dashboards and controlled exports | Not implemented |
| Frontend user interface | Not implemented |
| Runtime/device qualification | Not performed |
| Production deployment | Not ready or authorised |

The earlier v1.2.1 synthetic demonstrator remains a separate browser-side prototype; it is not the backend or frontend implementation described above.

## Phase 1 scope

Structured incident reporting and provenance; offline-capable reporting and synchronisation; verification and rejection; duplicate suggestions without automatic merging; geospatial risk mapping and black-spot analysis; dashboards and controlled exports; import validation and rollback; organisation-scoped access and auditable operations; data-quality, backup and security controls.

Excluded from initial scope: camera AI, driver monitoring, fines/payments, mandatory native Android, USSD, a public statistics portal and punitive enforcement.

## Integrity requirements

1. Server-controlled data classification; only real + verified records may enter official analytics.
2. Submitters cannot verify their own reports, including through break-glass.
3. Organisation access derives from active memberships and capability grants, not geography.
4. Preserve original submissions, locations and material snapshots.
5. Business changes and outbox events must commit atomically; independent audit retention must be separately administered.
6. Anonymous intake must not expose reporter identifiers or infer identity from persistent fingerprints.
7. Raw vehicle registration numbers must not appear in ordinary crash tables or routine exports.
8. Duplicate detection suggests matches; it never automatically merges records.

## Current blockers

- The Codespaces configuration is committed but a Codespace has not yet been launched. The owner must initiate it from GitHub UI and remain within included free quota; paid overage is not authorised.
- Report creation, verification, audit/outbox, offline PWA, evidence, imports, black-spot analysis, analytics and exports remain to be built.
- The current API is read-only. No report submission endpoint is exposed.
- The D1 V1.1 source recovery and independent review remain outstanding; open legal/domain decisions must remain disabled or out of scope until resolved.
- Legal basis, controller/processor allocation, retention, institutional agreements and any required permissions remain unresolved.
- No real crash or personal data may be used in development or demonstrations.
- No production host, paid infrastructure, operational owner or production credentials are established.

## Evidence standard

Distinguish specified, implemented in source, statically inspected, automated tests executed, runtime tested, device tested, independently reviewed, owner approved and release qualified. CI evidence applies only to the exact commit and environment tested. Documentation is not proof of runtime functionality.

## Change control

Continue on the working branch and preserve `main` until code and checks are reviewed. No spending, real-data processing, institutional commitments or production deployment without the relevant separate authorisation and release qualification.
