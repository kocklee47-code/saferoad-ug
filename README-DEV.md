# Backend development

The repository includes a Codespaces-ready development container and a PostgreSQL/PostGIS service.

## Start a zero-budget cloud development environment

1. Open the repository on GitHub.
2. Select the work/foundation-and-readiness branch.
3. Select Code → Codespaces → Create codespace on work/foundation-and-readiness.
4. Choose the smallest 2-core machine.
5. Before creating it, check GitHub Settings → Billing and licensing → Budgets and alerts. Keep paid Codespaces spending disabled or capped at zero. The included personal-account quota is limited; do not enable paid overage.
6. When the browser IDE opens, wait for the container to finish building. The Compose stack starts PostgreSQL/PostGIS and the Django API.
7. Open a terminal and run: python manage.py test.
8. Open the forwarded port for the API and visit /health/live/ and /health/ready/.

GitHub documents a monthly free personal-account quota of 120 Codespaces core-hours and 15 GB-month storage. On a 2-core machine, 120 core-hours equates to 60 hours of active runtime. Usage beyond the included quota can be billed if payment and spending are enabled; without a valid payment method, usage is blocked when the quota is exhausted. Monitor usage and stop the Codespace when not working.

## Local development

On a supported workstation, copy .env.example to .env and replace the local-only database password. Start the database with Docker Compose, install requirements-dev.txt in a Python 3.13 virtual environment, export environment variables, run migrations, tests and then the development server.

## Current implementation boundary

The current API exposes liveness/readiness probes and the R14-01 audit-hash utility only. Incident reporting, identity, organisation isolation, verification, database audit/outbox, imports, analytics, evidence and black-spot workflows remain under implementation.

Do not use DEBUG mode, example credentials, or this development stack with real crash or personal data. Production requires managed secrets, TLS, restricted database roles, approved migrations, backups, monitoring and security qualification.
