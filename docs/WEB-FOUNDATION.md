# SafeRoad UG Web Foundation

**Status:** Demonstrator foundation implemented; not production-ready.  
**Release line:** Web-first, with the full application backend developed in parallel.  
**Branch:** `work/foundation-and-readiness`

## Product intent

SafeRoad UG is an independently operated Ugandan road-safety intelligence platform concept. It is not government-approved, endorsed, partnered, or an official reporting channel.

The web-first release provides a browser-accessible interface for demonstrating:
- overview dashboard and clearly labelled synthetic indicators;
- structured incident-reporting workflow;
- incident register and CSV export;
- illustrative verification queue;
- schematic risk-map presentation;
- sample analytics with interpretation guardrails;
- Web MAYA rule-based assistant preview;
- navigation and places concept preview;
- predictive risk model-readiness preview;
- emergency responder-network workflow preview;
- fleet and institutional-services concept preview.

## Current implementation boundary

The current `index.html` is a static, dependency-free front-end demonstrator. It uses fictional seeded records. New reports and verification actions exist only in in-memory browser state and disappear on refresh. No form submission is sent to a server. No authentication, organizational isolation, server-side audit ledger, real geospatial data, or persistent storage is implemented.

Web MAYA is currently a transparent rule-based guidance preview. It is **not** connected to a generative model, external API, private records, or user accounts. Do not describe it as live AI until a secured model service is implemented and tested.

## Expanded product direction

The product direction now includes a Uganda-first mapping and navigation platform, predictive road-risk intelligence, offline-first operation, consent-based emergency coordination, fleet/insurer services and a permissioned MAYA copilot. The full capability map, safety gates, data domains and phased roadmap are maintained in [National Mobility Product Blueprint](NATIONAL-MOBILITY-PRODUCT-BLUEPRINT.md). These are target capabilities, not claims of current implementation.

## Target production architecture

- **Web client:** React + TypeScript + MapLibre when the production mapping layer is introduced.
- **API:** Django 5 + Django REST Framework + GeoDjango.
- **Database:** PostgreSQL 16 + PostGIS 3.4.
- **Async processing:** Celery + Redis, introduced only when justified by implemented workloads.
- **Audit:** append-only audit events with controlled correction/version history.
- **Identity and tenancy:** authenticated users, active organization roles, strict organization isolation, and an unassigned review queue.
- **Data classification:** `real`, `simulated`, `test`; analytics eligibility restricted to real and verified records.
- **Privacy:** HMAC-derived plate references where needed; raw registration identifiers excluded from ordinary crash tables; no self-verification.
- **MAYA integration:** server-mediated, least-privilege tools; no direct database access; authorization enforced by the API on every request; sensitive data minimized and audit logged.

## Delivery phases

1. Web demonstrator foundation and capability concept previews — committed in this branch; browser testing pending.
2. Front-end quality and accessibility review — pending.
3. Backend/API, identity, persistence and audit foundation — pending.
4. Licensed map data, geospatial search, routing and offline sync — pending.
5. Verified hazard intelligence and exposure-aware risk model — pending.
6. Responder partnerships, dispatch protocols, medical-data safeguards and field drills — pending.
7. Fleet integrations and commercial governance — pending.
8. Secure MAYA model gateway and authorized tools — pending.
9. Security, privacy, operational and institutional-readiness reviews — pending.
10. Deployment approval and release — owner decision required.

## Release claims

Until the pending work above is complete, describe this as a **synthetic-data web demonstrator**. Do not claim that it accepts official reports, provides live risk intelligence, has verified hotspots, or is suitable for operational public use.
