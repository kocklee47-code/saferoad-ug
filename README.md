# SafeRoad UG

An independently developed Ugandan road-safety intelligence platform concept focused on structured reporting, verification, road-risk mapping and evidence-led decisions.

**Current deliverable:** synthetic-data web demonstrator foundation.  
**Current branch:** `work/foundation-and-readiness`.  
**Production status:** not production-ready; no government approval, endorsement or partnership is claimed.

## Preview locally

Open `index.html` in a modern browser. The site is static and has no build step or third-party runtime dependencies.

The demonstrator includes:
- overview dashboard with explicitly simulated indicators;
- incident reporting form (browser-session memory only);
- incident register and CSV export;
- illustrative verification queue;
- schematic, non-geographic risk map;
- sample analytics with data-quality guardrails;
- Web MAYA rule-based guidance preview;
- navigation and places concept preview;
- predictive risk model-readiness preview;
- emergency responder-network workflow preview;
- fleet and institutional-services concept preview.

## Important limitations

All seeded records are fictional. Form submissions and verification changes are in-memory only and disappear when the page is refreshed. No data is sent to a server. There is no authentication, persistent database, organizational access control, server-side audit trail, live map, route engine, GPS integration, predictive model, offline sync, emergency dispatch, fleet integration or connected AI model. New navigation, risk, emergency and fleet pages are design previews only. Web MAYA is a predefined guidance preview, not a live generative AI service.

Do not enter real personal, vehicle-identifying, medical or sensitive incident data. This is not an official reporting channel or emergency service.

## Documentation

- [Web foundation and target architecture](docs/WEB-FOUNDATION.md)
- [Web MAYA integration specification](docs/WEB-MAYA-INTEGRATION.md)
- [Deployment gate and CEO handover](docs/DEPLOYMENT-GATE.md)
- [National mobility product blueprint](docs/NATIONAL-MOBILITY-PRODUCT-BLUEPRINT.md)

## Deployment

A manually triggered GitHub Pages workflow is provided at `.github/workflows/deploy-pages.yml`. It does not deploy automatically. GitHub Pages must be enabled/configured in repository settings, and the owner must explicitly authorize publication after reviewing the demonstrator. See the deployment gate before publishing.

## Target application architecture

The production target remains Django 5 + Django REST Framework + GeoDjango, PostgreSQL 16 + PostGIS 3.4, React + TypeScript + MapLibre, and Celery/Redis where required. The web demonstrator is the first delivery phase, not a replacement for the secure backend.
