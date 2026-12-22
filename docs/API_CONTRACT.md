# SafeRoad UG — API Contract (Current Implemented Surface)

**Version:** v1  
**Status:** Authenticated API with report read/create and an optional server-side MAYA gateway; not a complete product API.

All endpoints are served under `/api/v1/`. JSON is used for request and response bodies.

## Authentication

### Obtain CSRF token

`GET /api/v1/auth/csrf/`

Response:

```json
{"csrfToken":"<token>"}
```

For unsafe browser requests, send the token in the `X-CSRFToken` header. The CSRF cookie is HttpOnly; clients should use the token returned in the response body.

### Login

`POST /api/v1/auth/login/`

Request:

```json
{"identifier":"user@example.invalid","password":"<password>"}
```

The identifier may be an email address or phone number. The response contains user ID, basic profile fields and the user's primary organisation ID. Invalid credentials use a generic response. Login is rate-limited by IP, account identifier and IP/identifier pair through Redis. The session's CSRF token is rotated at login; clients must fetch a fresh token after successful login.

### Current identity

`GET /api/v1/auth/me/`

Requires an authenticated session. Returns ID, full name, email, phone and primary organisation ID.

### Logout

`POST /api/v1/auth/logout/`

Requires an authenticated session and fresh CSRF token. Revokes the current database actor session and flushes the Django session.

## Incident reports

### List

`GET /api/v1/reports/`

Requires an authenticated session and appropriate organisation capability.

Supported query parameters:

| Parameter | Meaning |
|---|---|
| `severity` | Filter by a valid incident severity |
| `verification_status` | Filter by a valid verification state |
| `occurred_after` | Inclusive ISO-8601 timestamp with timezone |
| `occurred_before` | Inclusive ISO-8601 timestamp with timezone |
| `limit` | 1–100; default 50 |
| `offset` | 0–10000; default 0 |

The response includes `total`, `limit`, `offset` and `results`. The database applies RLS; counts and rows are scoped to the actor's active organisation grants and capabilities.

### Detail

`GET /api/v1/reports/{id}/`

Returns a visible report. A report outside the actor's authorised scope is not disclosed and returns 404.

### Create a report

`POST /api/v1/reports/`

Requires an authenticated session, the organisation's `report.create` capability, a CSRF token and a unique `Idempotency-Key` header.

Accepted request fields:

| Field | Requirement |
|---|---|
| `organisation_id` | Required UUID |
| `occurred_at` | Required ISO-8601 timestamp with timezone; future times beyond the configured tolerance are rejected |
| `severity` | Required: `fatal`, `serious`, `slight` or `damage` |
| `location` | Optional GeoJSON Point with WGS84 coordinates in longitude, latitude order |
| `location_accuracy_m` | Optional non-negative accuracy; requires a point |
| `location_source` | Required when a point is supplied |
| `road_name` | Optional text, maximum 255 characters |
| `casualty_assessment_status` | Optional controlled state; defaults to `not_assessed` |

Client-supplied `data_class`, verification state, reporter identity and other unsupported fields are rejected. The server assigns test/simulated classification. New reports remain unverified. The database controlled-write procedure persists the report, initial version, original location, audit log, outbox event and completed idempotency response atomically. A same-key/same-payload retry replays the stored response; reuse with a different payload returns 409.

## MAYA assistant

### Chat

`POST /api/v1/maya/chat/`

Requires an authenticated session and CSRF token. The gateway accepts only `message` and optional `history`; it applies per-user rate limiting, message/history bounds and no-store response caching.

The gateway sends only the conversation text and short history to the configured MAYA backend. It does not forward report records, evidence, user IDs or organisation IDs. The browser never receives the MAYA provider key or service token.

Configure server-side `MAYA_BACKEND_URL` and `MAYA_SERVICE_TOKEN` to enable the service. The MAYA service itself must have the matching token. Full generative responses additionally require a provider key configured on the MAYA service. If the service is not configured, the endpoint returns 503.

MAYA is an explanatory assistant only. It cannot access SafeRoad records, verify reports, determine fault, make enforcement decisions or represent SafeRoad data as official. Users must not enter identifying or sensitive crash information in chat.

## Access-control behaviour

- The API uses Django session authentication and PostgreSQL RLS.
- The middleware validates the server-side session hash before setting transaction-local actor context.
- Organisation-scoped report reads require the `report.read` capability.
- Report creation requires the `report.create` capability.
- Unassigned report reads require the global `report.read_unassigned` capability.
- The application role has no direct domain-table DML privileges.
- Unauthenticated protected requests return 403 under DRF SessionAuthentication.

## Not yet exposed

There is no independent verification/rejection endpoint, evidence upload, import/rollback API, black-spot API, analytics/export API, anonymous public intake endpoint or offline-sync API. Do not infer these capabilities from the database schema or project specifications.
