// ── Enums ─────────────────────────────────────────────────────────────────────

export type AgentType = 'ingest' | 'quality' | 'transform' | 'ml' | 'analytics' | 'validator' | 'export';
export type PipelineStatus = 'pending' | 'running' | 'completed' | 'failed';
export type DataLayer = 'bronze' | 'silver' | 'gold';
export type SourceType =
  | 'postgresql' | 'mysql' | 'sqlite' | 'rest_api'
  | 'csv' | 'tsv' | 'parquet' | 'pq'
  | 'json' | 'jsonl' | 'ndjson'
  | 'avro' | 'excel' | 'text' | 'image';
export type ActivityLevel = 'success' | 'error' | 'warning' | 'info';
export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired';
export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';

// ── Source connection ─────────────────────────────────────────────────────────

export interface SourceConnection {
  id: string;
  name: string;
  source_type: SourceType;
  host?: string;
  port?: number;
  database?: string;
  username?: string;
  file_path?: string;
  api_url?: string;
  status: 'unknown' | 'connected' | 'failed';
  created_at: string;
  last_tested?: string;
}

export interface SourceConnectionCreate {
  name: string;
  source_type: SourceType;
  host?: string;
  port?: number;
  database?: string;
  username?: string;
  password?: string;
  file_path?: string;
  api_url?: string;
}

// ── Agent ─────────────────────────────────────────────────────────────────────

export interface AgentInfo {
  type: AgentType;
  name: string;
  status: 'ready' | 'coming_soon' | 'running';
  endpoint: string;
}

export interface AgentRun {
  id: string;
  agent_type: AgentType;
  status: PipelineStatus;
  started_at: string;
  completed_at?: string;
  summary?: string;
  error?: string;
  parameters?: Record<string, unknown>;
}

// ── SSE events ────────────────────────────────────────────────────────────────

export interface SSEEvent {
  event: 'start' | 'log' | 'tool_call' | 'tool_result' | 'done' | 'error';
  msg: string;
  pct: number;
  result?: Record<string, unknown>;
  [key: string]: unknown;
}

// ── Ingest ────────────────────────────────────────────────────────────────────

export interface IngestRunRequest {
  source_id: string;
  source_name?: string;
  tables?: string[];
  target_namespace?: string;
  model?: string;
  incremental?: boolean;
  with_metadata?: boolean;
  with_glossary?: boolean;
  [key: string]: unknown;
}

export interface IngestResult {
  ingested_tables: string[];
  table_count: number;
  source: string;
  output: string;
  completed: boolean;
}

// ── Layer stats ───────────────────────────────────────────────────────────────

export interface TableInfo {
  name: string;
  schema_name?: string;
  namespace?: string;
  row_count?: number;
  source: 'postgres' | 'iceberg';
}

export interface LayerStats {
  layer: DataLayer;
  table_count: number;
  total_rows: number;
  tables: TableInfo[];
}

export interface PipelineStatusResponse {
  status: string;
  bronze: LayerStats;
  silver: LayerStats;
  gold: LayerStats;
}

// ── Metadata / Glossary ───────────────────────────────────────────────────────

export interface MetadataEntry {
  id: number;
  table_name: string;
  source_database: string;
  column_name: string;
  data_type?: string;
  description?: string;
  is_primary_key: boolean;
  sample_values: string[];
  created_at: string;
}

export interface GlossaryEntry {
  id: number;
  term: string;
  definition: string;
  source_table?: string;
  source_column?: string;
  data_type?: string;
  examples: string[];
  related_terms: string[];
  created_at: string;
}

// ── Human-in-the-loop ─────────────────────────────────────────────────────────

export interface ApprovalRequest {
  id: string;
  agent_type: AgentType;
  approval_type: string;
  title: string;
  description: string;
  tool_name?: string;
  tool_args?: Record<string, unknown>;
  impact_summary?: string;
  affected_tables: string[];
  risk_level: RiskLevel;
  status: ApprovalStatus;
  created_at: string;
  expires_at?: string;
}

// ── Activity ──────────────────────────────────────────────────────────────────

export interface Activity {
  id: string;
  level: ActivityLevel;
  title: string;
  detail?: string;
  source: string;
  timestamp: string;
  read: boolean;
}
