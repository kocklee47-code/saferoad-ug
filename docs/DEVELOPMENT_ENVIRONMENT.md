# SafeRoad UG — Development Environment and Execution Strategy

**Status:** Zero-budget development configuration committed; owner launch required. No paid resources authorised.

## Owner-reported constraints

- Zero initial development budget.
- The previously reported Chromebook is end-of-life and has insufficient free storage for the local Linux/Docker development stack.
- Local PostgreSQL/PostGIS + Django + Redis development is therefore not assumed to be feasible on that device.

These owner-reported environment facts must be rechecked if the device or environment changes. Do not infer that a Linux container is functional merely because a Linux storage entry exists.

## Prepared remote environment

The repository now includes:
- a GitHub Codespaces devcontainer configuration;
- Docker Compose services for PostgreSQL 16/PostGIS 3.4, Redis, a one-shot migration service and the restricted Django API runtime;
- a non-superuser runtime login role separate from the migration administrator;
- CI that creates and verifies the runtime role and runs 53 backend tests. The latest recorded successful run is 51191903234 (53/53) on source commit `dbfb4f168d440a32a3ffe79fb970d2fab086ee8c`; this is CI evidence, not a successful Codespaces launch.

The configuration is committed; a Codespace has not been created or runtime-tested by the owner. Launching it requires an owner action in GitHub UI.

## Codespaces cost controls

- Check the current included quota and billing controls before creating a Codespace.
- Use the smallest suitable machine.
- Keep paid overage disabled.
- Stop the Codespace when not in use.
- Do not use a paid database, hosting plan or storage service without separate explicit authorisation.

Included quotas and product limits can change; verify the current GitHub account settings before launch.

## Work suitable for the existing Chromebook

- GitHub repository review and browser-based editing;
- requirements, architecture and governance documentation;
- lightweight source review;
- CI inspection and pull-request tracking.

Do not host a production API/database or store real crash reports, personal data or evidence on the end-of-life Chromebook.

## Local Compose

A local Docker-capable supported workstation can run the included Compose stack. The API uses `saferoad_runtime`, a non-superuser member of `saferoad_app`. Migrations run separately as the local database administrator. The example credentials are development-only and must never be reused in production.

## Reproducibility requirements

Pin supported dependency versions, document setup commands, provide environment-variable examples without secrets, and make the test suite runnable from a clean checkout. Record OS, runtime, database and extension versions for every test run.

## Current disposition

Repository edits and GitHub Actions CI are available. The Codespaces environment is prepared but awaits owner launch. Production deployment remains blocked by incomplete application features, legal/data-governance gates, operational qualification and lack of authorised production infrastructure.
