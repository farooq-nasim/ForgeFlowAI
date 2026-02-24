# FlowAI v2 (Backend-Only)

A clean-start, portability-first AI Data Engineering backend focused on agentic ingestion into a Delta medallion lakehouse.

## Principles
- Backend-first contracts before UI
- Tenant-safe by design
- Provider-agnostic LLM runtime (Ollama local + cloud models)
- Deterministic ingestion core with AI reasoning sidecar
- Auditability and policy controls from day one

## Current Scope (Phase 1)
- Setup and health APIs
- Source registration API
- Ingest run API
- Bronze write contract (Delta target abstraction)
- Metadata + glossary generation
- Human-approval hooks (policy-gated)

## Notable Architecture Constraints
- Control plane: PostgreSQL (tenants, sources, runs, audit, glossary, policies)
- Data plane: Delta lakehouse (Bronze first; Silver/Gold later)
- LLM providers: `ollama`, `openai` (adapter ready), extensible
- Connectors: plugin SDK + built-in `postgres`, `file`, `rest`

## Quick Start
```bash
cd flowai_v2/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8110
```

## API
- `GET /health`
- `POST /api/v1/setup/bootstrap`
- `POST /api/v1/sources`
- `GET /api/v1/sources`
- `POST /api/v1/ingest/run`
- `GET /api/v1/ingest/runs/{run_id}`
- `GET /api/v1/approvals?tenant_id=...`
- `GET /api/v1/approvals/{approval_id}`
- `POST /api/v1/approvals/{approval_id}/decision`
