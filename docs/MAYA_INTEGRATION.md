# MAYA — SafeRoad UG Integration Note

## Integration architecture

```text
Authenticated SafeRoad browser
        |
        | same-origin HTTPS + session + CSRF
        v
SafeRoad Django API: POST /api/v1/maya/chat/
        |
        | per-user rate limit, input bounds, no-store
        | server-side shared token
        v
MAYA service: POST /chat (app=saferoad)
        |
        | deterministic SafeRoad profile first
        | optional provider API fallback
        v
MAYA response
```

## Security and data boundary

- The browser never receives the provider API key or shared service token.
- SafeRoad sends only a user message and up to 10 short role/content history items.
- SafeRoad does not send report records, evidence, user IDs, organisation IDs or database context.
- MAYA does not have credentials or an API route to read SafeRoad records.
- MAYA cannot verify, reject, score or make enforcement decisions about incidents.
- Chat is explanatory only. Users are warned not to enter names, phone numbers, vehicle registration numbers, exact personal locations, medical details or sensitive crash information.
- SafeRoad gateway usage is rate-limited per authenticated user and responses are marked no-store.
- MAYA SafeRoad profile requires a server-side shared token; the upstream service rejects SafeRoad-profile requests if the token is absent or invalid.

## Required server-side configuration

SafeRoad environment:
- `MAYA_BACKEND_URL`: base URL of the deployed MAYA service, without `/chat`.
- `MAYA_SERVICE_TOKEN`: high-entropy shared token.

MAYA service environment:
- `MAYA_SERVICE_TOKEN`: same shared token.
- `MAYA_API_KEY`: optional provider credential for full generative responses.
- `MAYA_API_URL` and `MAYA_API_MODEL`: optional provider-compatible endpoint/model selection.

Never commit these values, place them in browser code, or paste them into public issues. The current development Compose file accepts the two SafeRoad variables through the local environment. Production settings require HTTPS and a service token.

## Current state

- SafeRoad chat gateway and embedded browser panel are implemented in `work/foundation-and-readiness`.
- MAYA backend SafeRoad profile, request bounds, scoped token enforcement and tests are in draft [MAYA backend PR #1](https://github.com/kocklee47-code/neural-forge-maya-backend/pull/1).
- MAYA backend CI run **51191407464** passed Python compilation and 4 profile tests.
- The PR remains unmerged and the service has not been deployed.
- No MAYA service URL or shared token is configured in the SafeRoad runtime. The panel is therefore present in the web UI, but live chat remains disabled until deployment configuration is completed.
- Without a provider key, the MAYA service can still provide its deterministic SafeRoad responses; open-ended generative answers require provider credentials.

## Deployment sequence

1. Review and merge the MAYA backend PR after its CI and code are accepted.
2. Deploy the MAYA service to an approved environment with a high-entropy `MAYA_SERVICE_TOKEN`.
3. Configure the same token and the service base URL in SafeRoad's server-side environment.
4. Configure a provider key only if full generative responses are required.
5. Run authenticated end-to-end chat tests and confirm no sensitive report data is sent.
6. Do not enable live real-data workflows until SafeRoad's legal, privacy, security and operational gates pass.
