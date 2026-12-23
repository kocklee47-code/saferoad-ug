# SafeRoad UG Web Foundation

## Current implementation
The repository currently contains a static, single-file HTML/CSS/JavaScript demonstrator plus a service worker, web manifest, MAYA Worker source/configuration and static acceptance tests. It has no Django backend, database, authentication, persistent storage or server-side audit service.

## Preserved existing features
Overview, sample reports, incident register, verification queue, analytics, map section, navigation preview, risk preview, emergency workflow preview and fleet concept page remain. The global MAYA bubble is separate from the hamburger navigation.

## Added web capabilities
- Light/dark theme and responsive mobile bottom navigation.
- Regional corridor catalogue for Central, Eastern, Northern (including West Nile and Karamoja) and Western Uganda.
- Approximate settlement anchor map using Leaflet and OpenStreetMap tiles with attribution. Anchors are not surveyed road geometry; full road coverage is not claimed.
- Simulated risk index 0–100 with corridor baseline + weather/time/vehicle adjustments; unknown corridor baseline 50. Not a trained model or crash probability.
- Open-Meteo current weather lookup with manual fallback and attribution. Free API is non-commercial only.
- Optional GPS capture and submission timestamp in session-only report form.
- Verify/reject demonstration actions; CSV formula-injection neutralisation.
- Foreground location watch and voice/vibration alert path for locally demo-verified reports with coordinates. No production hazard feed exists.
- 999/112 dialler links, optional session-only emergency note, user-reviewed prefilled SMS.
- PWA app-shell cache with versioned cache name; remote map tiles, weather and AI are not cached.
- Global MAYA widget and prepared server-side Workers AI proxy with origin allowlist, message limits, short history, emergency-first fallback and provider disclosure.

## Data and safety boundaries
All seeded records remain synthetic. Form submissions and review actions are browser-session only. No report is delivered to authorities. No real responder network, dispatch, family tracking, account system, fleet integration, insurer connection or live traffic is active. The emergency call/SMS controls depend on the user's device/network and are not delivery confirmations.

## Technical caveats
The Leaflet and OSM tile resources require connectivity. OSM standard tiles are not an offline or guaranteed commercial service. Corridor coordinates are approximate town-centre anchors pending systematic OSM road-geometry validation. Open-Meteo free API cannot be used commercially without appropriate permission/licensing. MAYA Worker source is prepared but not deployed; the widget falls back until its URL is configured. Its in-memory rate limiter is best-effort.

## Next production work
Move to a backend/API and persistent database, secure authentication/roles, append-only audit, validated OSM road graph and routing, true offline report queue/sync, verified hazard ingestion, field-validated risk model, licensed weather/map providers, responder agreements, and independent privacy/security review.
