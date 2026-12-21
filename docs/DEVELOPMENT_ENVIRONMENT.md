# SafeRoad UG — Development Environment and Execution Strategy

**Status:** Zero-budget environment plan configured; interactive workspace awaits owner launch.

## Owner-reported constraints

- Zero initial development budget.
- Browser-first work from a Chromebook running an end-of-life ChromeOS release.
- The device previously reported approximately 2.5 GB free storage.
- Local Linux development installation failed because available storage was below the stated requirement.
- A local PostgreSQL/PostGIS + Django + Redis/container stack is therefore not assumed feasible on the current device.

## Environment now configured

- GitHub Actions workflow: ephemeral PostgreSQL/PostGIS CI runner for automated checks.
- Dockerfile and Compose stack: reproducible Django/GeoDjango + PostGIS development services.
- Dev Container: repository configuration for a browser-based GitHub Codespaces workspace.
- The Codespaces environment is configured in source but has not yet been launched or runtime-verified.

## Zero-budget Codespaces constraints

GitHub documents a personal-account allowance of 120 Codespaces core-hours and 15 GB-month storage per month. A 2-core machine consumes two core-hours per active hour, so the included compute allowance is equivalent to 60 active hours on that machine. Quota availability is account-specific and must be checked before launch. Usage beyond the allowance can be billed if paid usage is enabled; without a valid payment method, usage is blocked when the quota is exhausted.

Before creating a Codespace, ensure paid spending is disabled or capped at zero. Do not add a payment method or enable paid overage for this project. Stop the Codespace when not actively working.

## Owner launch steps

1. Open the SafeRoad UG repository on GitHub.
2. Select branch work/foundation-and-readiness.
3. Select Code → Codespaces → Create codespace on work/foundation-and-readiness.
4. Select the smallest 2-core machine.
5. Allow the dev container to build and start the Compose services.
6. Run python manage.py test in the integrated terminal.

## Work suitable for the Chromebook

- Browser-based GitHub review and Codespaces use;
- specification and governance documentation;
- lightweight source review;
- synthetic-data and UI review.

Do not use the end-of-life Chromebook as a production host or store real crash/personal data on it.

## Current disposition

The repository is configured for a cloud development environment, and CI can provide ephemeral automated test runners. The persistent interactive Codespace itself requires the owner to launch it through GitHub's UI; the connected GitHub repository integration cannot create or operate that Codespace. No paid service or hardware is authorised.
