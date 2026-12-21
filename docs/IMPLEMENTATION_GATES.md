# SafeRoad UG — Implementation and Release Gates

This register prevents documentation, prototype results and production readiness from being conflated.

| Gate | Required evidence | Current disposition |
|---|---|---|
| G0 — Scope and ownership | Phase 1 scope, exclusions, owner and constraints recorded | Baseline recorded |
| G1 — D1 approval | Complete D1 R14 candidate reconciled, reviewed and explicitly approved by owner | **OPEN — NOT APPROVED** |
| G2 — D2 and downstream specifications | D1 approval plus required downstream specifications and explicit approvals | **BLOCKED BY G1** |
| G3 — Development environment | Supported, secure environment with reproducible dependency and database setup | **OPEN** |
| G4 — Backend implementation | Approved specification implemented with migrations, API, permissions and audit controls | Not started in this repository |
| G5 — Automated verification | Unit, integration, database, RLS, concurrency, privacy and regression tests executed | Not available for backend; no backend source present |
| G6 — Runtime and device verification | Browser/PWA and supported-device tests with recorded evidence | Not performed for a backend/PWA product |
| G7 — Security and operational readiness | Independent security review, backup/restore, monitoring, incident response and secrets controls | Not performed |
| G8 — Pilot authorisation | Explicit owner approval, lawful basis, data governance and written institutional permissions where applicable | Not authorised |
| G9 — Production release | Release qualification, operational ownership, support, monitoring and rollback | Not ready / not authorised |

## Gate rules

1. A later gate cannot be marked passed merely because an earlier document exists.
2. Owner approval must be explicit and recorded against the exact document revision.
3. An approved correction list does not automatically approve a consolidated specification.
4. A demonstrator test result applies only to the demonstrator and tested environment.
5. Do not use real crash data or personal data in development before the required legal, security and governance controls are approved.
6. No paid infrastructure, hardware, subscription or contractor commitment is authorised by this roadmap.
7. No production deployment or institutional representation is authorised by this roadmap.

## Evidence record template

For each test or review, record:
- evidence ID;
- date and environment;
- exact source revision or commit;
- command/action executed;
- expected result;
- actual result;
- pass/fail/blocked;
- logs or report location;
- reviewer;
- limitations and follow-up.

## Current release statement

SafeRoad UG is not a production release. The repository currently has no implemented application stack. The previously verified v1.2.1 synthetic demonstrator is a non-persistent browser-side demonstration and does not satisfy backend, database, security, operational or institutional release gates.
