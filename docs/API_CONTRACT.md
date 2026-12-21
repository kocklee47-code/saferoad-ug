# SafeRoad UG — API Contract (Current Implemented Surface)

**Version:** v1  
**Status:** Authenticated read-only report API; not a complete product API.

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

The identifier may be an email address or phone number. The response contains only the user ID and basic profile fields. Invalid credentials use a generic response. Login is rate-limited by IP, account identifier and IP/identifier pair through Redis.

### Current identity

`GET /api/v1/auth/me/`

Requires an authenticated session. Returns ID, full name, email and phone.

### Logout

`POST /api/v1/auth/logout/`

Requires an authenticated session and CSRF token. Revokes the current transaction-local database actor session and flushes the Django session.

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

### Report representation

The read API currently returns report ID, event/report timestamps, severity, data class, casualty assessment status, verification status, organisation ID, GeoJSON point, location accuracy/source, road name, version and timestamps. It deliberately omits reporter contact data and sensitive evidence metadata.

## Access-control behaviour

- The API uses Django session authentication and PostgreSQL RLS.
- The middleware validates the server-side session hash before setting transaction-local actor context.
- Organisation-scoped report reads require the `report.read` capability.
- Unassigned report reads require the global `report.read_unassigned` capability.
- The application role has no direct domain-table DML privileges.
- Unauthenticated protected requests return 403 under DRF SessionAuthentication.

## Not yet exposed

There is currently no report-create/update endpoint, verification/rejection endpoint, evidence upload, import/rollback API, black-spot API, analytics/export API, anonymous public intake endpoint or offline-sync API. Do not infer these capabilities from the database schema or project specifications.
