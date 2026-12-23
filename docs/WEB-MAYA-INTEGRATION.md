# Web MAYA Integration — SafeRoad

## Current interface
MAYA is a single floating chat bubble mounted outside the page sections and therefore available on every page. There is no MAYA link in the hamburger navigation. The original in-page rule-based panel is retained as a hidden compatibility fallback; it is not a separate user destination.

The global widget includes a red M avatar, full-screen panel, close control, white/blue message bubbles, quick prompts, typing indicator, auto-growing textarea, Enter-to-send, Shift+Enter newline, Escape-to-close and VisualViewport resizing. On narrow screens with the keyboard open, the panel targets approximately 68% of the resized viewport. Actual Android keyboard behaviour still requires device testing.

## MAYA identity and authority
MAYA is the shared intelligence layer across Neural Forge projects. SafeRoad MAYA is the SafeRoad-specific integration and must obey SafeRoad's authentication, roles and data boundaries. This web demonstrator has no authenticated accounts, so the AI must not be treated as an operational agent or privileged data interface.

## AI gateway prepared
- Worker source: `maya-worker.js`
- Wrangler configuration: `wrangler.toml`
- Public endpoint configuration: `maya-config.js` (empty by default; no secret)
- Model: `@cf/zai-org/glm-4.7-flash`, currently listed in Cloudflare Workers AI docs and available on Free/Paid plans.
- Current Free allocation: 10,000 Neurons/day. Provider limits/capacity may change; no paid upgrade is authorized.
- The Worker requires an AI binding and exact `ALLOWED_ORIGIN`. It is not deployed by this commit.

## Privacy/security controls
- Browser sends only up to six recent user/assistant text messages, max 500 characters each.
- Medical profile and GPS are never added to MAYA request history.
- Worker rejects extra JSON fields, uses exact origin allowlist, limits requests per IP per isolate, caps output and sets no-store.
- The in-memory rate limiter is best-effort and not a global production-grade limiter.
- AI provider processing is disclosed in the chat. Do not enter sensitive data.
- Emergency intent receives immediate local 999/112 guidance before AI.
- On provider failure or unconfigured endpoint, predefined SafeRoad answers are used.
- No autonomous dispatch, verification, medical diagnosis, legal decisions or privileged data access.

## Activation steps
See [workers/README.md](../workers/README.md). Set the exact site origin, deploy the Worker, then set the public Worker URL in `maya-config.js`. Test CORS and fallback before enabling.
