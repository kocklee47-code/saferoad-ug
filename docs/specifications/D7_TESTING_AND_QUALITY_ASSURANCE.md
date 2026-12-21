# D7 — Testing and Quality Assurance

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved quality baseline

## 1. Test levels

- Static: formatting, linting, type checks, dependency and secret scans.
- Unit: domain rules, validators, canonical encoders, state transitions.
- Integration: API, database transactions, PostGIS, object storage and background jobs.
- Security: authentication, RLS, role separation, privacy, upload controls and abuse/rate limits.
- Concurrency: idempotency races, version conflicts, sequence allocation and outbox delivery.
- End-to-end: browser/PWA reporting, offline queue, sync conflicts, verification and analytics.
- Operational: deployment smoke tests, monitoring, backup/restore and rollback.
- Device: supported Android browsers and representative lower-capability devices.

## 2. Mandatory D1 security tests

Use real PostgreSQL/PostGIS and non-owner application roles. Test all R14-06 isolation cases, R14-01 audit hash vector, NULL-vs-empty encoding, commit-time idempotency expiry/fencing, bidirectional deferred audit/outbox equality, anonymous token expiry/rotation and log redaction.

SQLite or mocked database permissions do not satisfy RLS qualification.

## 3. Synthetic data and privacy

Use synthetic data for development, CI and demos. Keep simulated/test classes distinct from real. Never mix them into official analytics. Do not place real crash/personal data in GitHub, CI artifacts, test logs or public demos.

## 4. Evidence requirements

For every test run record source commit, environment, dependency/database versions, commands, expected/actual results, logs, failures, reviewer and limitations. Distinguish tests authored from tests executed, and static checks from runtime/device tests.

## 5. Release criteria

No pilot or production release until critical/high security findings are closed or explicitly risk-accepted by the owner and appropriate governance authority; migrations are reproducible; RLS/concurrency/privacy tests pass; backup restore is proven; monitoring/alerting works; browser/device tests pass; rollback is rehearsed; and legal/data-governance gates are satisfied.
