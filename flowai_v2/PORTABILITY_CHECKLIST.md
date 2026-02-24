# Portability-First Checklist (Customer Readiness)

## Must-Haves Included in v2 Scaffold
- Tenant-safe data model contracts
- Provider-agnostic LLM interface (local + cloud)
- Connector SDK for extensibility
- Policy gate before side effects
- Audit log trail for every run action
- Separation of control-plane and data-plane concerns

## Next to Implement (Phase 2)
- Secrets manager adapters: Vault / AWS / Azure / GCP
- Full Delta writer with ACID merge + checkpointing
- Schema registry + breaking-change detection
- Human approval persistence in DB (not in-memory)
- RBAC and SSO integration hooks
- Observability stack (metrics, tracing, structured event IDs)
- Replay/backfill and exactly-once ingest semantics
- Data contract UI/API for customer governance

## Enterprise Packaging
- Deployment profile packs: local, on-prem, cloud
- Upgrade-safe migrations
- Versioned public APIs
