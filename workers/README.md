# SafeRoad UG MAYA AI Worker

Optional server-side chat and text-document analysis gateway for Web MAYA. This Worker is source code only; it has **not been deployed or activated**.

## Model and budget
- Model: `@cf/zai-org/glm-4.7-flash`.
- Uses the Cloudflare Workers AI binding named `AI`.
- No provider API key or secret belongs in this repository.
- Stop if deployment requires a paid plan; SafeRoad's authorized budget is UGX 0.

## Deploy
1. Create a Cloudflare account and open Workers & Pages.
2. Deploy `maya-worker.js` as a Worker.
3. Enable the Workers AI binding named `AI`.
4. Set `ALLOWED_ORIGIN` to the exact HTTPS origin serving SafeRoad. Do not use `*`.
5. Set `window.SR_MAYA_API_URL` in `maya-config.js` to the deployed Worker URL.
6. Test CORS, rate limiting, AI responses and fallback from the actual SafeRoad origin.

## Request limits and file handling
- 1–6 recent messages; each message is limited to 500 characters.
- Up to 3 attachments per request.
- Only browser-extracted text is analysed. Each attachment is limited to 8,000 characters and combined extracted text to 12,000 characters.
- PDF, DOCX and image extraction are not implemented by this Worker. Unsupported files may be listed in the workspace but are not analysed.
- Unknown top-level request fields are rejected.
- Origin allowlist, 12 requests/minute per isolate/IP best-effort limiter, bounded request size, 650 output-token cap and `no-store` responses.
- Emergency prompts are answered locally before the AI request.
- The browser sends no medical profile or GPS coordinates.

## Web research
This Worker does **not** browse the live web and does not produce verified citations. `window.SR_MAYA_RESEARCH_URL` is a separate, empty-by-default integration point for a future research service. Do not point it at this chat Worker or represent model-generated references as verified web sources.

## Security and limitations
- AI provider processing is disclosed in the interface; users should not enter passwords, medical details, precise location or identifiers.
- The in-memory rate limiter is best-effort across isolates, not a durable global abuse-control system. Add a managed rate-limiting service before public production use.
- This demonstrator has no authenticated accounts or server-side chat persistence.
- AI output is advisory only. It cannot verify, dispatch, diagnose, authorize actions or act as an official government service.
