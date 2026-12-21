# D5 — Roles, Permissions and Access Control

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved scope; capability model baseline

## 1. Authorisation model

Use capability-based server-side authorisation derived from active user_roles rows. A role name alone is not sufficient. Each permission evaluation considers actor status, active role, organisation membership, resource scope, requested action and workflow state.

No client-supplied organisation ID, role code, geographic scope or UI state grants access.

## 2. Capability families

- report.create, report.read, report.update_material;
- report.review, report.verify, report.reject, report.mark_duplicate;
- report.read_unassigned, report.assign_unassigned;
- evidence.upload, evidence.read, evidence.review;
- import.create, import.validate, import.commit;
- export.request, export.read_sensitive;
- analytics.read_official, analytics.read_exploratory;
- blackspot.run, blackspot.read_metadata, blackspot.read_inputs;
- user.manage, role.grant, audit.read, audit.manage, data_subject_request.manage;
- system.break_glass (restricted, separately audited and never bypasses submitter/verifier separation).

## 3. Role families for implementation mapping

The application may map approved role codes to capability bundles such as Reporter, Verifier, Organisation Administrator, Analyst, Importer, Viewer, Auditor and Service Principal. These are capability bundles, not an assertion that the final controlled vocabulary or legal appointment of roles is settled. D1's open role-code decision remains authoritative.

## 4. Separation of duties

- Report submitter cannot verify the same report.
- Role grantors cannot grant privileges beyond their own grant authority.
- Break-glass does not bypass the self-verification prohibition, audit integrity or independent review controls.
- Service principals receive only explicit organisation and task scope.
- Global analytics and unassigned-report access require distinct explicit capabilities.

## 5. Row-level security

FORCE RLS applies to every protected table. Direct DML is denied where writes must pass through controlled procedures. Application roles are NOBYPASSRLS. Security helper roles are narrowly privileged and have explicit helper-only SELECT policies as specified by R14-02.

## 6. Revocation and lifecycle

Role revocation takes effect on subsequent requests and invalidates cached permission context. Session revocation and role revocation are audited. Inactive users and expired/revoked sessions fail closed. Background jobs use service identities with the same scope enforcement.

## 7. Test obligations

Test every capability positively and negatively, including cross-organisation attempts, unassigned reports, global privileges, revoked roles, service identities, break-glass, and submitter/verifier separation. Tests run using non-owner database roles.
