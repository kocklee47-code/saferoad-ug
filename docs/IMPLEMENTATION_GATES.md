# SafeRoad UG — Implementation and Release Gates

| Gate | Required evidence | Current disposition |
|---|---|---|
| G0 — Scope and ownership | Phase 1 scope, exclusions, owner and constraints | **RECORDED** |
| G1 — D1 specification | R14 baseline and approved corrections, exact revision recorded | **OWNER-APPROVED FOR IMPLEMENTATION**; original V1.1 source recovery and independent review remain outstanding |
| G2 — D2–D10 specifications | API, workflows, roles, security, QA, infrastructure, governance and business specifications | **OWNER-APPROVED CONSOLIDATIONS COMMITTED**; open legal/domain decisions remain gated |
| G3 — Development environment | Supported reproducible environment with DB/dependency setup | **CONFIGURED; CODESPACE LAUNCH REQUIRED** |
| G4 — Backend implementation | Models, migrations, APIs, permissions and audit controls | **PARTIAL** — domain schema, forced RLS, capability checks, session auth, CSRF/rate limiting and read-only report APIs implemented |
| G5 — Automated verification | Unit, integration, database, RLS, concurrency, privacy and regression tests | **PARTIAL** — 38 tests passed; write workflows, audit/outbox transactionality and full product journeys remain untested/unimplemented |
| G6 — Runtime and device verification | Browser/PWA and supported-device tests | **NOT STARTED** |
| G7 — Security and operational readiness | Independent review, backup/restore, monitoring, incident response and secrets controls | **NOT STARTED** |
| G8 — Pilot authorisation | Lawful basis, data governance and written institutional permissions | **NOT AUTHORISED** |
| G9 — Production release | Release qualification, operations, support, monitoring and rollback | **NOT READY** |

## Verification evidence

- GitHub Actions run: **50928652589**
- Source commit: `7b72aa202343bc23c235547df17d41f9b34629af`
- PostgreSQL 16 / PostGIS 3.4 and Redis services
- **38 tests passed**
- Django system checks passed
- Migrations 0001–0005 applied
- `makemigrations --check --dry-run` reported no changes
- CI created and authenticated the least-privilege runtime database role and verified `SET ROLE saferoad_app`.

## Gate rules

1. A later gate cannot be marked passed merely because an earlier document exists.
2. Owner approval of specifications is not independent review or execution evidence.
3. Original D1 V1.1 source recovery and independent review remain outstanding.
4. Open legal/domain decisions must remain disabled or out of scope until resolved.
5. CI evidence applies only to the exact source commit and environment actually tested.
6. No paid infrastructure, hardware, subscription or contractor commitment is authorised.
7. No real crash or personal data before legal, security and governance controls are implemented and separately qualified.
8. No production deployment or institutional representation is authorised by these engineering documents.

## Current release statement

SafeRoad UG is not a production release. The backend foundation, schema, forced RLS, capability-based access, session authentication, Redis login throttling and read-only report APIs are implemented and CI-tested. Report submission, verification, audit/outbox write integrity, offline PWA, evidence, imports, analytics, frontend, runtime/device qualification and operational deployment controls remain incomplete.
