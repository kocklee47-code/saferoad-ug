# Web MAYA Integration — SafeRoad

## Product boundary
Web MAYA is the lightweight MAYA experience embedded in SafeRoad. It is not the Independent MAYA platform. The embedded experience must not inherit unrestricted Independent MAYA account data, memory, developer/API controls or administration privileges. It receives only context explicitly supplied by the host website and its own UI.

## Interface implemented
- Floating MAYA entry point available across SafeRoad pages; no MAYA item in SafeRoad's own navigation.
- MAYA identity header, responsive workspace drawer and welcome screen using the supplied copy.
- Workspace navigation: New chat, Chats, Projects, Files, Settings and Recent.
- Conversation selection and session history; optional browser-local persistence after the user enables it.
- Project creation and file library metadata.
- Appearance preference, basic local-memory preference, research-mode toggle and local chat clearing.
- Message composer, attachment picker, typing state, quick-start prompts, Escape-to-close and mobile viewport handling.
- Assistant citation links are rendered only from citation URLs returned by a configured research endpoint.

## Capability and integration status
- **Chat UI:** implemented. The browser can call a configured MAYA Worker through `SR_MAYA_API_URL`.
- **AI runtime:** Worker source exists in `maya-worker.js`, using the Cloudflare Workers AI binding. It is not deployed or activated. With an empty endpoint, general-purpose AI is unavailable and the interface displays an explicit fallback message.
- **Projects:** local workspace management; persisted only when the user opts into local history. No server-side project sync or cross-device sharing.
- **Files:** local file selection and metadata. TXT, Markdown, CSV, JSON and LOG files can be read in-browser and passed to a configured Worker. PDF, DOCX and image extraction/analysis are not implemented.
- **Research:** research mode and citation rendering are prepared for a separate `SR_MAYA_RESEARCH_URL`. It is empty by default. The chat Worker does not browse the web; live research and verified citations are not active.
- **Memory:** basic browser-local history preference only. No full MAYA memory service or cross-project memory.
- **Account:** the host site's authentication boundary is acknowledged, but SafeRoad's demonstrator has no authenticated MAYA account/profile integration.
- **Settings:** local appearance, local retention and research-mode preferences. No Independent MAYA advanced settings are exposed.

## Security and governance
- Public frontend configuration contains endpoint URLs only; never put provider keys or secrets in `maya-config.js`.
- Worker enforces an exact `ALLOWED_ORIGIN`, a best-effort per-isolate/IP rate limit, bounded message and attachment sizes, and rejects unknown request fields.
- The Worker accepts up to six recent messages (500 characters each) and up to three text attachments (8,000 characters each; 12,000 combined).
- Medical profile data and GPS coordinates are not sent to MAYA.
- AI output is advisory. No autonomous dispatch, reporting to authorities, verification, diagnosis, legal decisions or privileged data access.
- Do not enter passwords, medical details, precise location or identifying information.
- Research citations must come from the separately configured research service; model-generated claims are not evidence.

## Remaining activation and verification
1. Deploy the Worker only after confirming a no-cost configuration and exact SafeRoad origin.
2. Configure the AI binding and public Worker URL.
3. Test the deployed Worker from the actual SafeRoad origin, including CORS, limits, attachment handling and emergency fallback.
4. Deploy a separately secured research provider before enabling live research mode.
5. Add authentication, server-side persistence, managed rate limiting and full document extraction only through separately reviewed implementation stages.
6. Complete mobile browser and accessibility QA before calling the experience production-ready.
