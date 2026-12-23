# Web MAYA Integration Specification

## Present state

The Web MAYA panel in `index.html` is a predefined, rule-based guide. It is intentionally labelled **RULE-BASED PREVIEW** and discloses that it is not connected to a generative AI model. This is a functional UI preview, not a live AI integration.

## Intended role

MAYA is a shared AI layer across Neural Forge projects, while SafeRoad UG remains the system of record for its own data, permissions and workflows. MAYA must not become a privileged back door into SafeRoad.

## Required production flow

1. User authenticates with SafeRoad.
2. SafeRoad API resolves the user's active organization and role.
3. User submits a question to the SafeRoad MAYA gateway.
4. Gateway constructs a minimal context from data the user is already authorized to access.
5. Model provider receives only approved context; credentials remain server-side.
6. Any requested action is converted to a typed tool request.
7. SafeRoad API independently authorizes and validates the action.
8. Result and audit metadata are returned; sensitive content is minimized.

## Mandatory controls

- No model-side database credentials or direct database access.
- No authorization decisions delegated to the model.
- No cross-organization retrieval.
- No exposure of raw registration identifiers or unnecessary personal data.
- No autonomous verification, enforcement, fines, payments or punitive decisions.
- Human confirmation for consequential write actions.
- Prompt-injection resistance for user-submitted reports and retrieved content.
- Rate limits, abuse monitoring, retention controls and auditable request IDs.
- Clear user disclosure when responses are AI-generated and when the system is unavailable.

## MVP scope

Initially MAYA may explain SafeRoad features, guide a user through a report, define verification states, explain data labels and summarize only authorized aggregate information. It must not diagnose fault, determine legal liability, identify individuals, or make enforcement recommendations.
