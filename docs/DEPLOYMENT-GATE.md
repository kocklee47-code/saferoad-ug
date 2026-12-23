# Deployment Gate and CEO Handover

**Current status: NOT APPROVED FOR PUBLIC OPERATION**

The web foundation is committed to the development branch only. No production deployment has been performed.

## Safe demonstrator release requirements

Before publishing even a public demonstrator:
- [ ] Review the page on mobile and desktop browsers.
- [ ] Verify all navigation, sample report, CSV export, filter, queue and MAYA preview interactions.\n- [ ] Verify the new Navigation, Predictive Risk, Emergency Network and Fleet pages retain their non-operational disclosures.\n- [ ] Confirm the route preview does not claim to calculate routes, the risk preview does not emit real risk scores, and the SOS preview does not transmit or dispatch.
- [ ] Confirm no real personal data or live incident reports are present.
- [ ] Confirm the public-facing notice clearly says synthetic data and not an official government service.
- [ ] Review accessibility, keyboard navigation, contrast and error handling.
- [ ] Confirm repository visibility and intended public exposure.
- [ ] Obtain the owner's explicit deployment decision.

## Production release blockers

These are not optional for real operational reporting:
- [ ] Authentication and secure session management.
- [ ] Server-side role and organization authorization on every API operation.
- [ ] Persistent database with migrations, backups and recovery testing.
- [ ] Immutable audit events and controlled record corrections.
- [ ] Server-side validation, rate limiting, abuse controls and security headers.
- [ ] Privacy notice, data retention schedule, lawful processing review and incident response plan.
- [ ] Real-data verification policy, evidence handling and reviewer separation.
- [ ] Geospatial data governance and safeguards against exposing sensitive locations.
- [ ] MAYA model provider selected, credentials stored only as server-side secrets, prompt/data boundaries defined, and tool actions authorization-checked.
- [ ] Security testing and operational monitoring.
- [ ] Deployment, rollback and backup restoration rehearsal.

## Expanded capability gate\n\nThe new feature pages are concept previews only. Before any corresponding public service is enabled, complete the relevant mapping-data licensing and quality review, routing validation, offline sync testing, predictive-model validation, responder agreements and drills, medical-data privacy review, fleet contracts and security assessment. See [National Mobility Product Blueprint](NATIONAL-MOBILITY-PRODUCT-BLUEPRINT.md).\n\n## CEO decision point

The owner is asked to decide only after reviewing the demonstrator:
1. Whether to authorize publication of a **clearly labelled synthetic-data demonstrator**.
2. Which domain/hosting route to use, subject to free-tier limits and availability.
3. Whether any real-world pilot partners or data sources are authorized. No partnership is implied by this project.

The owner is not being asked to approve production use. That remains blocked until the production release requirements are met.
