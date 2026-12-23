# SafeRoad UG MAYA AI Worker

This is an optional server-side MAYA gateway using Cloudflare Workers AI. It is not deployed by this repository commit.

## Model and free-tier note
- Model: `@cf/zai-org/glm-4.7-flash`.
- Cloudflare's current documentation lists this model and Workers AI on Free and Paid plans. The Free plan currently includes 10,000 Neurons/day; capacity and limits can change. Stop if Cloudflare asks for a paid plan—SafeRoad's budget is UGX 0.
- No provider API key is stored in this repository. Workers AI is called through the `AI` binding.

## Deploy
1. Create a Cloudflare account and open Workers & Pages.
2. Use Wrangler from a trusted local/Codespaces environment, or create a Worker in the dashboard and paste `maya-worker.js`.
3. Enable the Workers AI binding named `AI`.
4. Set the Worker variable `ALLOWED_ORIGIN` to the exact HTTPS origin of the SafeRoad site. Do not use `*`.
5. Deploy the Worker.
6. Set `window.SR_MAYA_API_URL` in `maya-config.js` to the deployed Worker URL, then commit that public URL.
7. Test from the actual SafeRoad origin. A missing endpoint or failed request uses local predefined SafeRoad guidance.

## Privacy and controls
- Accepts only a short array of user/assistant text messages (maximum 6; each up to 500 characters).
- Rejects extra fields, so location and medical-profile payloads are not accepted.
- Origin allowlist, 12 requests/minute per isolate/IP best-effort limiter, 420 output-token cap.
- Emergency prompts are answered locally by the browser before any AI request.
- User-facing widget discloses third-party AI processing.
- In-memory rate limiting is best-effort across isolates, not a durable global abuse-control system. Add a managed rate-limiting binding before public production use.
- AI output is advisory only. It cannot verify, dispatch, diagnose, or authorize actions.
