import axios from "axios";

const api = axios.create({
  baseURL: "/api/v1",
  headers: { "Content-Type": "application/json" },
  timeout: 30_000,
});

export default api;

// ── Sources ───────────────────────────────────────────────────────────────────
export const sourcesApi = {
  list:    ()              => api.get("/sources"),
  create:  (body: unknown) => api.post("/sources", body),
  get:     (id: string)    => api.get(`/sources/${id}`),
  test:    (id: string)    => api.post(`/sources/${id}/test`),
  tables:  (id: string)    => api.get(`/sources/${id}/tables`),
  preview: (id: string, limit = 50) => api.get(`/sources/${id}/preview?limit=${limit}`),
  delete:  (id: string)    => api.delete(`/sources/${id}`),
  /** Upload a file as a persistent source */
  uploadFile: (formData: FormData) =>
    axios.post("/api/v1/sources/upload-file", formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 300_000,
    }),
  // Bronze viewer
  bronzeTables:        (namespace = "bronze") => api.get(`/sources/bronze/tables?namespace=${namespace}`),
  bronzeTablePreview:  (table: string, limit = 100, namespace = "bronze") =>
    api.get(`/sources/bronze/tables/${table}/preview?limit=${limit}&namespace=${namespace}`),
  bronzeTableMetadata: (table: string, namespace = "bronze") =>
    api.get(`/sources/bronze/tables/${table}/metadata?namespace=${namespace}`),
  saveTableMetadata: (table: string, body: unknown, namespace = "bronze") =>
    api.put(`/sources/bronze/tables/${table}/table-metadata?namespace=${namespace}`, body),
  bronzeTableQuery: (table: string, body: unknown, namespace = "bronze") =>
    api.post(`/sources/bronze/tables/${table}/query?namespace=${namespace}`, body),
  deleteBronzeTable:   (table: string, purge = true, namespace = "bronze") =>
    api.delete(`/sources/bronze/tables/${table}?purge=${purge}&namespace=${namespace}`),
};

// ── Agents ────────────────────────────────────────────────────────────────────
export const agentsApi = {
  list:    ()                  => api.get("/agents"),
  runs:    (limit = 50)        => api.get(`/agents/runs?limit=${limit}`),
  getRun:  (id: string)        => api.get(`/agents/runs/${id}`),
};

// ── Ingest ────────────────────────────────────────────────────────────────────
export const ingestApi = {
  bronzeTables:     ()                       => api.get("/ingest/bronze/tables"),
  metadata:         ()                       => api.get("/ingest/metadata"),
  glossary:         ()                       => api.get("/ingest/glossary"),
  runs:             ()                       => api.get("/ingest/runs"),
  supportedFormats: ()                       => api.get("/ingest/supported-formats"),
  /** Stage files for ingest — returns { session_id, files, total } */
  uploadFiles: (formData: FormData) =>
    axios.post("/api/v1/ingest/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 120_000,
    }),
};

// ── Health ────────────────────────────────────────────────────────────────────
export const healthApi = {
  check:          () => api.get("/health", { baseURL: "/" }),
  pipelineStatus: () => api.get("/pipeline/status"),
  ollamaModels:   () => api.get("/ollama/models"),
};

// ── Setup ─────────────────────────────────────────────────────────────────────
export const setupApi = {
  getConfig: () => api.get("/setup/config"),
  saveConfig: (body: unknown) => api.put("/setup/config", body),
  validateConfig: (body: unknown) => api.post("/setup/validate", body),
};

// ── Human-in-the-loop ─────────────────────────────────────────────────────────
export const humanLoopApi = {
  pending: ()                              => api.get("/human-loop/pending"),
  history: (limit = 50)                    => api.get(`/human-loop/history?limit=${limit}`),
  decide:  (id: string, body: unknown)     => api.post(`/human-loop/${id}/decide`, body),
};

// ── Approvals (v2 + legacy fallback) ────────────────────────────────────────
export const approvalApi = {
  pending: (tenantId?: string) =>
    api
      .get("/approvals", { params: tenantId ? { tenant_id: tenantId } : undefined })
      .catch(() => humanLoopApi.pending()),
  get: (approvalId: string) => api.get(`/approvals/${approvalId}`),
  decide: (approvalId: string, body: { approved: boolean; decided_by?: string; note?: string }) =>
    api.post(`/approvals/${approvalId}/decision`, body),
  history: (limit = 50) => humanLoopApi.history(limit),
  resumeIngest: (body: {
    tenant_id: string;
    source_id: string;
    approval_id: string;
    objects?: string[];
    user_prompt?: string;
    policy?: Record<string, unknown>;
  }) => api.post("/ingest/run", body),
};

// ── Quality ───────────────────────────────────────────────────────────────────
export const qualityApi = {
  status: () => api.get("/quality/status"),
  runs: (limit = 100) => api.get(`/quality/runs?limit=${limit}`),
  decisionLog: (runId: string) => api.get(`/quality/runs/${runId}/decision-log`),
  templates: () => api.get("/quality/templates"),
  previewPolicy: (body: unknown) => api.post("/quality/policy/preview", body),
  listPolicies: (params?: { policy_id?: string; scope_type?: string; scope_id?: string; limit?: number }) =>
    api.get("/quality/policies", { params }),
  getPolicy: (policyId: string, version?: number) =>
    api.get(`/quality/policies/${policyId}`, { params: { version } }),
  savePolicy: (policyId: string, body: unknown) => api.put(`/quality/policies/${policyId}`, body),
  evaluate: (body?: unknown) => api.post("/quality/evaluate", body ?? { persist_report: true }),
  evaluations: (limit = 20) => api.get(`/quality/evaluations?limit=${limit}`),
};

// ── Transform ────────────────────────────────────────────────────────────────
export const transformApi = {
  status: () => api.get("/transform/status"),
};
