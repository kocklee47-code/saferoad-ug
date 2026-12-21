# SafeRoad UG — Development Environment and Execution Strategy

**Status:** Planning record; no paid resources authorised.

## Owner-reported constraints

- Zero initial development budget.
- Browser-first work from a Chromebook running an end-of-life ChromeOS release.
- The device previously reported approximately 2.5 GB free storage.
- Local Linux development installation failed because available storage was below the stated requirement.
- A secure local PostgreSQL/PostGIS + Django + Redis + frontend development stack is therefore not assumed to be feasible on the current device.

These are owner-reported environment facts and must be rechecked if the device or environment changes. Do not infer that a Linux container is functional merely because a Linux storage entry exists.

## Work suitable for the current device

- GitHub repository review and browser-based editing;
- requirements, architecture and governance documentation;
- lightweight source review;
- small static web assets and synthetic-data review;
- issue, pull-request and test-evidence tracking.

## Work not to perform on the current device without a validated environment

- hosting a production API or database;
- storing real crash reports, personal data or evidence files;
- running a full PostGIS/Redis/Django container stack;
- managing production secrets or privileged institutional credentials;
- representing a local prototype as a secure operational service.

## Zero-budget execution options

Evaluate in this order:

1. A suitable borrowed or shared workstation with a supported operating system and sufficient RAM/storage.
2. A genuinely free remote development environment, only after verifying current limits, persistence, privacy, account requirements and suitability for PostGIS/Docker.
3. Lightweight browser-based specification and repository work until a supported execution environment is available.

Do not select a paid plan or incur any charge. Do not upload real or sensitive data to a third-party development environment.

## Reproducibility requirements

When implementation begins, pin supported dependency versions, document setup commands, provide environment-variable examples without secrets, and make the test suite runnable from a clean checkout. Record OS, runtime, database and extension versions for every test run.

## Current disposition

The repository branch can be edited through the connected GitHub integration. That does not establish that a local or remote application runtime exists. Backend implementation and runtime verification remain blocked until a suitable execution environment and the relevant specification approvals are in place.
