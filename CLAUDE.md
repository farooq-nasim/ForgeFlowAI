# MeridianFlowAI — CLAUDE.md

## 1. Project Overview

**MeridianFlowAI** is a local-first agentic AI data platform that combines:

- **DataFlowAI** — React + SSE streaming UI, Iceberg lakehouse
- **hospital-data-pipeline-langgraph** — FastAPI + LangGraph multi-agent pipeline
- **MERIDIAN showcase** — Dark space UI design system

### Mission
Autonomous data engineering: connect any database → Bronze ingestion → Silver quality → Gold dimensions → ML models → NL analytics, all driven by LLM agents with human-in-the-loop oversight.

### Stack
| Layer     | Technology                                                        |
|-----------|-------------------------------------------------------------------|
| Backend   | FastAPI 0.115+, Python 3.11+, Uvicorn                             |
| Agents    | LangGraph 0.2+ (StateGraph), LangChain tools, ChatOllama          |
| Data lake | PyIceberg (Parquet files, SQLite catalog) — **single source of truth for all data** |
| Query     | DuckDB — reads Parquet files directly, no full table scan needed  |
| Metadata  | PostgreSQL `meridianflowai` — ONLY for operational metadata (glossary, agent runs, source registry) |
| LLM       | Ollama (local), default model: `qwen2.5:7b` (tool-calling support) |
| Frontend  | React 18, Vite 5, TypeScript, Tailwind CSS                        |
| State     | Zustand (persist), TanStack Query                                 |
| Streaming | SSE via FastAPI StreamingResponse + asyncio.Queue                 |

---

## 2. Infrastructure Paths

```
Postgres DB:       postgres:1234@localhost:5432/meridianflowai   ← METADATA ONLY
Iceberg warehouse: /Users/fnasim/lakehouse/warehouse/            ← ALL DATA (Bronze/Silver/Gold)
Iceberg catalog:   /Users/fnasim/lakehouse/catalog/pyiceberg_catalog.db  (SQLite)
Ollama API:        http://localhost:11434
```

### ⚠️ CRITICAL ARCHITECTURE RULE: Lakehouse = Single Source of Truth

**Data** (Bronze / Silver / Gold rows) lives ONLY in Iceberg Parquet files.
**PostgreSQL** stores ONLY operational metadata — NEVER data copies:
- `public.source_connections` — registered data sources
- `public.metadata_catalog`   — column-level metadata / data dictionary
- `public.business_glossary`  — LLM-generated business terms
- `public.agent_runs`         — agent execution history
- `public.approval_requests`  — human-in-the-loop queue
- `public.ml_outputs.*`       — model registry + predictions (coming soon)

### Iceberg namespaces (the data lake)
- `bronze` — raw landing zone: every source (DB tables, files, unstructured) lands here as Parquet
- `silver` — quality-validated, unified schema (coming soon)
- `gold`   — dimensional model, fact tables, ML features (coming soon)

### Bronze layer data flow
```
Source DB / CSV / Parquet / JSON / Excel / Image / Text
    ↓  (IngestAgent reads → PyArrow table)
    ↓  (adds _source_file, _source_name, _ingested_at audit columns)
    ↓
Iceberg bronze namespace  (/lakehouse/warehouse/bronze/<table>/data/*.parquet)
    ↓  (DuckDB reads Parquet files for queries)
    ↓
Bronze Viewer / Pipeline Status / Silver Agent
```

**No PostgreSQL write for data.  Ever.**

---

## 3. Project Structure

```
/Users/fnasim/AgenticFlow/MeridianFlowAI/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app + lifespan + CORS + routers
│   │   ├── config.py            # Pydantic Settings (env-backed)
│   │   ├── api/routes/
│   │   │   ├── health.py        # GET /health, /pipeline/status, /ollama/models
│   │   │   ├── sources.py       # CRUD /sources
│   │   │   ├── ingest.py        # POST /ingest/run (SSE), GET bronze/tables, metadata, glossary
│   │   │   ├── agents.py        # GET /agents, /agents/runs
│   │   │   ├── human_loop.py    # GET /human-loop/pending, POST /human-loop/{id}/decide
│   │   │   └── stubs.py         # /quality/run, /transform/run, /ml/run, /analytics/query → coming_soon
│   │   ├── agents/
│   │   │   ├── base_agent.py    # BaseAgent (LangGraph), AgentState, run_streaming()
│   │   │   ├── ingest_agent.py  # IngestAgent with 6 tools (FULL IMPLEMENTATION)
│   │   │   ├── quality_agent.py # QualityAgent (stub)
│   │   │   ├── gold_agent.py    # GoldAgent (stub)
│   │   │   ├── ml_agent.py      # MLAgent (stub)
│   │   │   └── validator_agent.py # ValidatorAgent (stub)
│   │   ├── services/
│   │   │   ├── database.py      # DatabaseService (multi-source SQLAlchemy)
│   │   │   ├── iceberg.py       # IcebergService (PyIceberg catalog ops)
│   │   │   └── llm.py           # get_llm(), list_ollama_models()
│   │   └── models/
│   │       └── schemas.py       # All Pydantic models
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── main.tsx             # Entry (QueryClient + BrowserRouter + StrictMode)
│   │   ├── App.tsx              # Layout shell + Routes
│   │   ├── index.css            # MERIDIAN design system (CSS variables, glass, animations)
│   │   ├── types/index.ts       # All TypeScript types
│   │   ├── lib/
│   │   │   ├── utils.ts         # cn(), formatNumber(), timeAgo(), etc.
│   │   │   └── api.ts           # Axios client + sourcesApi, agentsApi, ingestApi, healthApi, humanLoopApi
│   │   ├── store/useAppStore.ts # Zustand store (activities, runs, sources, sidebar, model)
│   │   ├── hooks/
│   │   │   ├── useSSE.ts        # Generic SSE streaming hook (fetch + ReadableStream)
│   │   │   └── useAgentRun.ts   # Agent run hook (wraps useSSE, adds Zustand tracking)
│   │   ├── components/
│   │   │   ├── layout/
│   │   │   │   ├── Sidebar.tsx  # Collapsible nav (MERIDIAN styled)
│   │   │   │   └── TopBar.tsx   # Activity bell + status
│   │   │   ├── meridian/
│   │   │   │   ├── GlassPanel.tsx      # Glass-morphism card
│   │   │   │   ├── MedallionBadge.tsx  # Bronze/Silver/Gold layer badge
│   │   │   │   ├── AgentStatusCard.tsx # Live agent run card
│   │   │   │   ├── ProgressStream.tsx  # SSE event log display
│   │   │   │   └── LayerStats.tsx      # Medallion layer table counts
│   │   │   └── ui/                     # 48 shadcn/ui components (copied from DataFlowAI)
│   │   └── pages/
│   │       ├── Dashboard.tsx    # Overview: layers, agents, runs, activity
│   │       ├── Sources.tsx      # Source connections CRUD
│   │       ├── Ingest.tsx       # Ingest Agent UI + SSE stream
│   │       ├── Quality.tsx      # Coming soon stub
│   │       ├── Transform.tsx    # Coming soon stub
│   │       ├── ML.tsx           # Coming soon stub
│   │       ├── Analytics.tsx    # Coming soon stub
│   │       └── Approvals.tsx    # Human-in-the-loop approval queue
│   ├── index.html               # Google Fonts (Syne, DM Mono, Instrument Serif)
│   ├── package.json
│   ├── vite.config.ts           # /api proxy → localhost:8000
│   ├── tailwind.config.ts       # MERIDIAN tokens + shadcn extension
│   └── components.json
└── CLAUDE.md
```

---

## 4. Development Commands

### Start backend
```bash
cd /Users/fnasim/AgenticFlow/MeridianFlowAI/backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Start frontend
```bash
cd /Users/fnasim/AgenticFlow/MeridianFlowAI/frontend
npm install
npm run dev   # → http://localhost:5173
```

### Health checks
```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/v1/pipeline/status
curl http://localhost:8000/api/v1/ollama/models
```

---

## 5. API Routes

| Method | Path                             | Description                          |
|--------|----------------------------------|--------------------------------------|
| GET    | /health                          | System health check                  |
| GET    | /api/v1/pipeline/status          | Layer table counts (Bronze/Silver/Gold) |
| GET    | /api/v1/ollama/models            | Available Ollama models              |
| GET    | /api/v1/sources                  | List source connections              |
| POST   | /api/v1/sources                  | Create source connection             |
| GET    | /api/v1/sources/{id}             | Get source by ID                     |
| POST   | /api/v1/sources/{id}/test        | Test connection                      |
| GET    | /api/v1/sources/{id}/tables      | List tables in source                |
| DELETE | /api/v1/sources/{id}             | Delete source                        |
| POST   | /api/v1/ingest/run               | **Run IngestAgent (SSE stream)**     |
| GET    | /api/v1/ingest/bronze/tables     | List bronze tables                   |
| GET    | /api/v1/ingest/metadata          | Metadata catalog entries             |
| GET    | /api/v1/ingest/glossary          | Business glossary entries            |
| GET    | /api/v1/ingest/runs              | Ingest run history                   |
| GET    | /api/v1/agents                   | Agent registry                       |
| GET    | /api/v1/agents/runs              | All agent run history                |
| GET    | /api/v1/agents/runs/{id}         | Specific run details                 |
| GET    | /api/v1/human-loop/pending       | Pending approval requests            |
| GET    | /api/v1/human-loop/history       | Approval history                     |
| POST   | /api/v1/human-loop/{id}/decide   | Approve or reject                    |

---

## 6. SSE Streaming Pattern

Backend sends newline-delimited JSON frames:
```
data: {"event": "start", "msg": "IngestAgent starting", "pct": 0}\n\n
data: {"event": "log",   "msg": "Connecting to source...", "pct": 10}\n\n
data: {"event": "log",   "msg": "Discovered 5 tables", "pct": 30}\n\n
data: {"event": "done",  "result": {"table_count": 5, "total_rows": 12000}, "pct": 100}\n\n
```

Frontend `useSSE` hook reads the stream via `fetch` + `ReadableStream`. `useAgentRun` wraps it with Zustand tracking.

### asyncio.Queue bridge (critical pattern)
Agent runs synchronously in `asyncio.to_thread()`. It puts log strings into an `asyncio.Queue`. The async `run_streaming()` generator reads from the queue and yields SSE frames:
```python
async def run_streaming(self, **kwargs):
    queue = asyncio.Queue(maxsize=500)
    task = asyncio.create_task(asyncio.to_thread(self.run, log_queue=queue, **kwargs))
    async for item in _drain_queue(queue):
        yield f"data: {json.dumps({'event':'log','msg':item})}\n\n"
    result = await task
    yield f"data: {json.dumps({'event':'done','result':result.dict()})}\n\n"
```

---

## 7. Agent Architecture

### BaseAgent (LangGraph)
- `AgentState` TypedDict: messages, current_step, completed_steps, results, error, pending_approval, human_loop_enabled, log_queue
- StateGraph: `agent` → `check_approval` → `tools` → `agent` (cycle until done)
- `_get_tools()`, `_get_system_prompt()`, `_get_task_prompt()`, `_process_result()` — all abstract
- `log(msg)` — pushes to asyncio.Queue if present, else prints
- Human loop: when a CRITICAL_TOOLS action is requested, state becomes `pending_approval`; agent polls `approval_requests` table every 2 seconds for up to 300s

### IngestAgent (FULL — MVP)
**6 LangChain tools:**
1. `list_source_tables` — lists all tables in source DB
2. `get_table_schema` — column names, types for a table
3. `get_table_sample` — first 5 rows as JSON
4. `ingest_table_to_bronze` — copies table to Postgres `bronze` schema AND Iceberg `bronze` namespace
5. `save_metadata` — writes entry to `warehouse.metadata_catalog`
6. `save_glossary_entry` — writes entry to `warehouse.business_glossary`

**Module-level context** (because LangChain tools must be module-level functions):
```python
_current_source_name: str = ""
_current_target_namespace: str = "bronze"
_db_service: Optional[DatabaseService] = None
_iceberg_service: Optional[IcebergService] = None
```

**Entry point:**
```python
agent.run_ingest(
    source_id="abc",
    source_name="Production DB",
    tables=["patients", "encounters"],  # None = all tables
    target_namespace="bronze",
    model="qwen2.5-coder:7b",
    incremental=False,
    with_metadata=True,
    with_glossary=True,
)
```

### Stub Agents
Quality, Gold, ML, Validator — minimal classes returning `{"status": "coming_soon"}`.

---

## 8. Database Service

```python
db = DatabaseService()

# Warehouse init (idempotent DDL)
db.initialise_warehouse()

# Dynamic source engines
db.add_dynamic_engine("my_source", "postgresql+psycopg2://...")

# Ingest
db.copy_table_to_bronze(source_name, table_name, target_table, incremental)

# Metadata
db.save_metadata_entry(source_name, table_name, columns_json, row_count)
db.save_glossary_entry(table_name, column_name, business_name, description)

# Source connections
db.save_source_connection(name, type, host, port, database, username, password, filepath)
db.list_source_connections() → List[SourceConnection]
db.delete_source_connection(id)
```

---

## 9. MERIDIAN Design System

### Colour palette
```css
--void:       #030108          /* background */
--surface:    rgba(6,2,26,0.65) /* glass panel base */
--cyan-glow:  #4ff8e8          /* primary action / accent */
--warm:       #ff6b4a          /* destructive / ML accent */
--purple:     #a855f7          /* secondary accent / Quality */
--gold:       #fbbf24          /* Gold layer / Transform */
--emerald:    #34d399          /* success / Silver */
--bronze:     #cd7f32          /* Bronze layer */
--silver:     #c0c0dc          /* Silver layer */
```

### Key CSS classes
- `.glass-panel` — glass-morphism card (backdrop-blur-xl, rgba surface, cyan border)
- `.glow-bronze/silver/gold/cyan` — coloured text-shadow glow
- `.gradient-text` — cyan→purple gradient for headings
- `.log-stream` — monospace SSE log container
- `.nav-item.active` — sidebar active state with left indicator bar
- `.agent-pulse` — pulsing ring for running agents

### Fonts
- **Display/headings:** Syne (`font-display`)
- **Code/UI/mono:** DM Mono (`font-mono`)
- **Prose:** Instrument Serif

### Tailwind custom tokens
```
colors.void, colors.abyss, colors.nebula
colors.cyan-glow, colors.warm, colors.purple
colors.gold, colors.emerald, colors.bronze, colors.silver
fontFamily.display, fontFamily.mono, fontFamily.serif
```

---

## 10. Frontend Patterns

### Zustand store
```typescript
const { activities, addActivity, markAllRead } = useAppStore();
const activity = useActivity("ingest"); // typed helper
activity.success("Done", "5 tables");
activity.error("Failed", "Connection timeout");
```

### API (Axios, baseURL = /api/v1)
```typescript
sourcesApi.list()                    // GET /sources
sourcesApi.create(body)              // POST /sources
sourcesApi.test(id)                  // POST /sources/{id}/test
sourcesApi.tables(id)                // GET /sources/{id}/tables
ingestApi.bronzeTables()             // GET /ingest/bronze/tables
healthApi.pipelineStatus()           // GET /pipeline/status
humanLoopApi.pending()               // GET /human-loop/pending
humanLoopApi.decide(id, { decision }) // POST /human-loop/{id}/decide
```

### SSE pattern
```typescript
const { isRunning, events, progress, cancel, reset, runIngest } = useAgentRun("ingest");
// Then call:
await runIngest({ source_id, source_name, tables, model, ... });
// Events auto-populate; use <ProgressStream events={events} ... />
```

---

## 11. Coding Conventions

- **TypeScript:** strict mode, no `any`, explicit return types on functions
- **File naming:** PascalCase for components, camelCase for hooks/utils
- **Imports:** `@/` alias for `src/` (configured in tsconfig + vite)
- **Tailwind:** utility-first, use `cn()` from `@/lib/utils` for conditional classes
- **API calls:** always via typed functions in `@/lib/api.ts`, never raw fetch (except SSE)
- **Python:** Pydantic v2 models, type hints everywhere, `async def` for route handlers
- **Agent tools:** module-level `@tool` decorated functions, set context via `_set_context()`
- **Error handling:** SSE errors yield `{"event":"error","msg":...}` frame; route errors return FastAPI HTTPException

---

## 12. Known Issues & Notes

- **uuid package**: `package.json` lists `uuid` but `useAppStore.ts` uses a local `uid()` fallback — the import of `v4 as uuidv4` is present but the local function is used. Remove either or consolidate.
- **AgentRun.parameters**: typed as `Record<string, unknown> | null` in store; Ingest page casts it to check for `source_name`.
- **SSE timeout**: Vite proxy sets `timeout: 0` and `proxyTimeout: 0` to allow long-running SSE streams without disconnect.
- **Iceberg dual-write**: `ingest_table_to_bronze` writes to both Postgres bronze schema AND Iceberg namespace. On first run, the Iceberg table is created; on subsequent runs it's overwritten (or appended if incremental=True via snapshot append).
- **Human loop polling**: Agent polls `approval_requests` DB table every 2 seconds, max 300 seconds. If no decision arrives, it proceeds with the action anyway (configurable via `human_loop_timeout_seconds`).

---

## 13. Roadmap (Post-MVP)

1. **QualityAgent** — 14 tools: null detection, outlier flagging, constraint validation, schema harmonization → Silver
2. **GoldAgent** — Dimensional modelling: SCD-2 dims, fact tables, feature tables
3. **MLAgent** — Autonomous model selection, training, scikit-learn registry
4. **Analytics** — NL → DuckDB SQL → Recharts visualization
5. **ValidatorAgent** — Cross-layer consistency checker
6. **ExportAgent** — Parquet/CSV export with presigned URLs
7. **Pipeline canvas** — ReactFlow drag-and-drop DAG builder
8. **Authentication** — JWT or local passphrase
9. **Docker** — docker-compose with Postgres + Ollama sidecar
10. **dbt integration** — Optional dbt Core for Silver→Gold transforms

---

## 14. Environment Variables

Copy `.env.example` to `.env` in `backend/`:
```env
WAREHOUSE_DB_URL=postgresql+psycopg2://postgres:1234@localhost:5432/meridianflowai
ICEBERG_WAREHOUSE=/Users/fnasim/lakehouse/warehouse
ICEBERG_CATALOG_URI=sqlite:////Users/fnasim/lakehouse/catalog/pyiceberg_catalog.db
OLLAMA_BASE_URL=http://localhost:11434
DEFAULT_MODEL=qwen2.5-coder:7b
HUMAN_LOOP_ENABLED=true
HUMAN_LOOP_TIMEOUT_SECONDS=300
```

---

## 15. Rules for Claude

- **Never** add `subprocess.run` or shell-out to Python agents — agents run in-process via LangGraph
- **Never** use placeholder `time.sleep()` in async route handlers — use `asyncio.sleep()`
- **Never** hardcode connection strings — always use `settings` from `config.py`
- **Always** use `asyncio.to_thread()` to run synchronous agent code from async routes
- **Always** use `cn()` from `@/lib/utils` for conditional Tailwind class merging
- **Always** add new agent types to both `AgentType` enum (schemas.py) and `AGENT_REGISTRY` (agents route)
- **Always** yield SSE sentinel `None` at end of `run_streaming()` to terminate the async generator
- **Never** block the asyncio event loop — all DB calls in `database.py` must use `asyncio.to_thread()` when called from async context or use SQLAlchemy's `async_engine`
- **Iceberg** operations can be slow — always run them in `asyncio.to_thread()`
- The MERIDIAN design must be preserved — void background, cyan accents, glass panels, DM Mono font
