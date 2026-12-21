# SafeRoad UG — Stage 1 Deliverable 1
## Complete Core Database Model and Integrity Specification
### Revision 13 (Documentation only)

**Status**: REVISION 13 — SUBMITTED FOR INDEPENDENT REVIEW. **NOT APPROVED**.  
No SQL, migrations, application code, project files, deployment packages or real-data processing.

**Source note**: The original Version 1.1 source remains unavailable. Items that cannot be verified against that source are marked **SOURCE VERIFICATION OUTSTANDING**.

**Project Owner**: Kasumba Sudic  
**Date**: 2026-12-08

---

## 1. Purpose and Scope

This specification defines every persistent structure required by the Phase 1 (Module 1 — Road Intelligence) architecture, including complete column-level definitions, keys, nullability, uniqueness, relationships, database-enforced constraints, application-level invariants, and transaction/concurrency rules.

All previously accepted decisions that remain valid are preserved:

- Four casualty-assessment states with the exact meanings defined in Section 9
- Absolute submitter–verifier separation (database-enforced, including break-glass)
- Immutable original locations and report versions
- Organisation isolation with restricted anonymous intake
- Transactional audit outbox and independent audit store
- Scoped idempotency with lease/fencing and safe expiry
- Black-spot input reproducibility
- Legal-erasure exceptions
- No undefined geographic foreign key

Phase 1 boundaries are unchanged.

---

## 2. Design Principles (Confirmed)

- PostgreSQL 16 + PostGIS 3.4 is the target system of record.
- `data_class` is server-controlled (`real` | `simulated` | `test`).
- Original location data is immutable.
- Report versions are immutable once recorded.
- Completed black-spot runs and their inputs are immutable under ordinary and break-glass operational paths.
- Organisation isolation applies to every read, write, import, export and background path in the pilot.
- Audit uses a transactional outbox + separately credentialed writer + externally administered append-only store.
- A submitter can never verify their own report; neither ordinary administration nor break-glass may override this rule.
- Legal-erasure and statutory-retention exceptions are acknowledged; the schema does not promise retention that the law may prohibit.
- Raw vehicle registration numbers are not stored in ordinary crash-record tables.

---

## 3. Complete Table Inventory and Column-Level Definitions

### 3.1 organisations

| Column       | Type         | Null | Default           | Constraints / Notes |
|--------------|--------------|------|-------------------|---------------------|
| id           | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| name         | VARCHAR(255) | N    |                   | |
| short_code   | VARCHAR(32)  | Y    |                   | UNIQUE where not null |
| org_type     | VARCHAR(32)  | N    |                   | CHECK (org_type IN ('police','unra','mowt','kcca','district','fleet','ngo','hospital','other')) |
| parent_id    | UUID         | Y    |                   | FOREIGN KEY → organisations(id) |
| is_active    | BOOLEAN      | N    | true              | |
| created_at   | TIMESTAMPTZ  | N    | now()             | |
| updated_at   | TIMESTAMPTZ  | N    | now()             | |
| deleted_at   | TIMESTAMPTZ  | Y    |                   | Soft delete |

### 3.2 users

| Column          | Type         | Null | Default           | Constraints / Notes |
|-----------------|--------------|------|-------------------|---------------------|
| id              | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| email           | CITEXT       | Y    |                   | UNIQUE where not null |
| phone           | VARCHAR(20)  | Y    |                   | UNIQUE where not null |
| password_hash   | VARCHAR(255) | Y    |                   | |
| full_name       | VARCHAR(255) | Y    |                   | Personal data |
| organisation_id | UUID         | Y    |                   | FOREIGN KEY → organisations(id); optional home only |
| is_active       | BOOLEAN      | N    | true              | |
| last_login_at   | TIMESTAMPTZ  | Y    |                   | |
| created_at      | TIMESTAMPTZ  | N    | now()             | |
| updated_at      | TIMESTAMPTZ  | N    | now()             | |
| deleted_at      | TIMESTAMPTZ  | Y    |                   | Soft delete |

**Database constraint**: CHECK (email IS NOT NULL OR phone IS NOT NULL)  
**Authoritative organisation scope**: Active `user_roles` rows (`revoked_at IS NULL`).

### 3.3 roles

| Column      | Type         | Null | Default           | Constraints / Notes |
|-------------|--------------|------|-------------------|---------------------|
| id          | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| code        | VARCHAR(64)  | N    |                   | UNIQUE |
| name        | VARCHAR(128) | N    |                   | |
| description | TEXT         | Y    |                   | |
| is_system   | BOOLEAN      | N    | false             | |

### 3.4 user_roles

| Column               | Type        | Null | Default           | Constraints / Notes |
|----------------------|-------------|------|-------------------|---------------------|
| id                   | UUID        | N    | gen_random_uuid() | PRIMARY KEY |
| user_id              | UUID        | N    |                   | FOREIGN KEY → users(id) |
| role_id              | UUID        | N    |                   | FOREIGN KEY → roles(id) |
| organisation_id      | UUID        | Y    |                   | FOREIGN KEY → organisations(id); NULL permitted for genuine global roles |
| geographic_scope_ref | UUID        | Y    |                   | Nullable placeholder only; no active geographic FK or enforcement |
| granted_by           | UUID        | Y    |                   | FOREIGN KEY → users(id) |
| granted_at           | TIMESTAMPTZ | N    | now()             | |
| revoked_at           | TIMESTAMPTZ | Y    |                   | |

**Active-role uniqueness (partial unique indexes)**:
- When `organisation_id IS NOT NULL`: UNIQUE (`user_id`, `role_id`, `organisation_id`) WHERE `revoked_at IS NULL`
- When `organisation_id IS NULL` (global role): UNIQUE (`user_id`, `role_id`) WHERE `revoked_at IS NULL AND organisation_id IS NULL`

### 3.5 crash_reports

| Column                     | Type                  | Null | Default           | Constraints / Notes |
|----------------------------|-----------------------|------|-------------------|---------------------|
| id                         | UUID                  | N    | gen_random_uuid() | PRIMARY KEY |
| external_ref               | VARCHAR(64)           | Y    |                   | UNIQUE (`organisation_id`, `external_ref`) WHERE both present |
| occurred_at                | TIMESTAMPTZ           | N    |                   | Material field (versioned) |
| reported_at                | TIMESTAMPTZ           | N    | now()             | Provenance |
| severity                   | VARCHAR(16)           | N    |                   | CHECK (`severity` IN ('fatal','serious','slight','damage')); material |
| data_class                 | VARCHAR(16)           | N    |                   | CHECK (`data_class` IN ('real','simulated','test')); server-controlled; material |
| location                   | GEOGRAPHY(POINT,4326) | Y    |                   | Working location; may be null at submission; material |
| location_accuracy_m        | NUMERIC(8,2)          | Y    |                   | CHECK (`location_accuracy_m` IS NULL OR `location_accuracy_m` >= 0); material |
| location_source            | VARCHAR(32)           | Y    |                   | Material |
| road_name                  | VARCHAR(255)          | Y    |                   | Material |
| casualty_assessment_status | VARCHAR(32)           | N    | 'not_assessed'    | CHECK (`casualty_assessment_status` IN ('confirmed_none','recorded','unknown','not_assessed')); material |
| verification_status        | VARCHAR(16)           | N    | 'unverified'      | CHECK (`verification_status` IN ('unverified','under_review','verified','rejected','duplicate')); material |
| verified_by                | UUID                  | Y    |                   | FOREIGN KEY → users(id); must equal the independently verified actor; material |
| verified_at                | TIMESTAMPTZ           | Y    |                   | Material |
| verification_notes         | TEXT                  | Y    |                   | Material |
| source_channel             | VARCHAR(16)           | N    |                   | Provenance |
| reporter_id                | UUID                  | Y    |                   | FOREIGN KEY → users(id); provenance |
| organisation_id            | UUID                  | Y    |                   | FOREIGN KEY → organisations(id); nullable for anonymous/unassigned; material when assigned/reassigned |
| import_batch_id            | UUID                  | Y    |                   | FOREIGN KEY → import_batches(id); provenance |
| version                    | INTEGER               | N    | 1                 | CHECK (`version` >= 1); must equal latest `crash_report_versions.version` |
| created_at                 | TIMESTAMPTZ           | N    | now()             | Provenance |
| updated_at                 | TIMESTAMPTZ           | N    | now()             | Provenance |
| deleted_at                 | TIMESTAMPTZ           | Y    |                   | Soft-delete marker; treated as material when set |

**Material fields** (must appear in every full version snapshot): occurred_at, severity, data_class, location, location_accuracy_m, location_source, road_name, casualty_assessment_status, verification_status, verified_by, verified_at, verification_notes, organisation_id, external_ref, version, deleted_at, plus the complete set of associated crash_parties and crash_casualties rows.

### 3.6 crash_location_originals (immutable)

| Column          | Type                  | Null | Default | Constraints / Notes |
|-----------------|-----------------------|------|---------|---------------------|
| crash_report_id | UUID                  | N    |         | PRIMARY KEY, FOREIGN KEY → crash_reports(id) |
| location        | GEOGRAPHY(POINT,4326) | Y    |         | Exactly as first submitted; may be NULL |
| accuracy_m      | NUMERIC(8,2)          | Y    |         | CHECK (`accuracy_m` IS NULL OR `accuracy_m` >= 0) |
| source          | VARCHAR(32)           | Y    |         | |
| captured_at     | TIMESTAMPTZ           | N    |         | |
| raw_payload     | JSONB                 | Y    |         | |

Exactly one row per crash_report (including when location is NULL), created in the same transaction as the crash_report. Never updated or deleted under ordinary or break-glass operational roles.

### 3.7 crash_location_corrections

| Column              | Type                  | Null | Default           | Constraints / Notes |
|---------------------|-----------------------|------|-------------------|---------------------|
| id                  | UUID                  | N    | gen_random_uuid() | PRIMARY KEY |
| crash_report_id     | UUID                  | N    |                   | FOREIGN KEY → crash_reports(id) |
| previous_location   | GEOGRAPHY(POINT,4326) | Y    |                   | |
| new_location        | GEOGRAPHY(POINT,4326) | N    |                   | |
| previous_accuracy_m | NUMERIC(8,2)          | Y    |                   | CHECK (`previous_accuracy_m` IS NULL OR `previous_accuracy_m` >= 0) |
| new_accuracy_m      | NUMERIC(8,2)          | Y    |                   | CHECK (`new_accuracy_m` IS NULL OR `new_accuracy_m` >= 0) |
| reason              | TEXT                  | N    |                   | |
| corrected_by        | UUID                  | N    |                   | FOREIGN KEY → users(id) |
| corrected_at        | TIMESTAMPTZ           | N    | now()             | |

### 3.8 crash_parties

| Column           | Type         | Null | Default           | Constraints / Notes |
|------------------|--------------|------|-------------------|---------------------|
| id               | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| crash_report_id  | UUID         | N    |                   | FOREIGN KEY → crash_reports(id) |
| party_sequence   | SMALLINT     | N    |                   | CHECK (`party_sequence` >= 0) |
| party_type       | VARCHAR(32)  | N    |                   | |
| vehicle_type     | VARCHAR(64)  | Y    |                   | Controlled vocabulary (OPEN) |
| registration_ref | VARCHAR(160) | Y    |                   | Versioned HMAC reference; raw registration never stored |
| protection_used  | VARCHAR(32)  | Y    |                   | |

UNIQUE (`crash_report_id`, `id`)

### 3.9 crash_casualties

| Column          | Type         | Null | Default           | Constraints / Notes |
|-----------------|--------------|------|-------------------|---------------------|
| id              | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| crash_report_id | UUID         | N    |                   | FOREIGN KEY → crash_reports(id) |
| party_id        | UUID         | Y    |                   | Nullable |
| severity        | VARCHAR(32)  | N    |                   | CHECK (`severity` IN ('killed','injured_serious','injured_slight')) |
| age_band        | VARCHAR(32)  | Y    |                   | |
| sex             | VARCHAR(16)  | Y    |                   | |
| protection_used | VARCHAR(32)  | Y    |                   | |

FOREIGN KEY (`crash_report_id`, `party_id`) REFERENCES `crash_parties` (`crash_report_id`, `id`) when `party_id` IS NOT NULL.

### 3.10 crash_report_versions (immutable)

| Column          | Type        | Null | Default | Constraints / Notes |
|-----------------|-------------|------|---------|---------------------|
| crash_report_id | UUID        | N    |         | PRIMARY KEY part; FOREIGN KEY → crash_reports(id) |
| version         | INTEGER     | N    |         | PRIMARY KEY part; CHECK (`version` >= 1) |
| recorded_at     | TIMESTAMPTZ | N    |         | |
| snapshot        | JSONB       | N    |         | Full materialised state (all material scalar fields + complete party set + complete casualty set) |

PRIMARY KEY (`crash_report_id`, `version`)  
FOREIGN KEY (`crash_report_id`) REFERENCES `crash_reports`(`id`)

No ordinary or break-glass operational modification or deletion of existing version rows.

### 3.11 evidence

| Column              | Type         | Null | Default           | Constraints / Notes |
|---------------------|--------------|------|-------------------|---------------------|
| id                  | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| crash_report_id     | UUID         | N    |                   | FOREIGN KEY → crash_reports(id) |
| file_key            | VARCHAR(512) | N    |                   | |
| original_filename   | VARCHAR(255) | Y    |                   | |
| content_type        | VARCHAR(128) | N    |                   | Application whitelist |
| size_bytes          | BIGINT       | N    |                   | CHECK (`size_bytes` >= 0) |
| checksum_sha256     | CHAR(64)     | N    |                   | CHECK (`checksum_sha256` ~ '^[0-9a-f]{64}$') |
| malware_scan_status | VARCHAR(32)  | N    |                   | CHECK (`malware_scan_status` IN ('pending','clean','quarantined','error')) |
| uploaded_by         | UUID         | Y    |                   | FOREIGN KEY → users(id) |
| uploaded_at         | TIMESTAMPTZ  | N    | now()             | |
| is_sensitive        | BOOLEAN      | N    | true              | |

### 3.12 verification_events (append-only)

| Column              | Type         | Null | Default           | Constraints / Notes |
|---------------------|--------------|------|-------------------|---------------------|
| id                  | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| crash_report_id     | UUID         | N    |                   | FOREIGN KEY → crash_reports(id) |
| report_version      | INTEGER      | Y    |                   | Nullable only under controlled legacy exception; otherwise required |
| from_status         | VARCHAR(16)  | Y    |                   | CHECK (`from_status` IS NULL OR `from_status` IN ('unverified','under_review','verified','rejected','duplicate')) |
| to_status           | VARCHAR(16)  | N    |                   | CHECK (`to_status` IN ('unverified','under_review','verified','rejected','duplicate')) |
| actor_id            | UUID         | N    |                   | FOREIGN KEY → users(id); must equal the independently verified actor |
| authorising_role_id | UUID         | Y    |                   | FOREIGN KEY → roles(id) |
| authorising_org_id  | UUID         | Y    |                   | FOREIGN KEY → organisations(id) |
| notes               | TEXT         | Y    |                   | |
| created_at          | TIMESTAMPTZ  | N    | now()             | |

**Composite foreign key**: FOREIGN KEY (`crash_report_id`, `report_version`) REFERENCES `crash_report_versions` (`crash_report_id`, `version`) when `report_version` IS NOT NULL.

**Legacy NULL report_version exception**: A controlled, audited migration/import path may insert verification_events with `report_version IS NULL` only for historical records that pre-date versioning. New verification events after versioning is active must supply a non-null `report_version` that references an existing `crash_report_versions` row.

### 3.13 black_spot_runs

| Column                         | Type         | Null | Default | Constraints / Notes |
|--------------------------------|--------------|------|---------|---------------------|
| id                             | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| methodology_version            | VARCHAR(64)  | N    |         | |
| parameters                     | JSONB        | N    |         | |
| data_cutoff                    | TIMESTAMPTZ  | N    |         | |
| input_hash                     | CHAR(64)     | N    |         | CHECK (`input_hash` ~ '^[0-9a-f]{64}$') |
| algorithm_implementation       | VARCHAR(128) | Y    |         | Required non-null when status = 'completed' |
| build_digest                   | VARCHAR(128) | Y    |         | Required non-null when status = 'completed' |
| library_versions               | JSONB        | Y    |         | Required non-null when status = 'completed' |
| runtime_versions               | JSONB        | Y    |         | Required non-null when status = 'completed' |
| road_network_dataset_version   | VARCHAR(128) | Y    |         | Required non-null when status = 'completed' |
| reference_dataset_ids          | JSONB        | Y    |         | Required non-null when status = 'completed' |
| coordinate_reference_system    | VARCHAR(32)  | Y    |         | Required non-null when status = 'completed' |
| analysis_configuration         | JSONB        | Y    |         | Required non-null when status = 'completed' |
| deterministic_processing_order | TEXT         | Y    |         | Required non-null when status = 'completed' |
| numerical_precision            | VARCHAR(64)  | Y    |         | Required non-null when status = 'completed' |
| random_seeds                   | JSONB        | Y    |         | |
| started_at                     | TIMESTAMPTZ  | N    |         | |
| completed_at                   | TIMESTAMPTZ  | Y    |         | |
| status                         | VARCHAR(32)  | N    |         | CHECK (`status` IN ('running','completed','failed','cancelled')) |
| created_by                     | UUID         | Y    |         | FOREIGN KEY → users(id) |

**Completion constraint**: When `status = 'completed'` the listed metadata columns must all be non-null.

**Eligible input rule**: Only `crash_reports` where `data_class = 'real'` AND `verification_status = 'verified'`. Input selection against a consistent snapshot.

### 3.14 black_spot_run_inputs (immutable)

| Column               | Type    | Null | Constraints / Notes |
|----------------------|---------|------|---------------------|
| run_id               | UUID    | N    | FOREIGN KEY → black_spot_runs(id) |
| crash_report_id      | UUID    | N    | |
| crash_report_version | INTEGER | N    | CHECK (`crash_report_version` >= 1) |
| PRIMARY KEY (`run_id`, `crash_report_id`) |
| FOREIGN KEY (`crash_report_id`, `crash_report_version`) REFERENCES `crash_report_versions` (`crash_report_id`, `version`) |

### 3.15 black_spot_run_organisations (multi-organisation scope)

| Column          | Type | Null | Constraints / Notes |
|-----------------|------|------|---------------------|
| run_id          | UUID | N    | FOREIGN KEY → black_spot_runs(id) |
| organisation_id | UUID | N    | FOREIGN KEY → organisations(id) |
| PRIMARY KEY (`run_id`, `organisation_id`) |

Records the set of organisations whose data were authorised for the run. Populated atomically by the controlled run-creation procedure.

### 3.16 audit_log (operational)

| Column            | Type         | Null | Default           | Constraints / Notes |
|-------------------|--------------|------|-------------------|---------------------|
| id                | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| event_id          | UUID         | N    |                   | Globally unique |
| stream_id         | VARCHAR(64)  | N    |                   | |
| sequence_number   | BIGINT       | N    |                   | CHECK (`sequence_number` >= 1) |
| actor_id          | UUID         | Y    |                   | |
| executing_service | VARCHAR(64)  | Y    |                   | |
| action            | VARCHAR(64)  | N    |                   | |
| object_type       | VARCHAR(64)  | Y    |                   | |
| object_id         | UUID         | Y    |                   | |
| changes           | JSONB        | Y    |                   | |
| ip_address        | INET         | Y    |                   | Diagnostic only; excluded from hash |
| user_agent        | TEXT         | Y    |                   | Diagnostic only; excluded from hash |
| created_at        | TIMESTAMPTZ  | N    | now()             | |

UNIQUE (`stream_id`, `sequence_number`)  
UNIQUE (`event_id`)

### 3.17 audit_outbox

| Column          | Type         | Null | Default           | Constraints / Notes |
|-----------------|--------------|------|-------------------|---------------------|
| id              | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| event_id        | UUID         | N    |                   | UNIQUE; identical to audit_log.event_id |
| stream_id       | VARCHAR(64)  | N    |                   | Identical to audit_log.stream_id |
| sequence_number | BIGINT       | N    |                   | CHECK (`sequence_number` >= 1); identical to audit_log.sequence_number |
| previous_hash   | CHAR(64)     | N    |                   | NOT NULL; CHECK (`previous_hash` ~ '^[0-9a-f]{64}$') |
| event_hash      | CHAR(64)     | N    |                   | NOT NULL; CHECK (`event_hash` ~ '^[0-9a-f]{64}$') |
| payload         | JSONB        | N    |                   | Exact projection of the corresponding audit_log event |
| delivery_status | VARCHAR(32)  | N    | 'pending'         | CHECK (`delivery_status` IN ('pending','delivered','dead_letter')) |
| created_at      | TIMESTAMPTZ  | N    | now()             | |
| delivered_at    | TIMESTAMPTZ  | Y    |                   | |
| attempts        | INTEGER      | N    | 0                 | CHECK (`attempts` >= 0) |

UNIQUE (`stream_id`, `sequence_number`)  
UNIQUE (`event_id`)

`previous_hash` and `event_hash` are NOT NULL. For the first event on a stream the genesis value (64 zero hex characters) is stored as `previous_hash`.

### 3.18 audit_stream_allocator

| Column        | Type        | Null | Default | Constraints / Notes |
|---------------|-------------|------|---------|---------------------|
| stream_id     | VARCHAR(64) | N    |         | PRIMARY KEY |
| next_sequence | BIGINT      | N    | 1       | CHECK (`next_sequence` >= 1) |

### 3.19 actor_assertion_jti (replay prevention)

| Column     | Type        | Null | Default | Constraints / Notes |
|------------|-------------|------|---------|---------------------|
| jti        | UUID        | N    |         | PRIMARY KEY |
| actor_id   | UUID        | N    |         | FOREIGN KEY → users(id) |
| expires_at | TIMESTAMPTZ | N    |         | |
| created_at | TIMESTAMPTZ | N    | now()   | |

UNIQUE (`jti`). Ordinary roles cannot INSERT, UPDATE or DELETE.

### 3.20 session_identity (trusted non-spoofable identity)

| Column         | Type        | Null | Default | Constraints / Notes |
|----------------|-------------|------|---------|---------------------|
| session_token  | UUID        | N    |         | PRIMARY KEY |
| actor_id       | UUID        | N    |         | FOREIGN KEY → users(id) |
| assertion_jti  | UUID        | N    |         | |
| established_at | TIMESTAMPTZ | N    | now()   | |
| expires_at     | TIMESTAMPTZ | N    |         | |
| revoked_at     | TIMESTAMPTZ | Y    |         | Explicit revocation |

Ordinary roles have no INSERT, UPDATE, DELETE or TRUNCATE privilege. Only the SECURITY DEFINER function `establish_trusted_actor` (and a controlled revoke/cleanup path) may write rows.

### 3.21 idempotency_keys

| Column            | Type         | Null | Default           | Constraints / Notes |
|-------------------|--------------|------|-------------------|---------------------|
| id                | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| key               | VARCHAR(255) | N    |                   | |
| scope_type        | VARCHAR(32)  | N    |                   | CHECK (`scope_type` IN ('user','anonymous','organisation')) |
| scope_id          | VARCHAR(128) | N    |                   | Protected identifier |
| endpoint          | VARCHAR(128) | N    |                   | |
| request_hash      | CHAR(64)     | N    |                   | CHECK (`request_hash` ~ '^[0-9a-f]{64}$') |
| response_status   | INTEGER      | Y    |                   | |
| response_body     | JSONB        | Y    |                   | |
| state             | VARCHAR(16)  | N    | 'in_progress'     | CHECK (`state` IN ('in_progress','completed')) |
| owner_token       | UUID         | Y    |                   | Fencing token |
| fencing_generation| BIGINT       | N    | 0                 | Monotonically increasing generation |
| lease_expires_at  | TIMESTAMPTZ  | Y    |                   | |
| created_at        | TIMESTAMPTZ  | N    | now()             | |
| expires_at        | TIMESTAMPTZ  | N    |                   | |

UNIQUE (`scope_type`, `scope_id`, `endpoint`, `key`)

### 3.22 import_batches

| Column                 | Type         | Null | Default           | Constraints / Notes |
|------------------------|--------------|------|-------------------|---------------------|
| id                     | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| source_organisation_id | UUID         | Y    |                   | FOREIGN KEY → organisations(id) |
| source_ref             | VARCHAR(255) | Y    |                   | |
| record_count           | INTEGER      | Y    |                   | CHECK (`record_count` IS NULL OR `record_count` >= 0) |
| status                 | VARCHAR(32)  | N    |                   | OPEN (domain vocabulary) |
| imported_by            | UUID         | Y    |                   | FOREIGN KEY → users(id) |
| created_at             | TIMESTAMPTZ  | N    | now()             | |
| notes                  | TEXT         | Y    |                   | |

### 3.23 data_subject_requests

| Column          | Type         | Null | Default           | Constraints / Notes |
|-----------------|--------------|------|-------------------|---------------------|
| id              | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| request_type    | VARCHAR(32)  | N    |                   | OPEN (domain vocabulary) |
| subject_ref     | VARCHAR(255) | Y    |                   | |
| status          | VARCHAR(32)  | N    |                   | OPEN (domain vocabulary) |
| organisation_id | UUID         | Y    |                   | FOREIGN KEY → organisations(id); scope of the request |
| requested_by    | UUID         | Y    |                   | FOREIGN KEY → users(id) |
| requested_at    | TIMESTAMPTZ  | N    | now()             | |
| completed_at    | TIMESTAMPTZ  | Y    |                   | |
| handled_by      | UUID         | Y    |                   | FOREIGN KEY → users(id) |
| notes           | TEXT         | Y    |                   | |

### 3.24 sensitive_export_requests

| Column          | Type         | Null | Default           | Constraints / Notes |
|-----------------|--------------|------|-------------------|---------------------|
| id              | UUID         | N    | gen_random_uuid() | PRIMARY KEY |
| requested_by    | UUID         | N    |                   | FOREIGN KEY → users(id) |
| organisation_id | UUID         | Y    |                   | FOREIGN KEY → organisations(id); primary organisation scope of the export |
| purpose         | TEXT         | N    |                   | |
| status          | VARCHAR(32)  | N    |                   | CHECK (`status` IN ('pending_approval','approved','rejected','executed')) |
| approved_by     | UUID         | Y    |                   | FOREIGN KEY → users(id) |
| executed_at     | TIMESTAMPTZ  | Y    |                   | |
| download_count  | INTEGER      | N    | 0                 | CHECK (`download_count` >= 0) |
| created_at      | TIMESTAMPTZ  | N    | now()             | |

### 3.25 Reference / vocabulary tables

Placeholder structures only. Exact values remain OPEN (domain expert) and are not invented. Access is read-only for ordinary authenticated roles that need the controlled vocabulary; writes occur only through controlled administrative procedures.

---

## 4. Trusted Identity Mechanism (Resolved)

**Exact helper signatures (zero-argument for RLS convenience):**

- `current_session_token()` → uuid or NULL  
  Reads the request-scoped custom GUC `app.session_token` (or equivalent). Returns NULL if the GUC is unset or empty.

- `current_trusted_actor_id()` → uuid or NULL  
  Calls `current_session_token()`, then looks up `session_identity` by primary key. Returns `actor_id` only when the row exists, `expires_at > now()`, and `revoked_at IS NULL`. Otherwise returns NULL.

**RLS identity expression used by every policy:**

```
current_trusted_actor_id()
```

No parameter is passed inside the policy text. The zero-argument helper obtains the token from the GUC and authenticates it against `session_identity`.

**Transaction-local setting and cleanup (transaction pooling):**

1. At the start of each request the application (or connection middleware) calls `establish_trusted_actor(assertion)` which returns a new `session_token` and inserts the corresponding `session_identity` row.
2. The application then executes `SET LOCAL app.session_token = '<token>'` inside the same transaction (or at the beginning of the request transaction). `SET LOCAL` ensures the setting is discarded at transaction end, making the design compatible with transaction pooling.
3. All subsequent statements in that transaction see the token via `current_session_token()`.
4. At the end of the request the application may optionally call a controlled revoke procedure; otherwise the row simply expires according to `expires_at`.

**Fail-closed**: Any missing, invalid, expired or revoked token causes `current_trusted_actor_id()` to return NULL. All organisation-scoped policies evaluate to false. Zero access is granted.

**SECURITY DEFINER helpers and FORCE RLS:**

- Helper functions that need to read `session_identity`, `user_roles` and `roles` are owned by a dedicated privileged role (`security_helpers_owner`).
- That role is granted SELECT only on the three tables it must read; it does **not** hold BYPASSRLS.
- The functions are declared SECURITY DEFINER with a fixed non-writable `search_path` that contains only the schemas they are permitted to resolve.
- Because the functions run as their owner they can read the protected identity and role tables. They never write to operational data tables and therefore do not need to bypass RLS on those tables.
- Controlled write procedures that must insert or update protected data are also SECURITY DEFINER, owned by a separate role that has been granted the precise INSERT/UPDATE privileges required on the target tables **and** is subject to FORCE RLS. The procedure itself evaluates the same organisation-scope predicates that the RLS policies would evaluate, so the write is authorised only when the actor would have been allowed to perform it under RLS. This avoids granting broad BYPASSRLS while still permitting the controlled path to succeed.

---

## 5. Complete RLS Policy Inventory

FORCE ROW LEVEL SECURITY is enabled on every table listed below. Table owners are subject to the policies unless they also hold `BYPASSRLS` (restricted to audited break-glass roles).

**Common helper predicates (all zero-argument or taking only the actor returned by `current_trusted_actor_id()`):**

- `actor = current_trusted_actor_id()`
- `orgs = actor_organisation_ids(actor)`
- `has_global = actor_has_global_privilege(actor)`
- `has_unassigned = actor_has_unassigned_privilege(actor)`
- `has_verification = actor_has_verification_authority(actor, report_org)`

### 5.1 organisations

- SELECT (USING): actor has any active role in the organisation OR has_global.
- INSERT / UPDATE / DELETE: direct DML prohibited. Only controlled administrative procedures may write.

### 5.2 users

- SELECT / UPDATE (USING + WITH CHECK): `id = actor` OR (administrative privilege within the target user’s organisation scope).
- INSERT: direct DML prohibited. Only controlled procedures may create users.
- DELETE: soft-delete only via controlled procedure.

### 5.3 roles

- SELECT: any authenticated actor may read the role catalogue (needed for privilege checks).
- INSERT / UPDATE / DELETE: direct DML prohibited. Only controlled administrative procedures may write.

### 5.4 user_roles

- SELECT (USING): own rows (`user_id = actor`) OR role-management privilege in the relevant organisation.
- INSERT / UPDATE / DELETE: direct DML prohibited. Only controlled procedures that verify caller authority may grant or revoke roles.

### 5.5 crash_reports

- SELECT / UPDATE / DELETE (USING):  
  (`organisation_id IS NOT NULL AND organisation_id IN orgs`)  
  OR (`organisation_id IS NULL AND has_unassigned`)  
  OR has_global.
- INSERT (WITH CHECK): same predicate; performed only through controlled procedures that set `organisation_id` from the caller’s permitted set.
- Missing identity → no rows.

### 5.6 crash_location_originals

- SELECT: constrained by existence of a parent `crash_reports` row that satisfies the crash_reports SELECT policy (policy expression joins to parent).
- INSERT: only by the controlled report-creation procedure (same transaction as the parent insert).
- UPDATE / DELETE: direct DML prohibited for all operational roles (immutability).

### 5.7 crash_location_corrections

- SELECT / INSERT: constrained by parent crash_reports visibility.
- UPDATE / DELETE: direct DML prohibited; corrections are append-only via controlled procedure.

### 5.8 crash_parties / 5.9 crash_casualties

- SELECT / INSERT / UPDATE / DELETE: constrained by parent crash_reports visibility. All mutations occur inside controlled procedures that first lock the parent row.

### 5.10 crash_report_versions

- SELECT: constrained by parent crash_reports visibility.
- INSERT: only by the controlled versioning procedure.
- UPDATE / DELETE: direct DML prohibited (immutability).

### 5.11 evidence

- SELECT / INSERT: constrained by parent crash_reports visibility.
- UPDATE / DELETE: restricted; malware-scan status updates via controlled service procedure only.

### 5.12 verification_events

- SELECT: constrained by parent crash_reports visibility.
- INSERT: only by the controlled verification procedure (which also enforces submitter–verifier separation).
- UPDATE / DELETE: direct DML prohibited (append-only).

### 5.13 black_spot_runs

- SELECT (USING): the actor is the creator OR the actor possesses an explicit global-analytics privilege OR the actor has a role that is authorised for run-metadata visibility on at least one organisation linked to the run (see Section 8 for the stricter input-visibility rule).
- INSERT: controlled procedure that also populates black_spot_run_organisations.
- UPDATE / DELETE: revoked for operational roles once status = 'completed'; while running only the creating service role under controlled procedures.

### 5.14 black_spot_run_inputs

- SELECT (USING): the actor must be authorised for the **specific report** that the input references (i.e. the report’s organisation_id must be in the actor’s organisation set, or the actor holds global analytics privilege that explicitly includes input-level access). Membership in the run’s organisation list alone is **not** sufficient to see another organisation’s report-level input.
- INSERT: only by the controlled run-creation procedure.
- UPDATE / DELETE: direct DML prohibited after the run is completed.

### 5.15 black_spot_run_organisations

- SELECT: follows the parent black_spot_runs metadata visibility rule.
- INSERT: only by the controlled run-creation procedure.
- UPDATE / DELETE: direct DML prohibited after the run is completed.

### 5.16 audit_log / 5.17 audit_outbox / 5.18 audit_stream_allocator

- SELECT: granted only to a dual-controlled audit-reader role.
- INSERT / UPDATE / DELETE: direct DML prohibited for ordinary roles. All writes occur exclusively through the transactional allocation path (SECURITY DEFINER).

### 5.19 actor_assertion_jti / 5.20 session_identity

- SELECT / INSERT / UPDATE / DELETE: direct DML prohibited for ordinary roles. Only the designated SECURITY DEFINER identity functions and a controlled cleanup/revoke job may write. SELECT may be granted to a dual-controlled audit-reader role if required.

### 5.21 idempotency_keys

- Scope derivation:  
  - scope_type = 'user' → scope_id must equal the actor’s user id;  
  - scope_type = 'organisation' → scope_id must be in orgs;  
  - scope_type = 'anonymous' → scope_id must match the protected pseudonymous identifier established for the session (never a raw IP).
- SELECT / INSERT / UPDATE / DELETE permitted only for rows whose scope matches the actor under the rules above. Mutations that claim or finalise a key occur inside controlled procedures that also perform the fencing checks of Section 10.

### 5.22 import_batches

- SELECT / UPDATE: source_organisation_id IN orgs OR has_global.
- INSERT: controlled procedures; WITH CHECK enforces the same scope. Organisation consistency between the batch and the reports it creates is enforced by a trigger / controlled procedure.

### 5.23 data_subject_requests / 5.24 sensitive_export_requests

- Organisation scope source: the organisation_id column.
- SELECT / UPDATE: organisation_id IN orgs OR the request was created by the actor OR global handling privilege.
- INSERT: controlled procedures; organisation_id taken from the caller’s permitted set.
- Status transitions only through controlled procedures.

### 5.25 Reference / vocabulary tables

- SELECT: any authenticated actor that needs the controlled vocabulary.
- INSERT / UPDATE / DELETE: controlled administrative procedures only.

**Service accounts and background jobs** obtain a session_token via the same establish_trusted_actor path (using a service assertion) and are therefore subject to identical policies. Their organisation scope is defined by the active user_roles (or equivalent service-role mapping) associated with the service principal.

---

## 6. Helper-Function and SECURITY DEFINER Execution Model

**Dedicated function-owner role** (`security_helpers_owner`):

- Granted SELECT only on session_identity, user_roles and roles.
- Does **not** hold BYPASSRLS.
- Owns the zero-argument helpers current_session_token, current_trusted_actor_id, actor_organisation_ids, actor_has_global_privilege, actor_has_unassigned_privilege, actor_has_verification_authority.
- Functions are SECURITY DEFINER with fixed non-writable search_path limited to the schemas they are permitted to resolve.
- Because they run as their owner they can read the three protected tables without recursive RLS failure on those tables. They never write operational data.

**Controlled write procedures** (report creation, versioning, verification, casualty changes, etc.):

- Owned by a separate role (`controlled_write_owner`) that has been granted the precise INSERT/UPDATE privileges required on the target tables.
- That role is subject to FORCE RLS. The procedure itself evaluates the same organisation-scope predicates that the RLS policies evaluate, so a write succeeds only when the actor would have been allowed to perform it under RLS.
- This design avoids granting broad BYPASSRLS while still permitting authorised controlled writes.

**Recursion prevention**: Helpers never call back into policies that would re-enter the same helper. Controlled procedures evaluate predicates directly rather than relying on a recursive policy evaluation.

**Caller protection**: Function inputs are not taken from untrusted search_path resolution; all object references are schema-qualified. Ordinary roles cannot alter the function definitions or the fixed search_path.

---

## 7. Anonymous Intake and Service Identities

**Unauthenticated public submissions**:

- Accepted only through a dedicated controlled SECURITY DEFINER procedure that does **not** require a prior session_identity row.
- The procedure creates the crash_report with organisation_id IS NULL (unassigned) and data_class set according to server policy.
- The procedure generates a protected pseudonymous anonymous scope identifier (HMAC of a stable client fingerprint or equivalent; raw IP addresses are never stored as the scope key) and uses it for the corresponding idempotency_keys row.
- The newly created report is visible only to actors that possess the explicit unassigned-report privilege (or global privilege). Ordinary organisation-scoped users never see unassigned records.
- Organisation assignment of an unassigned report is itself an audited controlled action.

**Service identities**:

- Represented as ordinary users rows that are flagged as service principals (or as a parallel service_principals structure if later required; for Phase 1 a users row with a dedicated role is sufficient).
- Authenticated by presenting a service assertion to establish_trusted_actor, obtaining a session_token exactly as a human actor does.
- Revocation is performed by setting revoked_at on the corresponding session_identity rows and/or by revoking the service’s user_roles.
- Service principals are subject to the same RLS policies; their organisation scope is defined by the active user_roles granted to them.

No institutional permissions or access arrangements are invented.

---

## 8. Cross-Organisation Black-Spot Isolation

**Run metadata visibility** (black_spot_runs, black_spot_run_organisations):

- An actor may see run metadata if the actor is the creator, or holds an explicit global-analytics privilege, or is authorised for run-metadata visibility on at least one organisation linked to the run.

**Input-record visibility** (black_spot_run_inputs):

- An actor may see a specific input row only when the actor is authorised for the **underlying crash report** (i.e. the report’s organisation_id is in the actor’s organisation set, or the actor holds a global-analytics privilege that explicitly includes input-level access).
- Membership in the run’s organisation list alone does **not** grant visibility of another organisation’s report-level inputs.
- Consequently a multi-organisation run never automatically exposes every participating organisation’s report data to every participant.

**Background processing**: runs under a service identity whose organisation scope is explicitly defined and audited; it cannot access organisations outside that set.

Global analytics access that includes input-level data requires an explicit authorised privilege; it is not implied by ordinary organisation membership.

---

## 9. Casualty Integrity

**Exact meanings**:

| Status            | Meaning                                      | Permitted casualty-row count |
|-------------------|----------------------------------------------|------------------------------|
| confirmed_none    | Explicitly assessed as zero casualties       | Exactly 0                    |
| recorded          | At least one casualty has been recorded      | ≥ 1                          |
| unknown           | Information is incomplete; rows may exist    | Any (including 0)            |
| not_assessed      | Default; never interpreted as zero           | Any (including 0)            |

All changes to casualty rows or to casualty_assessment_status occur only through controlled SECURITY DEFINER procedures that first acquire the parent crash_reports row lock. Deferred constraint triggers validate the four-state row-count rules at commit. Ordinary, administrative, import and break-glass paths cannot bypass the lock or the deferred validation.

---

## 10. Absolute Submitter–Verifier Separation

Verification transitions to `verified` occur exclusively through a controlled SECURITY DEFINER procedure that, in a single atomic transaction:

1. Validates the independently authenticated actor (via current_trusted_actor_id()).
2. Confirms the actor is active.
3. Confirms the actor possesses an active role explicitly authorised to perform verification.
4. Confirms organisation or global authority for the target report.
5. Confirms the report identity and report_version.
6. Confirms actor_id ≠ crash_reports.reporter_id.
7. Sets verified_by and inserts the verification_events row.

Ordinary, administrative and break-glass roles have no direct UPDATE privilege on verification_status / verified_by and cannot insert a verification_events row that records a transition to verified outside this procedure.

---

## 11. Idempotency Fencing (Lease-Expiry Race Closed)

**Guarantee**: At-least-once delivery with deterministic idempotent processing. A stale worker cannot commit business changes after losing ownership, even if its lease expires while its business transaction is still running.

**Complete concurrency protocol**:

1. **Atomic creation / claim** (short transaction under row lock):  
   - SELECT … FOR UPDATE the idempotency_keys row (or INSERT if absent).  
   - If state = 'completed' and same request_hash → return stored response.  
   - If state = 'completed' and different request_hash → HTTP 409.  
   - If state = 'in_progress' and lease still valid and fencing_generation belongs to another worker → return retryable “in progress”.  
   - Otherwise take ownership: set owner_token = new random token, increment fencing_generation, set lease_expires_at = now() + lease_interval, state = 'in_progress'.  
   - COMMIT. Caller holds the current fencing_generation.

2. **Business mutation** (separate or same transaction):  
   - Before any business mutation the transaction must re-lock the idempotency row and re-validate:  
     – owner_token matches the caller’s token, **and**  
     – fencing_generation matches the generation obtained at claim time, **and**  
     – lease_expires_at > statement_timestamp() (or an equivalent transaction-time check).  
   - If any check fails → ROLLBACK; no business changes are committed.  
   - On success, business database changes and the finalisation of the idempotency row (state = 'completed', response stored, fencing_generation recorded) are committed atomically when the changes are purely database-local.  
   - A deferred constraint trigger (or equivalent commit-time check) re-validates the fencing_generation and lease before the transaction is allowed to commit. This closes the race in which the lease expires after the initial check but before commit.

3. **Lease renewal**: The owner may renew lease_expires_at under a COMPARE-AND-SWAP that also verifies the current fencing_generation.

4. **Takeover**: Another worker may take ownership only after the lease has expired; it obtains a new fencing_generation. Any earlier transaction that still holds a row lock will discover the generation mismatch at its commit-time validation and will roll back.

5. **Database-clock semantics**: Lease comparisons use statement_timestamp() (or clock_timestamp() consistently) so that the same transaction sees a stable view of “now”. Wall-clock skew between clients is irrelevant because the authoritative clock is the database server’s.

A stale worker is therefore prevented from committing even when its lease expires during its business transaction: the commit-time validation fails and the entire transaction is rolled back.

External side-effects continue to rely on the transactional outbox and downstream idempotency.

---

## 12. Audit Hash and Outbox Completeness

**previous_hash and event_hash** are NOT NULL in audit_outbox. For the first event on a stream the genesis value (64 zero hex characters) is stored as previous_hash.

**Canonical event_hash construction** (SHA-256 over length-prefixed fields):

Field order and encoding:

1. event_id — 16 raw UUID bytes  
2. stream_id — UTF-8 bytes  
3. sequence_number — 8-byte big-endian unsigned integer  
4. previous_hash — 32 raw bytes  
5. actor_id — 16 raw UUID bytes, or single 0x00 if null  
6. executing_service — UTF-8 bytes, or single 0x00 if null  
7. action — UTF-8 bytes  
8. object_type — UTF-8 bytes, or single 0x00 if null  
9. object_id — 16 raw UUID bytes, or single 0x00 if null  
10. changes — UTF-8 bytes of RFC 8785 / JCS canonical JSON, or single 0x00 if null  
11. created_at — UTF-8 bytes of ISO-8601 string with exactly millisecond precision and Z suffix  

SQL NULL is represented by the single 0x00 byte. JSON null inside the changes document follows RFC 8785 rules. Binary values are not present in the hashed fields.

ip_address and user_agent are stored in audit_log for operational diagnostics but are **excluded** from the hash.

**Tip locking and hash computation**:

- The allocator row is locked (SELECT … FOR UPDATE).  
- The current tip’s event_hash (or the genesis value if the stream is new) becomes previous_hash.  
- The new event’s canonical bytes are assembled and hashed; the resulting event_hash is written into the audit_outbox row in the same transaction.  
- Both audit_log and audit_outbox rows are inserted with matching event_id / stream_id / sequence_number.  
- Deferred constraints verify exact correspondence and non-null hashes before commit.

Hashed fields (event_id, stream_id, sequence_number, previous_hash, event_hash, payload projection) are immutable after insertion; ordinary roles have no UPDATE privilege on them.

**Independent-store rules** remain: atomic serialised appends, uniqueness, predecessor validation, same-event-id identical-hash success, different-hash dead-letter, gap detection without invented events, dual-controlled resolution of dead letters.

---

## 13. Report-Version Snapshots and Material Changes

snapshot JSONB contains every material scalar field listed in Section 3.5 plus the complete set of crash_parties and crash_casualties rows as they existed at the moment of the snapshot.

Any material change (including party/casualty mutations) is performed inside a controlled procedure that locks the parent report, applies the change, increments version, inserts the new snapshot and updates crash_reports.version atomically. Historical version rows remain immutable.

**Initial records** (commit-time enforcement): Every committed crash_report must have exactly one crash_location_originals row (location may be NULL) and a crash_report_versions row for version 1; crash_reports.version must equal the latest version snapshot. Deferred constraint triggers enforce this.

Verification changes, report versioning and the corresponding audit events occur in the same transaction.

---

## 14. Black-Spot Reproducibility and Immutability

**Input-set reproducibility**: input_hash is the SHA-256 of a length-prefixed canonical byte sequence of ordered (crash_report_id, version) pairs + methodology_version + RFC 8785 parameters JSON + data_cutoff (millisecond Z).

**Calculation reproducibility**: completed runs record methodology version, build digest, library/runtime versions, road-network and reference dataset identifiers, CRS, analysis configuration, deterministic processing order, numerical precision and random seeds (when used).

Completed runs and their input rows are immutable under ordinary and break-glass operational paths (UPDATE/DELETE privileges revoked). No operational path can alter a completed run.

---

## 15. Server-Controlled data_class

Ordinary application roles have no INSERT or UPDATE privilege that allows arbitrary setting of data_class. Creation occurs only through controlled write paths. Simulated and test records are permanently excluded from official verified analytics and black-spot calculations.

---

## 16. Registration HMAC Protection (Exact Normalisation)

Normalisation order:  
1. Unicode NFKC.  
2. Unicode uppercase.  
3. Retain only A–Z0–9.  
4. UTF-8 bytes.  
5. Reject empty result.

Representation: `<key_version>:<hmac_hex>` (64 lowercase hex). Keys held only in a protected secret store. Constant-time comparison. Audited rotation. Raw registration values never appear in ordinary tables, analytics, logs or exports.

---

## 17. SECURITY DEFINER Procedure Hardening

Every SECURITY DEFINER procedure must:

- Be owned by a dedicated privileged role not used for ordinary application connections.
- Declare an explicit non-writable search_path.
- Use schema-qualified references.
- Grant EXECUTE only to the specific roles that require it.
- Perform no untrusted object creation.
- Hold only the least privileges required for its purpose.

---

## 18. Independently Administered Privileged-Access Monitoring

Monitoring is performed by an agent or service outside the primary database superuser’s control (OS-level / cloud control-plane / dedicated sidecar). Events are exported continuously to an independently administered, append-only destination. Missing intervals and logging-configuration changes are detected independently. Residual risk while a single individual controls all privileged credentials remains OPEN.

---

## 19. Organisation Isolation Summary

- Writes: Direct DML revoked; controlled SECURITY DEFINER procedures evaluate the same organisation-scope predicates that RLS would evaluate.
- Reads: FORCE RLS on every protected table; policies obtain actor identity from the non-spoofable session_identity table via the zero-argument current_trusted_actor_id().
- BYPASSRLS restricted to audited break-glass roles.
- Unassigned records protected by explicit privilege.
- Service accounts subject to the same policies.
- Multi-organisation black-spot input visibility is restricted to the actor’s own organisation (or explicit global-analytics privilege); run membership alone does not expose other organisations’ report data.
- No geographic polygon enforcement in the pilot.

---

## 20. Relationship Overview

- organisations 1 — * users (optional home)
- organisations 1 — * user_roles (authoritative scope)
- organisations 1 — * crash_reports (nullable for anonymous/unassigned)
- crash_reports 1 — 1 crash_location_originals
- crash_reports 1 — * crash_location_corrections
- crash_reports 1 — * crash_parties
- crash_reports 1 — * crash_casualties
- crash_casualties (crash_report_id, party_id) → crash_parties (crash_report_id, id) when party_id present
- crash_reports 1 — * crash_report_versions
- verification_events (crash_report_id, report_version) → crash_report_versions when report_version present
- verification_events.actor_id → users(id)
- black_spot_runs 1 — * black_spot_run_inputs
- black_spot_runs 1 — * black_spot_run_organisations
- black_spot_run_inputs → crash_report_versions via composite FK
- audit_log and audit_outbox share event_id / stream_id / sequence_number (exactly one each per event; hashes NOT NULL)
- session_identity holds the non-spoofable actor identity keyed by session_token
- actor_assertion_jti records every accepted assertion for replay prevention

---

## 21. Database Constraints vs Application Invariants

**Database-enforced**
- All primary keys, foreign keys (including composite FKs), unique constraints, partial unique indexes, CHECK constraints.
- Deferred triggers for initial location original (including NULL), initial version-1 snapshot, version consistency, material-change versioning, casualty-state vs row-count rules, exactly-one audit_log/outbox correspondence, and commit-time fencing validation.
- SECURITY DEFINER procedures (hardened) + signed-assertion verification + atomic jti insertion + active-role and organisation-scope checks + absolute submitter–verifier inequality.
- Privilege revocation on protected tables and columns.
- FORCE ROW LEVEL SECURITY with the complete command-specific policy set.
- Non-spoofable session_identity table (GUC is transport only).
- Independent external monitoring of privileged access.
- Server-controlled data_class.
- Completed black-spot run and input immutability.
- previous_hash / event_hash NOT NULL with genesis handling.

**Application-level invariants**
- Organisation-scope filtering reinforced by the hybrid design.
- Immutability of originals, versions and completed run inputs.
- Idempotency with fencing generation + commit-time validation, identical replay and HTTP 409.
- Legal-erasure interventions separately audited.
- Exclusion of simulated/test records from official analytics.

---

## 22. Transaction and Concurrency Rules

- crash_report creation + location_originals + version-1 snapshot in one transaction; deferred triggers validate at commit.
- Material modifications lock the report row, increment version, insert the full snapshot and update version atomically.
- Casualty/assessment changes acquire the parent row lock via controlled procedures; deferred validation runs at commit.
- Audit sequence allocation, audit_log and audit_outbox inserts occur in the same transaction; exactly-one correspondence and non-null hashes enforced at commit.
- Independent-store appends are atomic and serialised per stream.
- Idempotency: ownership claim under lock, re-validation of fencing generation and lease before any business mutation, deferred commit-time validation; stale workers cannot commit after losing ownership.
- Actor-assertion jti insertion is atomic.
- Verification changes, report versioning and the corresponding audit events occur in the same transaction.

---

## 23. Requirement Traceability Matrix (summary)

| Requirement area                | Primary structures / mechanisms |
|---------------------------------|---------------------------------|
| Data classification             | crash_reports.data_class + controlled INSERT/UPDATE paths + privilege restrictions |
| Verification + submitter rule   | hardened SECURITY DEFINER procedure + signed actor assertion + atomic jti + active-role + organisation-scope + absolute inequality check (including break-glass) |
| Location original + correction  | crash_location_originals (exactly one, including NULL) + deferred trigger + crash_location_corrections |
| Casualty consistency            | deferred DB checks on four exact state meanings + parent-row locking via controlled procedures |
| Organisation isolation          | Non-spoofable session_identity (GUC transport only) + FORCE RLS on every protected table (command-specific USING/WITH CHECK) + controlled procedures that evaluate the same predicates + BYPASSRLS restricted + independent external monitoring |
| Historical versioning           | crash_report_versions + full snapshot of all material fields + atomic versioning procedures + initial version-1 enforcement |
| Verification-event integrity    | Composite FK to crash_report_versions; mandatory actor FK; authorising role/org recorded; legacy NULL only under controlled exception |
| Black-spot reproducibility      | black_spot_runs, black_spot_run_inputs, black_spot_run_organisations, length-prefixed input_hash, eligible-input rule, calculation metadata, immutability; input visibility restricted to actor’s own organisation |
| Audit + outbox + sequence       | audit_log, audit_outbox (hashes NOT NULL), allocator, exactly-one correspondence at commit, independent store, length-prefixed hash construction including previous_hash, genesis handling, retry/reconciliation/dead-letter |
| Idempotency                     | Fencing generation + ownership re-validation + deferred commit-time validation + identical replay + HTTP 409 + crash recovery; at-least-once with idempotent processing |
| Evidence & sensitive export     | evidence, sensitive_export_requests (with organisation_id) + mandatory audit events |
| Import integrity                | import_batches + organisation-consistency trigger / controlled procedure |
| Vehicle registration privacy    | registration_ref with key-version + exact normalisation order + protected key access |
| Privileged access monitoring    | External independently administered agent; continuous export; detection of logging-configuration changes; residual dual-control limitation acknowledged |
| Anonymous intake                | Controlled procedure; protected pseudonymous scope (never raw IP); unassigned records visible only to explicit privilege |

---

## 24. Open Decisions and Source-Verification Limitations

**Still OPEN (not invented)**
- Controlled vocabulary values for vehicle_type, cause, protection, import_batches.status, data_subject_requests.request_type/status, etc. (domain expert).
- Retention periods and legal-hold rules (legal counsel).
- Concrete dual-administration arrangements while the team is one person (product owner). Residual risk that a single individual currently holds all privileged credentials is acknowledged and remains OPEN.
- Production channels authorised to create data_class = 'real' (product owner).
- Analyst visibility of under_review records and need for an Importer role (product owner).
- Exact cryptographic library and key-distribution method for the signed actor assertion (technical implementation choice).
- Whether domain practice should further restrict casualty rows while status = 'not_assessed' (domain expert).
- Precise list of role codes that confer verification authority (product owner / domain).

**SOURCE VERIFICATION OUTSTANDING**  
All items that depend on the missing original Version 1.1 source remain outstanding. No claim of access to that source is made.

---

## 25. Revision 12 → Revision 13 Change Log

1. **Trusted identity implementation contradiction resolved**  
   Defined zero-argument helpers `current_session_token()` and `current_trusted_actor_id()`. The GUC is used solely as transport; authentication is performed against `session_identity`. RLS policies use the zero-argument expression. Transaction-local `SET LOCAL` provides pooling compatibility. SECURITY DEFINER helpers read protected identity/role tables under a dedicated owner that does not hold BYPASSRLS; controlled write procedures evaluate the same predicates that RLS would evaluate, avoiding broad BYPASSRLS.

2. **Complete RLS policy inventory**  
   Explicit SELECT / INSERT / UPDATE / DELETE behaviour (with USING / WITH CHECK where applicable) provided for every table in Section 3, including roles, crash_location_corrections, reference tables, black_spot_run_inputs, black_spot_run_organisations, audit_stream_allocator, actor_assertion_jti, session_identity and all others. Where direct DML is prohibited the controlled-procedure path is stated. No table is described as covered merely by “following its parent”.

3. **Helper-function and SECURITY DEFINER execution**  
   Dedicated function-owner role with minimum SELECT privileges and no BYPASSRLS. Controlled-write owner subject to FORCE RLS but authorised by evaluating the same organisation-scope predicates. Recursion prevented; search_path fixed and schema-qualified; callers cannot alter function behaviour.

4. **Anonymous intake and service identities**  
   Complete access path: unauthenticated submissions accepted only through a controlled procedure that creates unassigned reports and a protected pseudonymous scope (never raw IP). Organisation assignment is an audited controlled action. Service principals are ordinary users (or equivalent) authenticated via the same assertion path and subject to the same RLS policies.

5. **Cross-organisation black-spot isolation**  
   Run metadata visibility is distinguished from input-record visibility. An actor may see a black_spot_run_inputs row only when authorised for the underlying crash report’s organisation (or explicit global-analytics privilege that includes input-level access). Membership in the run’s organisation list alone does not expose other organisations’ report data.

6. **Idempotency fencing — lease-expiry race closed**  
   Introduced a monotonically increasing `fencing_generation`. Ownership is re-validated (token + generation + lease) before any business mutation. A deferred commit-time validation re-checks generation and lease before the transaction is allowed to commit. A stale worker whose lease expires during its business transaction fails the commit-time check and rolls back every business mutation. Database-clock semantics and takeover behaviour are defined.

7. **Audit hash and outbox completeness**  
   `previous_hash` and `event_hash` are NOT NULL. Genesis value (64 zero hex) is stored for the first event. Tip is obtained under allocator lock; hash is computed and persisted in the same transaction. Exact length-prefix rules, field encodings, SQL-NULL representation (0x00), RFC 8785 JSON, and exclusion of ip_address/user_agent are specified. Hashed fields are immutable after insertion. Independent-store rules remain consistent with the schema.

8. **Full-document integrity review**  
   All 25 table definitions rechecked. Foreign-key uniqueness, nullable organisation/anonymous relationships, import organisation-consistency rules, direct-DML versus controlled-procedure permissions, material-field list for version snapshots, atomicity of verification/versioning/audit, completed black-spot immutability, absence of unintended cross-organisation access, and accuracy of the traceability matrix verified. No existing requirements were silently removed.

The complete specification was rechecked for internal contradictions. Valid accepted decisions and Phase 1 boundaries have been preserved. Unresolved legal, governance, institutional and source-verification matters remain explicitly OPEN. No design is claimed to be implementable beyond the rules that are actually specified.

---

**End of Deliverable 1 Revision 13**

**Documentation only.** No SQL, migrations, application code, project files, deployment packages or real-data processing.

**Status: REVISION 13 — SUBMITTED FOR INDEPENDENT REVIEW. NOT APPROVED.**

Do not begin Deliverable 2 until independent review and approval of this Deliverable 1.  
Project owner Kasumba Sudic retains full decision and approval authority.