# D8 — Deployment and Infrastructure

**Revision:** 1.1 implementation consolidation  
**Status:** Owner-approved target; no production provider selected

## 1. Environment separation

Maintain development, test/CI, staging and production as separate environments with separate credentials, databases, object stores and data. Only synthetic data may be used in development and CI. Staging must not silently become production.

## 2. Initial architecture

Single-region deployment; Django/DRF API; PostgreSQL 16 + PostGIS; static React/PWA hosting; background workers only when required; private object storage for evidence; TLS ingress; managed secrets; central logs/metrics/alerts. No Kubernetes or multi-region setup for the initial pilot absent demonstrated need.

## 3. Containers and configuration

Build immutable versioned images. Pin dependencies. Use non-root runtime user, health/readiness probes, environment-specific settings, secret injection and reproducible migrations. Do not use development server, DEBUG, example passwords or permissive CORS in production.

## 4. Database operations

Separate migration role from runtime role. Apply schema changes through reviewed migrations. Enforce RLS and restricted grants. Backups must include database and required object metadata/files. Test point-in-time recovery and full restore before pilot. Protect backup credentials independently.

## 5. Observability and continuity

Monitor API health, database availability, queue lag, audit outbox age/failures, storage, error rates, authentication failures and security events. Define alert ownership, incident response, rollback and service restoration procedures. Do not claim an SLA before funded operational capability exists.

## 6. Cost controls

Project budget remains UGX 0. Prefer free development tooling and owner-controlled quotas. No paid cloud service, domain, storage, SMS, email, hardware or subscription may be activated without a separate explicit budget decision. A free CI runner is not a production hosting plan.

## 7. Production gate

Provider, region, data residency, backups, operational support, cost model, security controls and legal agreements must be decided before production. No deployment is authorised by this document.
