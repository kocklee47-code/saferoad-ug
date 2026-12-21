# SafeRoad UG — Project Status

**Status date:** 2026-12-22  
**Repository:** `kocklee47-code/saferoad-ug`  
**Working branch:** `work/foundation-and-readiness`  
**Default branch:** `main` (preserved)

## Purpose

SafeRoad UG is a privately operated road-safety intelligence platform concept for Uganda. It is intended to support structured crash reporting, data verification, road-risk analysis and evidence-based decision-making. It is not government-approved, government-operated, partnered with an institution, or authorised for official data collection.

## Current verified repository state

- The repository is public and the connected GitHub integration has repository write permission.
- The working branch was created from the existing `main` commit.
- At the start of this work, the repository contained only a short README. No backend, frontend, database schema, migrations, tests, CI workflow or deployment configuration was present.
- This branch is for controlled foundation and readiness work. The `main` branch is not being used as the work area.

## Project delivery status

| Area | Status | Meaning |
|---|---|---|
| Product concept and Phase 1 scope | Defined | Road Intelligence is the initial module. |
| D1 database and integrity specification | R14 consolidated candidate; not approved | The six owner-approved correction requirements are not equivalent to approval of the complete R14 document. |
| D2 and downstream specifications | Gated | Do not treat them as approved or implement against them until their prerequisite approvals are recorded. |
| Synthetic demonstrator | Previously verified at v1.2.1, 603/603 checks | A browser-side demonstration only; not a production application. |
| Backend and database | Not implemented in this repository | No Django service, PostGIS schema, migrations, or server-side security is present. |
| Production deployment | Not authorised or ready | No real crash data, production credentials, institutional onboarding, or deployment. |

## Phase 1 scope

The initial product is a road-intelligence reporting and analysis system, with:

- structured incident reporting and evidence provenance;
- offline-capable reporting and later synchronisation;
- review, verification and rejection workflows;
- duplicate suggestions without automatic merging;
- geospatial risk mapping and black-spot analysis;
- dashboards and controlled exports;
- import validation and rollback;
- organisation-scoped access control and auditable operations;
- data-quality, backup and security controls.

Initial scope excludes camera AI, driver monitoring, fines and payments, mandatory native Android delivery, USSD, a public statistics portal and punitive enforcement.

## Non-negotiable integrity rules

1. The server controls each record's data classification. A client cannot promote simulated or test data to real data.
2. Only real, verified records may enter official analytics.
3. A report submitter cannot verify their own report, including through an emergency or break-glass path.
4. Organisation access is based on active membership and roles, not geographic assignment.
5. Original report content, location observations and black-spot input snapshots must be preserved with versioned or immutable provenance.
6. Audit events must be tamper-evident and independently retained; an outbox alone is not an independent audit store.
7. Anonymous reports remain unverified and unassigned until an authorised workflow handles them.
8. Raw vehicle registration numbers must not appear in ordinary crash tables or routine exports; use a keyed reference where the approved specification requires it.

## Current blockers and gates

- The complete D1 R14 master candidate is not approved. Its source-of-truth content and review evidence must be reconciled before implementation.
- D2 remains gated by D1 approval.
- The Chromebook environment previously reported by the owner is end-of-life and has insufficient free storage for the required local Linux development environment. Do not assume it can host a secure backend or database.
- Remote or borrowed supported development infrastructure may be evaluated, but no paid service or hardware is authorised.
- No real crash or personal data may be used in development or demonstrations.

## Evidence standard

Every future status report must distinguish:
- specified;
- implemented in source;
- statically inspected;
- automated tests executed;
- runtime tested;
- device tested;
- independently reviewed;
- owner approved;
- release qualified.

Documentation is not evidence that software works. A passing synthetic-demo test suite is not evidence that a backend, database, access-control system or deployment works.

## Change control

Keep implementation on this working branch until the relevant specification and implementation gates are satisfied. Preserve `main`. Record material architectural decisions and test evidence in version control. Do not merge, deploy, incur costs, process real data or make institutional commitments without the required authorisation.
