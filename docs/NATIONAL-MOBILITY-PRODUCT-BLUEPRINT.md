# SafeRoad UG — National Mobility & Road Intelligence Product Blueprint

**Document status:** Product architecture baseline, version 1.0  
**Date:** 23 December 2026  
**Branch:** `work/foundation-and-readiness`  
**Product ambition:** Build a Uganda-first, countrywide mobility, mapping, navigation, road-safety intelligence and emergency-coordination platform, with a long-term ambition to compete with global mapping platforms.  
**Current product reality:** Static synthetic-data demonstrator. The new pages are concept previews only; no live maps, route engine, predictive model, responder network, offline package, fleet integration or production AI has been implemented.

## 1. Strategic assessment

The proposed feature set is valuable, but it must be developed as a coherent platform rather than a collection of disconnected buttons. SafeRoad's defensible advantage should be the combination of local road context, trusted hazard intelligence, safety-aware routing, resilient low-connectivity operation and accountable response coordination.

The platform has two complementary product lines:

1. **Mobility platform:** map, search, places, route planning, navigation, traffic, public transport and offline use.
2. **Road intelligence and response platform:** verified incidents and hazards, predictive risk, safety alerts, emergency coordination, fleet intelligence and MAYA.

The mapping product must be useful even when a user never files a safety report. The safety platform must work without requiring every user to share their continuous location. The emergency network must not imply that a responder is available until that responder has explicitly accepted a dispatch.

## 2. Product capability map

### A. Maps, places and navigation — strategic core

Build capabilities in this order:

- Uganda road graph: national and local roads, links, junctions, turn restrictions, road class, surface, access restrictions and update provenance.
- Search: towns, districts, villages, roads, landmarks, public facilities and verified businesses/places.
- Map rendering: pan/zoom, layers, geospatial search, user-controlled location and clear data freshness.
- Routing: driving, boda/motorcycle, walking, cycling, public transport where dependable data exists, and truck/fleet profiles.
- Guidance: turn-by-turn instructions, rerouting, route progress, arrival estimates with uncertainty and spoken guidance only where user-enabled.
- Road context: road works, closures, flooding, potholes, blackspots, lighting, dangerous junctions and verified temporary hazards.
- Traffic: begin with observed incidents and partner-provided feeds; do not label inferred speed as live traffic without a real source.
- Offline: downloadable regional vector/raster packages, local search index, cached routes, queued reports and clear last-updated timestamps.
- Accessibility: legible contrast, large controls, screen-reader support, low-bandwidth mode and pedestrian-safe routing.

**Google Maps ambition:** Treat feature parity as a long-term benchmark, not a launch claim. A credible competitor needs comprehensive map coverage, reliable search, current place information, routing quality, traffic freshness, ETA calibration, mobile performance, offline coverage, accessibility and continuous map maintenance. A map UI alone is not a maps platform.

### B. Predictive risk intelligence

The initial model must estimate *relative, calibrated risk for a defined road segment and time window*, not promise an exact probability for every kilometre.

Candidate feature groups:
- Historical crashes by location, time, severity and road-user type.
- Exposure denominators: traffic counts, vehicle mix, pedestrian volumes, trip distance/time and reporting coverage.
- Road geometry: curvature, grade, junction density, crossing points, road class and surface.
- Road condition: potholes, flooding, works, obstruction, lighting and visibility.
- Weather: observed and forecast rainfall, visibility and other locally relevant conditions.
- Temporal context: hour, weekday, season, holidays and school periods.
- Vehicle/road-user profile: only where relevant, lawful, sufficiently sampled and not used to discriminate unfairly.
- Driver history: defer. Do not create individual driver risk scores in the MVP. Any future use requires lawful basis, data minimisation, transparency, contestability, bias assessment and strict access controls.

Output contract:
- Risk band plus calibrated score only when validated.
- Prediction horizon and geographic resolution.
- Confidence/uncertainty and data coverage.
- Top contributing factors with non-causal wording.
- Model/version, timestamp and source provenance.
- Safe fallback to verified hazard alerts when model inputs are stale or missing.

Validation:
- Spatial and temporal holdout testing; prevent the same crash or road segment leaking between train and test splits.
- Calibration, sensitivity/recall, false-alert rate, subgroup performance and geographic coverage.
- Compare with simple baselines before adopting complex ML.
- Monitor drift and suspend scores when source quality drops.
- Independent safety review before user-facing risk advice.

### C. Offline-first operation

Offline capability is a release requirement for the core road-safety workflows, not a later cosmetic feature.

- Cache the app shell, essential reference data and user-selected map regions.
- Queue reports locally with unique client-generated IDs and timestamps.
- Encrypt sensitive local data; avoid storing medical profiles on shared or unlocked devices.
- Synchronise when connectivity returns using idempotent APIs, retries, backoff and conflict handling.
- Clearly show unsent, syncing, sent, failed and needs-review states.
- Preserve original submissions; corrections create versioned records and audit events.
- SMS fallback is a separate, explicitly consented and tested integration; never claim that an SMS was delivered without delivery evidence.
- Keep a low-data mode and graceful operation on entry-level Android devices.

### D. Emergency coordination mesh

This is a safety-critical service and must be partnership-led.

Workflow:
1. User starts an SOS and confirms the action, with an accessible cancellation window.
2. App requests only the location and profile fields needed for this emergency, with explicit consent and a clear explanation.
3. Server validates account/session, incident ID, timestamp, location accuracy and duplicate/false-trigger controls.
4. Dispatch coordinator identifies eligible responders using service area, capability, availability and verified contact status.
5. A responder explicitly accepts or declines. No acceptance means no claim of dispatch.
6. User and opted-in trusted contacts receive status updates with timestamps and uncertainty.
7. Incident closure, handoff and after-action review are recorded in a tamper-evident audit trail.

Required controls:
- Verified responder identities, credentials/authority, service boundaries, operating hours and periodic revalidation.
- Human dispatch oversight until partners approve a safe, tested automated protocol.
- No guaranteed response time or ambulance availability.
- Clear fallback if the network, location permission, SMS gateway or dispatch centre fails.
- Medical profile is optional, separately consented, field-minimised, encrypted, access-logged and deletable subject to lawful retention duties.
- Family sharing is opt-in, revocable and limited to incident status/location needed for the emergency.
- Emergency system must not replace public emergency numbers or official channels.

### E. Fleet, boda associations and insurer services

Potential paying customers:
- Boda-boda associations and cooperatives.
- Delivery and logistics operators.
- Bus, taxi and commercial fleet operators.
- Insurers and risk-management organisations, subject to lawful data access.

Potential services:
- Corridor risk dashboards and verified hazard alerts.
- Fleet route planning and disruption notices.
- Safety training and maintenance reminders.
- Aggregated incident trends and exposure-aware benchmarking.
- Partner APIs and service-level reporting.

Commercial safeguards:
- Keep basic public safety functions free where feasible.
- Charge for workflow, integration, analytics and support—not access to identifiable personal data.
- No sale of medical profiles, precise individual trip histories or raw reports.
- No opaque driver ranking, automated denial of insurance or punitive employment decisions.
- Contracts must define purpose, data controller/processor roles, retention, security, audit, permitted use and breach response.

### F. MAYA — SafeRoad intelligence copilot

MAYA should help users understand maps, hazards, routes and reporting, but it is not the source of truth.

- Explain a route using authorised map and hazard data.
- Summarise known verified road hazards and freshness.
- Explain why a risk alert was issued, including uncertainty.
- Help structure a report and detect missing fields.
- Guide dispatch operators through approved checklists.
- Summarise fleet-level aggregates only for authorised roles.
- Translate and simplify safety guidance where quality-tested.

MAYA must not independently dispatch emergency services, diagnose injuries, determine legal fault, approve a hazard, alter a risk model, expose medical data, or override access controls. Every tool action is validated by SafeRoad's API, not by the model. AI output must be labelled and fallback behavior must be safe.

## 3. Target technical architecture

Keep the existing target stack, adding specialist services only when justified:

- **Web client:** React + TypeScript; responsive PWA; MapLibre GL JS for map rendering.
- **Mobile path:** PWA/offline-first first; evaluate a dedicated Android client only after field evidence demonstrates a need.
- **API:** Django 5 + Django REST Framework + GeoDjango.
- **Spatial store:** PostgreSQL 16 + PostGIS 3.4.
- **Jobs/events:** Celery + Redis for asynchronous ingestion, notifications and model jobs; add a durable event broker only when throughput/operations require it.
- **Routing:** evaluated routing engine such as OSRM, Valhalla or GraphHopper using a legally usable, maintained road graph. Benchmark coverage and route quality in Uganda before selection.
- **Tiles/geocoding/places:** select providers and licensing based on coverage, cost, caching and attribution obligations. Do not assume a free map source grants unrestricted offline or commercial use.
- **Weather:** provider adapter with source, timestamp, spatial resolution and outage behavior.
- **Notifications:** provider abstraction for push, SMS and email; delivery receipts and consent records.
- **ML:** reproducible training pipeline, feature store or versioned feature tables, model registry, monitoring and rollback. Begin with interpretable statistical baselines.
- **Audit:** append-only event records, immutable original submissions and versioned corrections.
- **Identity/tenancy:** authenticated users, active organisation roles, least privilege, strict tenant isolation and unassigned review queue.
- **Data classification:** `real`, `simulated`, `test`; only eligible real and verified records may contribute to operational analytics or model training.
- **MAYA:** server-mediated, least-privilege tools; no model database credentials or direct DB access.

## 4. Core data domains

Separate entities and lifecycle states for:
- Road segments, intersections, road attributes and map edits.
- Places and points of interest, with source, verification and last-confirmed date.
- Hazards, incidents, evidence and reporter-submitted observations.
- Crash records and exposure observations, with provenance and restricted access.
- Weather observations and forecasts.
- Risk predictions, model versions and uncertainty.
- Routes, route sessions and user-controlled location events.
- Emergency incidents, consent grants, responders, dispatch offers, acceptances and status events.
- Trusted contacts and notification preferences.
- Organisations, fleets, vehicles, roles and API clients.
- MAYA requests, tool calls, policy decisions and audit references.

Never use synthetic records to train production models or publish operational statistics. Keep raw vehicle registration identifiers out of ordinary crash tables; use protected references where justified.

## 5. AI agents versus human/CEO responsibilities

AI can accelerate:
- Code scaffolding, API contracts, migrations, UI components and tests.
- Data cleaning proposals, schema validation and synthetic test fixtures.
- Map and routing integration prototypes.
- Model experimentation, evaluation code and monitoring dashboards.
- Documentation, threat modelling, QA plans and release checklists.

AI cannot replace:
- Legal advice, licensing decisions, regulatory engagement or public authority approval.
- Signed data-sharing agreements and access to official crash data.
- Responder vetting, ambulance/police/clinic agreements and dispatch accountability.
- Real-world corridor surveys, field testing and user research.
- Funding, paid service commitments, procurement and contractual liability.
- Human safety sign-off and public incident response ownership.

The project owner retains all external commitments, spending, partnership, legal and release decisions.

## 6. Delivery sequence and gates

### Gate 0 — Product foundation (now)
- Preserve the existing synthetic demonstrator.
- Publish this product blueprint and safety requirements.
- Add clearly labelled concept pages for navigation, predictive risk, emergency network and fleet services.
- Confirm repository and deployment workflow remain under owner control.

### Gate 1 — Functional web MVP
- Real authentication and role/organisation controls.
- Persistent reporting, verification, audit and data-classification enforcement.
- Real map rendering and a documented, licensed Uganda road-data source.
- Hazard layer and manual map-edit/review workflow.
- PWA shell, offline report queue and sync-state UX.
- Security, privacy and accessibility testing.

### Gate 2 — Corridor pilot
- Select a limited corridor based on partner/data access, not marketing.
- Establish baseline crash/exposure data quality and field verification.
- Validate hazard freshness and routing quality with local users.
- Pilot only with informed participants and written operating procedures.
- Do not promise a reduction in crashes or response times without a measured evaluation.

### Gate 3 — Predictive intelligence
- Establish sufficient representative data and exposure denominators.
- Train and independently validate baseline models.
- Run in shadow mode before user-facing alerts.
- Deploy only if calibration, false-alert and subgroup safety gates pass.

### Gate 4 — Emergency network
- Obtain signed partner agreements and approved dispatch procedures.
- Verify responder availability and escalation paths.
- Conduct tabletop exercises and controlled end-to-end drills.
- Complete privacy, security, legal and operational review.
- Launch only in supported service areas with explicit availability disclosures.

### Gate 5 — National scale and Google Maps-class ambition
- Expand map coverage district by district with map-edit governance.
- Build reliable place search, traffic and multimodal routing.
- Establish data partnerships, continuous map maintenance and support operations.
- Publish coverage, freshness and service reliability metrics.
- Expand only when quality and operational capacity justify it.

## 7. Product metrics — no fabricated targets

Track and publish only measured values:
- Road/places coverage and completeness by district.
- Map and hazard freshness; proportion of records with verified provenance.
- Route success rate, ETA error distribution and reroute reliability by mode.
- Offline task completion and sync success under constrained connectivity.
- Risk model calibration, false-alert rate, recall and geographic bias.
- SOS delivery/acceptance rates, verified responder availability and status-update latency.
- Accessibility and performance on low-end Android devices.
- Data incidents, privacy requests, security findings and recovery-test outcomes.

Do not adopt a claim such as “40% faster emergency response” as a commitment without a baseline, sample size, comparator, evaluation design and independently reviewable evidence.

## 8. Competitive and naming considerations

The user has supplied a lead describing a product called SafeRoad Uganda associated with Share Joy International. Publicly available material located during this review did not establish its technical stack or independently confirm the stated testing status. Conduct direct product verification before making competitive claims.

The name overlap creates a potential brand, search-discovery and legal-confusion risk. Before public launch, the owner should commission a name/trademark/domain review and decide whether SafeRoad UG needs a distinct public-facing name. Do not imply affiliation with Share Joy International.

## 9. Current implementation status

| Capability | Current status |
|---|---|
| Dashboard, incident form, register, CSV, verification queue | Static demonstrator; in-memory only |
| Schematic risk map | Present; not geographic |
| Web MAYA | Rule-based preview; not connected to an LLM |
| Navigation & places | New concept preview only |
| Predictive risk | New model-readiness preview only; no model or score |
| Emergency network | New workflow preview only; no SOS/dispatch integration |
| Fleet & partner services | New concept preview only; no accounts or commercial service |
| Offline mode | Not implemented |
| Live maps, routing, traffic and GPS | Not implemented |
| Backend, authentication, database, audit | Not implemented |
| Production deployment and operational pilot | Not completed |

## 10. Release and safety rule

The current web app remains a synthetic-data demonstrator. It must not be used to navigate, report a real emergency, contact responders or make operational safety decisions. The new preview pages must retain these disclosures until their underlying services are implemented, tested and approved. Public deployment of the demonstrator remains a separate owner decision.
