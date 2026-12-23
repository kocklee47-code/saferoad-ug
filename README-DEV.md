# Backend development

The repository includes a Codespaces-ready development container, PostgreSQL 16/PostGIS 3.4 and Redis. The API container uses a restricted runtime role; a separate one-shot migration service uses the local development database administrator.

## Start a zero-budget cloud development environment

1. Open the repository on GitHub and select `work/foundation-and-readiness`.
2. Select **Code → Codespaces → Create codespace on work/foundation-and-readiness**.
3. Choose the smallest suitable machine.
4. Check GitHub **Settings → Billing and licensing → Budgets and alerts** before creation. Keep paid overage disabled and monitor the included quota.
5. Wait for the container to build. PostgreSQL/PostGIS and Redis start, migrations apply, and the Django API starts.
6. Open forwarded port 8000. Check `/health/live/` and `/health/ready/`.

Stop the Codespace when not working. Do not enable paid overage or select paid infrastructure. Verify current included quota and billing controls before launch.

## Local environment and bootstrap

The Codespaces API terminal already has the database network and environment. The following commands temporarily override the database identity for the one-off administrator provisioning process; they do not change the running Gunicorn process.

Create an organisation:

```bash
DB_USER=saferoad DB_PASSWORD=local-admin-only-change-me python manage.py create_saferoad_org --name "Demo Organisation" --org-type other
```

Copy the printed organisation UUID, then create a synthetic user and an organisation-scoped role assignment:

```bash
DB_USER=saferoad DB_PASSWORD=local-admin-only-change-me python manage.py create_saferoad_user \
  --email reporter@example.invalid \
  --full-name "Demo Reporter" \
  --organisation-id YOUR_ORG_UUID \
  --role-code reporter \
  --role-name Reporter \
  --capability report.read \
  --capability report.create
```

The command prompts for a password without echoing it. Passwords must meet the 12-character minimum and Django validators. Global role assignment requires the explicit `--global-role` flag. Example identities and credentials are synthetic; do not use them for real users.

The example administrator password is development-only. Never reuse it outside a local development environment. Production provisioning must use separately managed administrator credentials and audited procedures.

## API endpoints

- `GET /health/live/` — process liveness.
- `GET /health/ready/` — PostgreSQL/PostGIS and Redis readiness.
- `GET /api/v1/auth/csrf/` — obtain a CSRF token.
- `POST /api/v1/auth/login/` — session login; send the returned token in `X-CSRFToken`.
- `GET /api/v1/auth/me/` — current authenticated identity.
- `POST /api/v1/auth/logout/` — revoke the current database actor context and end the session.
- `GET /api/v1/reports/` — organisation/capability-scoped, read-only report list.
- `GET /api/v1/reports/{id}/` — organisation/capability-scoped report detail.
- `POST /api/v1/reports/` — authenticated, idempotent test/simulated report creation with paired audit/outbox writes.
- `GET /` — initial responsive SafeRoad web workspace.
- `POST /api/v1/maya/chat/` — authenticated, rate-limited server-side MAYA gateway; accepts chat text only.

Set `MAYA_BACKEND_URL` and `MAYA_SERVICE_TOKEN` in the server environment to enable the embedded MAYA assistant. Never place either secret in browser code. The gateway forwards only chat text and short conversation history; it does not forward report records, evidence, account IDs or organisation IDs. Do not enter identifying or sensitive crash information in MAYA chat. The assistant cannot verify incidents or make enforcement decisions.

The API uses Django session authentication. Unauthenticated protected endpoints return HTTP 403 under DRF SessionAuthentication. Login is CSRF-protected and rate-limited through Redis. The application validates the server-side session before establishing transaction-local PostgreSQL actor context. Direct application-role domain DML is not granted.

## Tests

CI runs the full PostgreSQL/PostGIS/Redis test suite. The latest run **51242914288** passed **53/53 automated tests** on commit `f1733081e044cdfdb324a40513df0b8de0dfda0c`; it also verified the runtime database role, applied migrations, passed Django system checks and confirmed no migration drift. In a local development environment, run tests using the admin database identity because test setup creates synthetic fixtures:

```bash
DB_USER=saferoad DB_PASSWORD=local-admin-only-change-me python manage.py test --verbosity 2
```

## Security boundary

This is a development build, not a production deployment. No real crash or personal data. Production requires externally managed secrets, TLS, secure Redis, a separately managed runtime role, tested backup/restore, monitoring, incident response, legal/data governance approval, independent security review and release qualification.
