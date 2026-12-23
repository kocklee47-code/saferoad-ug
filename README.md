# SafeRoad UG

An independently developed Uganda road-safety intelligence web demonstrator. The project is a privately operated concept; it is not government-approved, endorsed, partnered or an official reporting channel.

**Branch:** `work/foundation-and-readiness`  
**Current release:** web demonstrator + local-only safety workflows + PWA shell + prepared MAYA Worker.  
**Production status:** not production-ready.

## Existing capabilities preserved and extended
- Overview dashboard and seeded synthetic sample records.
- Incident form, session-only report capture, optional GPS and timestamp.
- Incident register, status filtering, CSV export with formula-injection neutralisation.
- Demo verification and rejection controls; no authenticated verifier.
- OpenStreetMap corridor reference map and regional corridor catalogue (approximate town-centre anchors only).
- Light/dark theme and mobile bottom navigation.
- Transparent simulated 0–100 corridor risk index; unknown corridors default to 50.
- Optional Open-Meteo weather lookup with manual fallback.
- Foreground location watch; spoken/vibration proximity warnings only for local demo-verified observations with captured coordinates. No real verified hazard feed is included.
- Emergency call links (999/112), optional session-only medical note, and prefilled SMS/location link that the user must review and send.
- PWA app-shell caching. External maps, tiles, weather and AI remain online-only.
- One floating MAYA chat bubble globally available across pages; no MAYA entry in the hamburger menu. The legacy panel remains hidden for compatibility with the original in-page script.
- Prepared Cloudflare Workers AI proxy and fallback guidance.

## Important limitations
All seeded records are synthetic. New reports, GPS and review actions stay in browser memory and disappear on refresh. No reports are sent to authorities. No authentication, database, multi-user roles, persistent audit, server-side report storage, verified hazard feed, official road data, turn-by-turn routing, live traffic, geocoding/place index, downloadable offline maps, responder dispatch, family tracking, fleet telemetry or insurance service exists.

Corridor coordinates are approximate settlement anchors for demonstration/weather context, not verified OSM road geometry or complete coverage. Check each linked OSM anchor and complete a proper road-geometry survey before operational use. OpenStreetMap standard tile service is not an offline tile package or a guaranteed commercial tile service.

Open-Meteo's free API is non-commercial only. Do not use it for commercial operations or a monetised product unless the appropriate licence is obtained. The MAYA Worker is committed but not deployed; until configured, the chat uses predefined guidance. Cloudflare Workers AI currently lists the selected model and a 10,000-Neuron/day free allocation, subject to provider changes and capacity. Do not upgrade to a paid plan under the UGX 0 constraint.

Do not enter real personal, vehicle-identifying or sensitive information into this demonstrator. The local medical note is session-only and is not encrypted; use only test content. Emergency links open the device dialler; SMS is prefilled only. SafeRoad does not confirm calls, SMS delivery or dispatch.

## Preview
Use a local static server, for example `python3 -m http.server 8000 --bind 0.0.0.0`. The app requires HTTPS or localhost for service-worker/geolocation features. Open port 8000 in Codespaces.

## Documentation
- [Web foundation](docs/WEB-FOUNDATION.md)
- [MAYA integration](docs/WEB-MAYA-INTEGRATION.md)
- [National mobility blueprint](docs/NATIONAL-MOBILITY-PRODUCT-BLUEPRINT.md)
- [Deployment gate](docs/DEPLOYMENT-GATE.md)
- [Stage implementation report](docs/STAGE-IMPLEMENTATION-REPORT.md)
- [MAYA Worker setup](workers/README.md)

## Architecture direction
The production target remains Django 5 + DRF/GeoDjango, PostgreSQL/PostGIS, React/TypeScript PWA, MapLibre, and background jobs where justified. The current single-file demonstrator is not the production backend.
