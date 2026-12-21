# Backend development

This repository currently contains a minimal Django/PostGIS service foundation. It is not yet the complete SafeRoad application.

## Local development

1. Copy .env.example to .env and replace the local-only database password.
2. Start the database with Docker Compose: docker compose up -d db.
3. Create a Python 3.13 virtual environment and install requirements-dev.txt.
4. Export the variables from .env into the shell.
5. Run python manage.py migrate.
6. Run python manage.py test.
7. Start the development server with python manage.py runserver.

The current health endpoints are:
- GET /health/live/ — process liveness.
- GET /health/ready/ — database and PostGIS readiness.

Do not use DEBUG mode, example credentials, or this development stack with real crash or personal data. Production requires a separate secrets store, TLS termination, restricted database roles, approved migrations, backups, monitoring, and security qualification.

## Current implementation boundary

No incident, identity, organisation, verification, audit, import, evidence, analytics or black-spot domain API is exposed yet. Those features must be implemented against the controlled D1 Revision 13 + Revision 14 specification package, with PostgreSQL integration tests. Health endpoints are not evidence of domain functionality.
