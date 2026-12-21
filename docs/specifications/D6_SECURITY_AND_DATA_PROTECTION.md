# D6 — Security and Data Protection

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved engineering baseline; legal decisions remain open

## 1. Security objectives

Protect confidentiality, integrity, availability, provenance and accountability of crash-reporting data. Treat all client devices, public intake, uploaded evidence, imported files and external integrations as untrusted.

## 2. Data minimisation and classification

Collect only fields needed for the approved road-safety purpose. Keep direct identifiers in a restricted boundary. Do not store raw vehicle registration numbers in ordinary crash tables. Use keyed HMAC references where specified. Server controls real/simulated/test classification. Official analytics require real + verified data.

## 3. Transport, secrets and storage

- TLS for all non-local traffic.
- Secrets supplied through a managed secret store or protected environment; never commit secrets.
- Database credentials separated by application role and least privilege.
- Encrypted storage and backups using provider-supported encryption.
- Evidence objects private by default, malware scanned, size/type constrained and accessed through short-lived authorised retrieval.
- No production credentials in CI logs, frontend bundles or developer workstations.

## 4. Authentication and sessions

Validate signed actor assertions, prevent replay with atomic JTI insertion, establish opaque session tokens, and fail closed on expiry/revocation. Protect session cookies with Secure, HttpOnly and SameSite attributes. Do not use client-settable identity claims as proof of identity.

## 5. Database and application security

FORCE RLS; no application BYPASSRLS; hardened SECURITY DEFINER functions; fixed search_path; schema-qualified references; restricted EXECUTE grants; commit-time idempotency fencing; deferred audit/outbox equality; immutable originals/versions/completed analytical inputs; rate limiting; input validation; safe error handling; dependency patching.

## 6. Anonymous intake privacy

Use random opaque short-lived session tokens, store only protected token digests, and do not retain IP-derived or persistent client fingerprints as identity/scope. Apply abuse controls and avoid public record enumeration. Anonymous submissions remain unassigned/unverified until authorised handling.

## 7. Logging and audit

Audit privileged and material actions. Do not log passwords, assertion tokens, session tokens, raw registration numbers, sensitive evidence or full private payloads. IP/user-agent diagnostics are not part of the audit hash. Export audit events to an independently administered append-only destination. Monitor audit delivery failures and privileged access.

## 8. Vulnerability and incident handling

Maintain dependency updates, security advisories, vulnerability triage, access revocation, incident logging, backup recovery and notification procedures. Define incident severity and escalation before pilot. Conduct independent security review before real data or public pilot.

## 9. Open legal and governance decisions

No legal conclusion is made here. Lawful basis, controller/processor allocation, retention, erasure, legal holds, data-subject rights, cross-border hosting, institutional agreements, breach notification and liability require appropriate legal and institutional review before production data processing.
