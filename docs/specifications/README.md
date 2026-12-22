# SafeRoad UG — Specification Register

**Phase 1:** Module 1 — Road Intelligence  
**Status:** D1 R14 correction work is in progress; only the six correction areas were approved for that work. The consolidated R14 master candidate is not approved. D2–D10 working consolidations remain gated pending D1 approval. Legal, domain and institutional open decisions remain gated.

| Deliverable | Specification | Primary purpose |
|---|---|---|
| D1 | [Revision 13 baseline](D1_REVISION_13_BASELINE.md) + [Revision 14 correction addendum](D1_REVISION_14_CORRECTION_ADDENDUM.md) | Complete data model, integrity, RLS, audit, idempotency and concurrency. |
| D2 | [API contract and permission matrix](D2_API_CONTRACT_AND_PERMISSION_MATRIX.md) | Request/response contract, authentication context, idempotency and permissions. |
| D3 | [Workflow and state transitions](D3_WORKFLOW_AND_STATE_TRANSITIONS.md) | Reporting, verification, versioning, offline sync, imports and analytics workflows. |
| D4 | [API structure and endpoints](D4_API_STRUCTURE_AND_ENDPOINTS.md) | Versioned route inventory and endpoint responsibilities. |
| D5 | [Roles, permissions and access control](D5_ROLES_PERMISSIONS_AND_ACCESS_CONTROL.md) | Capability model, organisation isolation and separation of duties. |
| D6 | [Security and data protection](D6_SECURITY_AND_DATA_PROTECTION.md) | Threat boundaries, privacy, secrets, audit and security controls. |
| D7 | [Testing and quality assurance](D7_TESTING_AND_QUALITY_ASSURANCE.md) | Test levels, mandatory security tests and release evidence. |
| D8 | [Deployment and infrastructure](D8_DEPLOYMENT_AND_INFRASTRUCTURE.md) | Environment separation, containerisation, operations and cost controls. |
| D9 | [Data governance and institutional operations](D9_DATA_GOVERNANCE_AND_INSTITUTIONAL_OPERATIONS.md) | Stewardship, institutional participation and operational procedures. |
| D10 | [Business model and sustainability](D10_BUSINESS_MODEL_AND_SUSTAINABILITY.md) | Zero-budget constraints, future sustainability and adoption pathway. |

## Consolidation note

The D2–D10 documents are working consolidations, not approved final specifications. They are not claimed to be verbatim recovery of every earlier chat draft. They remain gated pending D1 approval. Where the exact earlier artifact was not available, the consolidation preserves traceable known decisions and explicitly retains unresolved legal, domain and institutional matters rather than inventing answers.

## Implementation sequence

1. Establish reproducible environment and repository controls.
2. Implement database schema and integrity procedures.
3. Implement trusted identity, organisation isolation and permissions.
4. Implement incident reporting and immutable version workflows.
5. Implement verification and audit/outbox.
6. Implement offline synchronisation and idempotency.
7. Implement evidence and imports/exports.
8. Implement maps, analytics and black-spot calculations.
9. Complete security, QA, operations and pilot-readiness gates.

A working specification consolidation is not owner approval; specification approval also does not mean its software has been implemented or tested. Track every feature separately as specified, implemented, statically checked, runtime-tested, device-tested and release-qualified.
