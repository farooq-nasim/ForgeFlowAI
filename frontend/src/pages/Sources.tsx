import { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Database, Plus, Trash2, TestTube, CheckCircle2, XCircle,
  Loader2, Table2, ChevronDown, ChevronUp, Upload, FileText,
  FileJson, FileSpreadsheet, Image, Eye, Search, X, RefreshCw,
  Layers, AlertCircle, ChevronLeft, ChevronRight, BookOpen,
  Info, Tag, Hash, AlertTriangle, Play, Code2,
} from "lucide-react";
import { toast } from "sonner";
import { sourcesApi } from "@/lib/api";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MissionHeader } from "@/components/meridian/MissionHeader";
import { TabStrip } from "@/components/meridian/TabStrip";
import { cn, timeAgo } from "@/lib/utils";
import type { SourceConnection, SourceType } from "@/types";

// ── Helpers ────────────────────────────────────────────────────────────────────

const DB_SOURCE_TYPES: { value: SourceType; label: string }[] = [
  { value: "postgresql", label: "PostgreSQL" },
  { value: "mysql",      label: "MySQL" },
  { value: "sqlite",     label: "SQLite" },
];

const FILE_TYPES = new Set(["csv","parquet","json","jsonl","avro","excel","text","image"]);

function isFileSource(s: SourceConnection) {
  return FILE_TYPES.has(s.source_type);
}

function FileIcon({ type, size = 14 }: { type: string; size?: number }) {
  if (type === "image")                       return <Image size={size} className="flex-shrink-0 text-purple-400" />;
  if (type === "json" || type === "jsonl")    return <FileJson size={size} className="flex-shrink-0 text-warm" />;
  if (type === "excel")                       return <FileSpreadsheet size={size} className="flex-shrink-0 text-emerald" />;
  if (type === "parquet" || type === "avro")  return <Layers size={size} className="flex-shrink-0 text-gold" />;
  return <FileText size={size} className="flex-shrink-0 text-cyan-glow/80" />;
}

const inputCls =
  "w-full bg-white/5 border border-border-m rounded-lg px-3 py-2 text-sm font-mono text-foreground/90 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/40 focus:bg-cyan-glow/5 transition-all";

function apiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { detail?: string; message?: string } | undefined;
    return data?.detail || data?.message || err.message || "Request failed";
  }
  return String(err);
}

// ── Add DB Source Form ─────────────────────────────────────────────────────────

function AddDBSourceForm({ onSuccess }: { onSuccess: () => void }) {
  const [type, setType] = useState<SourceType>("postgresql");
  const [form, setForm] = useState({
    name: "", host: "", port: "5432", database: "", username: "", password: "", file_path: "",
  });
  const qc = useQueryClient();

  const createMut = useMutation({
    mutationFn: (body: unknown) => sourcesApi.create(body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sources"] });
      toast.success("Source added", { description: form.name });
      onSuccess();
    },
    onError: (err: unknown) => toast.error("Failed to add source", { description: String(err) }),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const body: Record<string, unknown> = { name: form.name, source_type: type };
    if (type === "sqlite") {
      body.file_path = form.file_path;
    } else {
      body.host = form.host; body.port = parseInt(form.port, 10);
      body.database = form.database; body.username = form.username; body.password = form.password;
    }
    createMut.mutate(body);
  };

  return (
    <GlassPanel accent="cyan" className="flex flex-col gap-4">
      <div className="flex items-center gap-2 mb-1">
        <Database size={13} className="text-cyan-glow" />
        <span className="text-sm font-mono font-semibold text-foreground/90">Database Connection</span>
      </div>
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">SOURCE TYPE</label>
            <select value={type} onChange={(e) => setType(e.target.value as SourceType)} className={cn(inputCls, "cursor-pointer")}>
              {DB_SOURCE_TYPES.map((t) => (
                <option key={t.value} value={t.value} className="bg-void">{t.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">DISPLAY NAME</label>
            <input required value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} placeholder="e.g. Production DB" className={inputCls} />
          </div>
        </div>

        {type === "sqlite" ? (
          <div>
            <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">FILE PATH</label>
            <input required value={form.file_path} onChange={(e) => setForm((f) => ({ ...f, file_path: e.target.value }))} placeholder="/path/to/database.db" className={inputCls} />
          </div>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-3">
              <div className="col-span-2">
                <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">HOST</label>
                <input required value={form.host} onChange={(e) => setForm((f) => ({ ...f, host: e.target.value }))} placeholder="localhost" className={inputCls} />
              </div>
              <div>
                <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">PORT</label>
                <input required value={form.port} onChange={(e) => setForm((f) => ({ ...f, port: e.target.value }))} placeholder="5432" className={inputCls} />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">DATABASE</label>
                <input required value={form.database} onChange={(e) => setForm((f) => ({ ...f, database: e.target.value }))} placeholder="mydb" className={inputCls} />
              </div>
              <div>
                <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">USERNAME</label>
                <input value={form.username} onChange={(e) => setForm((f) => ({ ...f, username: e.target.value }))} placeholder="postgres" className={inputCls} />
              </div>
              <div>
                <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">PASSWORD</label>
                <input type="password" value={form.password} onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))} placeholder="••••••••" className={inputCls} />
              </div>
            </div>
          </>
        )}

        <button type="submit" disabled={createMut.isPending}
          className="flex items-center justify-center gap-2 py-2.5 rounded-lg bg-cyan-glow/15 border border-cyan-glow/25 text-cyan-glow text-sm font-mono tracking-wide hover:bg-cyan-glow/25 transition-all disabled:opacity-50">
          {createMut.isPending ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
          Add Database Source
        </button>
      </form>
    </GlassPanel>
  );
}

// ── File Source Upload Zone ────────────────────────────────────────────────────

const ACCEPTED_EXTS = ".csv,.tsv,.parquet,.pq,.json,.jsonl,.ndjson,.avro,.xlsx,.xls,.txt,.png,.jpg,.jpeg,.tiff,.tif,.bmp,.gif,.webp";

function FileSourceUpload({ onSuccess }: { onSuccess: () => void }) {
  const [dragging, setDragging]   = useState(false);
  const [uploading, setUploading] = useState(false);
  const [name, setName]           = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();

  const doUpload = useCallback(async (file: File) => {
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (name.trim()) fd.append("name", name.trim());
      await sourcesApi.uploadFile(fd);
      qc.invalidateQueries({ queryKey: ["sources"] });
      toast.success("File source added", { description: file.name });
      setName("");
      onSuccess();
    } catch (err: unknown) {
      toast.error("Upload failed", { description: apiErrorMessage(err) });
    } finally {
      setUploading(false);
    }
  }, [name, qc, onSuccess]);

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files?.[0];
    if (f) doUpload(f);
  }, [doUpload]);

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) doUpload(f);
    e.target.value = "";
  };

  return (
    <GlassPanel accent="warm" className="flex flex-col gap-4">
      <div className="flex items-center gap-2 mb-1">
        <Upload size={13} className="text-warm" />
        <span className="text-sm font-mono font-semibold text-foreground/90">Upload File Source</span>
      </div>

      <div>
        <label className="text-[10px] font-mono text-muted-foreground/60 tracking-wider mb-1 block">DISPLAY NAME (optional — defaults to filename)</label>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Patient Records Q1" className={inputCls} />
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => fileRef.current?.click()}
        className={cn(
          "border-2 border-dashed rounded-xl flex flex-col items-center justify-center py-10 gap-3 cursor-pointer transition-all",
          dragging
            ? "border-warm/60 bg-warm/10"
            : "border-border-m hover:border-warm/30 hover:bg-warm/5"
        )}
      >
        <input ref={fileRef} type="file" accept={ACCEPTED_EXTS} onChange={onFileChange} className="hidden" />
        {uploading ? (
          <>
            <Loader2 size={24} className="text-warm animate-spin" />
            <span className="text-xs font-mono text-muted-foreground/50">Uploading…</span>
          </>
        ) : (
          <>
            <Upload size={24} className="text-warm/60" />
            <div className="text-center">
              <p className="text-sm font-mono text-foreground/70">Drop a file or click to browse</p>
              <p className="text-[11px] font-mono text-muted-foreground/40 mt-1">
                CSV · TSV · Parquet · JSON · Avro · Excel · TXT · Images
              </p>
            </div>
          </>
        )}
      </div>
    </GlassPanel>
  );
}

// ── Data Grid (reusable) ───────────────────────────────────────────────────────

interface DataGridProps {
  columns: string[];
  rows: Record<string, unknown>[];
  total: number;
  maxRows?: number;
  tableName?: string;
}

function DataGrid({ columns, rows, total, maxRows = 100, tableName }: DataGridProps) {
  const [filter, setFilter] = useState("");
  const [page, setPage]     = useState(0);
  const PAGE = 20;

  const filtered = filter
    ? rows.filter((r) => Object.values(r).some((v) => String(v ?? "").toLowerCase().includes(filter.toLowerCase())))
    : rows;

  const paged = filtered.slice(page * PAGE, (page + 1) * PAGE);
  const pages = Math.ceil(filtered.length / PAGE);

  if (columns.length === 0) {
    return <p className="text-[11px] font-mono text-muted-foreground/40 text-center py-4">No columns found</p>;
  }

  return (
    <div className="flex flex-col gap-2">
      {/* Toolbar */}
      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search size={11} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground/40" />
          <input
            value={filter}
            onChange={(e) => { setFilter(e.target.value); setPage(0); }}
            placeholder="Filter rows…"
            className="w-full pl-7 pr-8 py-1.5 text-[11px] font-mono bg-white/5 border border-border-m rounded-lg text-foreground/80 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/30"
          />
          {filter && (
            <button onClick={() => setFilter("")} className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground/40 hover:text-foreground/60">
              <X size={10} />
            </button>
          )}
        </div>
        <span className="text-[10px] font-mono text-muted-foreground/40 whitespace-nowrap">
          {filtered.length.toLocaleString()} / {total.toLocaleString()} rows
          {tableName && <> · <span className="text-cyan-glow/60">{tableName}</span></>}
        </span>
      </div>

      {/* Table */}
      <div className="overflow-auto rounded-lg border border-border-m max-h-72">
        <table className="w-full text-[11px] font-mono border-collapse">
          <thead className="sticky top-0 z-10">
            <tr className="bg-void/90 backdrop-blur">
              {columns.map((col) => (
                <th key={col} className="px-3 py-2 text-left text-[10px] font-semibold text-cyan-glow/70 border-b border-border-m whitespace-nowrap tracking-wide">
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paged.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="text-center py-6 text-muted-foreground/30">No rows match</td>
              </tr>
            ) : (
              paged.map((row, ri) => (
                <tr key={ri} className={cn(
                  "border-b border-border-m/40 transition-colors hover:bg-cyan-glow/5",
                  ri % 2 === 0 ? "bg-transparent" : "bg-white/[0.015]"
                )}>
                  {columns.map((col) => {
                    const val = row[col];
                    const str = val == null ? "" : String(val);
                    return (
                      <td key={col} className="px-3 py-1.5 max-w-[220px] truncate text-foreground/70 align-top">
                        {val == null
                          ? <span className="text-muted-foreground/25 italic">null</span>
                          : <span title={str.length > 50 ? str : undefined}>{str.length > 60 ? str.slice(0, 60) + "…" : str}</span>
                        }
                      </td>
                    );
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {pages > 1 && (
        <div className="flex items-center justify-between">
          <button onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}
            className="flex items-center gap-1 px-2 py-1 text-[10px] font-mono text-muted-foreground/50 hover:text-foreground/70 disabled:opacity-30 disabled:cursor-not-allowed">
            <ChevronLeft size={10} /> Prev
          </button>
          <span className="text-[10px] font-mono text-muted-foreground/40">Page {page + 1} / {pages}</span>
          <button onClick={() => setPage((p) => Math.min(pages - 1, p + 1))} disabled={page >= pages - 1}
            className="flex items-center gap-1 px-2 py-1 text-[10px] font-mono text-muted-foreground/50 hover:text-foreground/70 disabled:opacity-30 disabled:cursor-not-allowed">
            Next <ChevronRight size={10} />
          </button>
        </div>
      )}
      {rows.length < total && rows.length > 0 && (
        <p className="text-[10px] font-mono text-muted-foreground/30 text-center">
          Showing first {maxRows} rows of {total.toLocaleString()} total
        </p>
      )}
    </div>
  );
}

// ── Source Card ────────────────────────────────────────────────────────────────

function SourceCard({ source }: { source: SourceConnection }) {
  const [expanded, setExpanded]     = useState(false);
  const [testing, setTesting]       = useState(false);
  const [testResult, setTestResult] = useState<"ok" | "fail" | null>(null);
  const [testMsg, setTestMsg]       = useState("");
  const [tables, setTables]         = useState<{ full_name: string; rows?: number }[]>([]);
  const [preview, setPreview]       = useState<DataGridProps | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const qc       = useQueryClient();
  const navigate = useNavigate();
  const isFile   = isFileSource(source);
  const isWestHospital = source.name.toLowerCase() === "west hospital";

  const deleteMut = useMutation({
    mutationFn: () => sourcesApi.delete(source.id),
    onSuccess:  () => { qc.invalidateQueries({ queryKey: ["sources"] }); toast.success("Source removed"); },
    onError:    () => toast.error("Failed to remove source"),
  });

  const handleTest = async () => {
    setTesting(true); setTestResult(null); setTestMsg("");
    try {
      const res = await sourcesApi.test(source.id);
      const msg = (res.data as { message?: string }).message ?? "OK";
      setTestResult("ok"); setTestMsg(msg);
      toast.success("OK · " + msg, { description: source.name });
    } catch {
      setTestResult("fail");
      toast.error("Connection failed", { description: source.name });
    } finally { setTesting(false); }
  };

  const handleExpand = async () => {
    if (!expanded) {
      if (isFile) {
        setPreviewLoading(true);
        try {
          const res = await sourcesApi.preview(source.id, 50);
          const d = res.data as { columns: string[]; rows: Record<string, unknown>[]; total: number };
          setPreview({ columns: d.columns, rows: d.rows, total: d.total, tableName: source.name });
          setTables([{ full_name: source.name, rows: d.total }]);
        } catch { setPreview(null); }
        finally { setPreviewLoading(false); }
      } else if (tables.length === 0) {
        try {
          const res = await sourcesApi.tables(source.id);
          const raw = (res.data as { tables: unknown[] }).tables ?? [];
          setTables(raw.map((t) =>
            typeof t === "string"
              ? { full_name: t }
              : { full_name: (t as { full_name: string }).full_name, rows: (t as { rows?: number }).rows }
          ));
        } catch { setTables([]); }
      }
    }
    setExpanded((v) => !v);
  };

  return (
    <GlassPanel className="flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <div className={cn(
          "w-9 h-9 rounded-lg border flex items-center justify-center flex-shrink-0",
          isFile ? "bg-warm/10 border-warm/15" : "bg-cyan-glow/10 border-cyan-glow/15"
        )}>
          {isFile ? (
            <FileIcon type={source.source_type} size={15} />
          ) : (
            <Database size={15} className={cn(isWestHospital ? "text-cyan-glow" : "text-cyan-glow/80")} />
          )}
        </div>

        <div className="flex-1 min-w-0">
          <div
            className={cn(
              "font-mono text-sm font-semibold truncate",
              isWestHospital ? "text-cyan-glow" : "text-foreground/90"
            )}
          >
            {source.name}
          </div>
          <div
            className={cn(
              "text-[11px] font-mono truncate",
              isWestHospital ? "text-cyan-glow" : "text-muted-foreground/50"
            )}
          >
            <span className="uppercase tracking-wide">{source.source_type}</span>
            {source.host     && ` · ${source.host}:${source.port ?? ""}/${source.database ?? ""}`}
            {source.file_path && ` · …/${source.file_path.split("/").slice(-2).join("/")}`}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {testResult === "ok"   && <span title={testMsg}><CheckCircle2 size={13} className="text-emerald" /></span>}
          {testResult === "fail" && <XCircle      size={13} className="text-destructive" />}

          <button onClick={handleTest} disabled={testing}
            className={cn(
              "flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-[11px] font-mono transition-all border border-transparent hover:border-white/8",
              isWestHospital
                ? "text-cyan-glow hover:text-cyan-glow hover:bg-cyan-glow/10"
                : "text-muted-foreground/60 hover:text-foreground/80 hover:bg-white/5"
            )}>
            {testing ? <Loader2 size={12} className="animate-spin" /> : <TestTube size={12} />}
            Test
          </button>

          <button
            onClick={() => {
              const q = new URLSearchParams({
                source: source.id,
                source_name: source.name,
              });
              navigate(`/ingest?${q.toString()}`);
            }}
            className="flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-[11px] font-mono text-cyan-glow/60 hover:text-cyan-glow hover:bg-cyan-glow/10 transition-all border border-transparent hover:border-cyan-glow/20">
            <Play size={11} />
            Ingest
          </button>

          <button onClick={handleExpand}
            className={cn(
              "flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-[11px] font-mono transition-all border border-transparent hover:border-white/8",
              isWestHospital
                ? "text-cyan-glow hover:text-cyan-glow hover:bg-cyan-glow/10"
                : "text-muted-foreground/60 hover:text-foreground/80 hover:bg-white/5"
            )}>
            {isFile ? <Eye size={12} /> : <Table2 size={12} />}
            {isFile ? "Preview" : "Tables"}
            {expanded ? <ChevronUp size={10} /> : <ChevronDown size={10} />}
          </button>

          <button onClick={() => deleteMut.mutate()} disabled={deleteMut.isPending}
            className="p-1.5 rounded-lg text-muted-foreground/40 hover:text-destructive hover:bg-destructive/10 transition-all">
            {deleteMut.isPending ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
          </button>
        </div>
      </div>

      {/* Expanded content */}
      {expanded && (
        <div className="pt-2 border-t border-border-m">
          {previewLoading ? (
            <div className="flex items-center justify-center py-6">
              <Loader2 size={16} className="animate-spin text-cyan-glow/40" />
            </div>
          ) : isFile && preview ? (
            <DataGrid {...preview} maxRows={50} />
          ) : tables.length === 0 ? (
            <p className="text-[11px] font-mono text-muted-foreground/40 text-center py-3">No tables found or connection error</p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {tables.map((t) => (
                <span key={t.full_name}
                  className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 border border-white/8 text-muted-foreground/70">
                  {t.full_name}
                  {t.rows != null && <span className="text-muted-foreground/40 ml-1">({t.rows.toLocaleString()})</span>}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {source.created_at && (
        <div className={cn("text-[10px] font-mono", isWestHospital ? "text-cyan-glow/80" : "text-muted-foreground/30")}>
          Added {timeAgo(source.created_at)}
        </div>
      )}
    </GlassPanel>
  );
}

// ── Metadata types ─────────────────────────────────────────────────────────────

interface ColMeta {
  column_name:    string;
  data_type:      string | null;
  description:    string | null;
  is_primary_key: boolean;
  is_nullable:    boolean;
  sample_values:  string[];
}

interface GlossaryEntry {
  term:          string;
  definition:    string;
  source_column: string | null;
  data_type:     string | null;
  examples:      string[];
  related_terms: string[];
}

interface BronzeMetadata {
  table:     string;
  namespace: string;
  columns:   { name: string; type: string }[];
  col_meta:  ColMeta[];
  glossary:  GlossaryEntry[];
  table_metadata?: TableMetadataProfile | null;
}

interface TableMetadataProfile {
  namespace: string;
  table_name: string;
  description: string | null;
  owner: string | null;
  domain: string | null;
  tags: string[];
  transformation_rules: string | null;
  metadata: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
}

// ── Metadata Panel ─────────────────────────────────────────────────────────────

function MetadataPanel({ tableName, namespace, onClose }: { tableName: string; namespace: string; onClose: () => void }) {
  const qc = useQueryClient();
  const [activeSection, setActiveSection] = useState<"columns" | "glossary" | "table">("table");
  const [description, setDescription] = useState("");
  const [owner, setOwner] = useState("");
  const [domain, setDomain] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [transformationRules, setTransformationRules] = useState("");
  const [metadataText, setMetadataText] = useState("{}");

  const { data, isLoading, isError } = useQuery({
    queryKey:  ["bronze-metadata", namespace, tableName],
    queryFn:   () => sourcesApi.bronzeTableMetadata(tableName, namespace).then((r) => r.data as BronzeMetadata),
    staleTime: 60_000,
  });

  useEffect(() => {
    const m = data?.table_metadata;
    setDescription(m?.description ?? "");
    setOwner(m?.owner ?? "");
    setDomain(m?.domain ?? "");
    setTagsText((m?.tags ?? []).join(", "));
    setTransformationRules(m?.transformation_rules ?? "");
    setMetadataText(JSON.stringify(m?.metadata ?? {}, null, 2));
  }, [data?.table_metadata, tableName, namespace]);

  const saveMetaMutation = useMutation({
    mutationFn: async () => {
      let parsedMetadata: Record<string, unknown> = {};
      try {
        parsedMetadata = JSON.parse(metadataText || "{}") as Record<string, unknown>;
      } catch {
        throw new Error("Metadata JSON is invalid");
      }
      const tags = tagsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      return sourcesApi.saveTableMetadata(
        tableName,
        {
          description: description || null,
          owner: owner || null,
          domain: domain || null,
          tags,
          transformation_rules: transformationRules || null,
          metadata: parsedMetadata,
        },
        namespace,
      );
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["bronze-metadata", namespace, tableName] });
      toast.success("Table metadata saved");
    },
    onError: (err: unknown) => {
      toast.error("Failed to save table metadata", { description: apiErrorMessage(err) });
    },
  });

  const colMetaMap = new Map<string, ColMeta>(
    (data?.col_meta ?? []).map((m) => [m.column_name, m])
  );

  return (
    <div className="border-t border-border-m bg-white/[0.015]">
      {/* Panel header */}
      <div className="flex items-center gap-2 px-4 py-2.5 border-b border-border-m">
        <BookOpen size={12} className="text-purple-400/70" />
        <span className="text-[11px] font-mono font-semibold text-purple-400/80 tracking-wide">METADATA</span>
        <span className="text-[10px] font-mono text-muted-foreground/30">{tableName}</span>

        {/* Section toggle */}
        <div className="flex gap-0.5 ml-auto mr-2 p-0.5 rounded-lg bg-white/5 border border-border-m">
          {(["table", "columns", "glossary"] as const).map((s) => (
            <button key={s} onClick={() => setActiveSection(s)}
              className={cn(
                "px-2.5 py-1 rounded-md text-[10px] font-mono tracking-wide transition-all",
                activeSection === s
                  ? "bg-purple-500/15 text-purple-400 border border-purple-500/20"
                  : "text-muted-foreground/40 hover:text-foreground/60"
              )}>
              {s === "table" ? "Table" : s === "columns" ? "Columns" : "Glossary"}
              {s === "glossary" && data && data.glossary.length > 0 && (
                <span className="ml-1 text-purple-400/50">({data.glossary.length})</span>
              )}
            </button>
          ))}
        </div>

        <button onClick={onClose} className="p-1 rounded text-muted-foreground/30 hover:text-foreground/60 transition-colors">
          <X size={11} />
        </button>
      </div>

      {/* Panel body */}
      <div className="px-4 py-3 max-h-72 overflow-y-auto">
        {isLoading ? (
          <div className="flex items-center justify-center py-8 gap-2">
            <Loader2 size={14} className="animate-spin text-purple-400/40" />
            <span className="text-[11px] font-mono text-muted-foreground/30">Loading metadata…</span>
          </div>
        ) : isError ? (
          <div className="flex items-center gap-2 py-4 text-destructive/60">
            <AlertTriangle size={13} />
            <span className="text-[11px] font-mono">Failed to load metadata</span>
          </div>
        ) : activeSection === "table" ? (
          <div className="flex flex-col gap-2.5">
            <label className="text-[10px] font-mono text-muted-foreground/55">Description</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2 text-[11px] font-mono text-foreground/80 focus:outline-none focus:border-cyan-glow/30"
              placeholder="Describe what this table represents"
            />

            <div className="grid grid-cols-2 gap-2">
              <div className="flex flex-col gap-1">
                <label className="text-[10px] font-mono text-muted-foreground/55">Owner</label>
                <input
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-1.5 text-[11px] font-mono text-foreground/80 focus:outline-none focus:border-cyan-glow/30"
                  placeholder="team or person"
                />
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-[10px] font-mono text-muted-foreground/55">Domain</label>
                <input
                  value={domain}
                  onChange={(e) => setDomain(e.target.value)}
                  className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-1.5 text-[11px] font-mono text-foreground/80 focus:outline-none focus:border-cyan-glow/30"
                  placeholder="clinical, billing, ops"
                />
              </div>
            </div>

            <label className="text-[10px] font-mono text-muted-foreground/55">Tags (comma separated)</label>
            <input
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
              className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-1.5 text-[11px] font-mono text-foreground/80 focus:outline-none focus:border-cyan-glow/30"
              placeholder="hipaa, pii, high_priority"
            />

            <label className="text-[10px] font-mono text-muted-foreground/55">Transformation Rules</label>
            <textarea
              value={transformationRules}
              onChange={(e) => setTransformationRules(e.target.value)}
              rows={3}
              className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2 text-[11px] font-mono text-foreground/80 focus:outline-none focus:border-cyan-glow/30"
              placeholder="Document table-level transform logic or downstream contracts"
            />

            <label className="text-[10px] font-mono text-muted-foreground/55">Custom Metadata (JSON)</label>
            <textarea
              value={metadataText}
              onChange={(e) => setMetadataText(e.target.value)}
              rows={4}
              className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2 text-[11px] font-mono text-foreground/80 focus:outline-none focus:border-cyan-glow/30"
              placeholder='{"sla":"daily","retention_days":365}'
            />

            <div className="flex justify-end pt-1">
              <button
                onClick={() => saveMetaMutation.mutate()}
                disabled={saveMetaMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg border border-cyan-glow/25 bg-cyan-glow/15 px-3 py-1.5 text-[11px] font-mono text-cyan-glow hover:bg-cyan-glow/20 disabled:opacity-60"
              >
                {saveMetaMutation.isPending ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
                Save Table Metadata
              </button>
            </div>
          </div>
        ) : activeSection === "columns" ? (
          /* ── Column metadata section ── */
          <div className="flex flex-col gap-1.5">
            {(data?.columns ?? []).map((col) => {
              const meta = colMetaMap.get(col.name);
              return (
                <div key={col.name}
                  className="flex items-start gap-3 px-3 py-2 rounded-lg bg-white/[0.02] border border-white/5 hover:border-white/8 transition-colors">
                  {/* Column name + PK badge */}
                  <div className="flex items-center gap-1.5 min-w-[140px]">
                    {meta?.is_primary_key ? (
                      <Hash size={10} className="text-gold/70 flex-shrink-0" />
                    ) : (
                      <div className="w-2.5 h-2.5 rounded-sm bg-cyan-glow/10 border border-cyan-glow/15 flex-shrink-0" />
                    )}
                    <span className="text-[11px] font-mono font-semibold text-foreground/80 truncate">{col.name}</span>
                  </div>
                  {/* Iceberg type */}
                  <span className="text-[10px] font-mono text-cyan-glow/40 min-w-[80px] truncate">{col.type}</span>
                  {/* Description */}
                  <div className="flex-1 min-w-0">
                    {meta?.description ? (
                      <p className="text-[11px] font-mono text-muted-foreground/60 truncate">{meta.description}</p>
                    ) : (
                      <p className="text-[10px] font-mono text-muted-foreground/25 italic">No description</p>
                    )}
                    {/* Sample values */}
                    {meta?.sample_values && meta.sample_values.length > 0 && (
                      <div className="flex gap-1 mt-1 flex-wrap">
                        {meta.sample_values.slice(0, 4).map((v, i) => (
                          <span key={i} className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/5 border border-white/8 text-muted-foreground/40 truncate max-w-[100px]">
                            {v}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  {/* Nullable indicator */}
                  {meta && (
                    <span className={cn(
                      "text-[9px] font-mono px-1.5 py-0.5 rounded border flex-shrink-0",
                      meta.is_nullable
                        ? "text-muted-foreground/30 border-white/5"
                        : "text-emerald/50 border-emerald/10"
                    )}>
                      {meta.is_nullable ? "nullable" : "required"}
                    </span>
                  )}
                </div>
              );
            })}
            {(data?.columns ?? []).length === 0 && (
              <p className="text-[11px] font-mono text-muted-foreground/30 text-center py-4">No columns found</p>
            )}
          </div>
        ) : (
          /* ── Glossary section ── */
          <div className="flex flex-col gap-2">
            {(data?.glossary ?? []).length === 0 ? (
              <div className="flex flex-col items-center py-8 gap-2">
                <BookOpen size={20} className="text-muted-foreground/15" />
                <p className="text-[11px] font-mono text-muted-foreground/30">No glossary terms yet</p>
                <p className="text-[10px] font-mono text-muted-foreground/20">
                  Run the Ingest Agent with glossary extraction enabled to populate this
                </p>
              </div>
            ) : (
              (data?.glossary ?? []).map((g) => (
                <div key={g.term} className="px-3 py-2.5 rounded-lg bg-white/[0.02] border border-white/5 hover:border-purple-500/10 transition-colors">
                  <div className="flex items-center gap-2 mb-1">
                    <Tag size={10} className="text-purple-400/60 flex-shrink-0" />
                    <span className="text-[12px] font-mono font-semibold text-foreground/80">{g.term}</span>
                    {g.source_column && (
                      <span className="text-[9px] font-mono text-muted-foreground/30">· {g.source_column}</span>
                    )}
                    {g.data_type && (
                      <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-purple-500/5 border border-purple-500/10 text-purple-400/40 ml-auto">
                        {g.data_type}
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] font-mono text-muted-foreground/60 leading-relaxed">{g.definition}</p>
                  {g.examples.length > 0 && (
                    <div className="flex gap-1 mt-1.5 flex-wrap">
                      {g.examples.slice(0, 4).map((ex, i) => (
                        <span key={i} className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/5 border border-white/8 text-muted-foreground/40">
                          {ex}
                        </span>
                      ))}
                    </div>
                  )}
                  {g.related_terms.length > 0 && (
                    <div className="flex items-center gap-1 mt-1.5">
                      <span className="text-[9px] font-mono text-muted-foreground/25">Related:</span>
                      {g.related_terms.slice(0, 3).map((rt, i) => (
                        <span key={i} className="text-[9px] font-mono text-purple-400/40">{rt}</span>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Delete Confirm Dialog ──────────────────────────────────────────────────────

function DeleteConfirmDialog({
  tableName,
  onConfirm,
  onCancel,
  isDeleting,
}: {
  tableName: string;
  onConfirm: (purge: boolean) => void;
  onCancel: () => void;
  isDeleting: boolean;
}) {
  const [purge, setPurge] = useState(true);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-void/80 backdrop-blur-sm">
      <div className="w-[380px] bg-[#06021a] border border-destructive/20 rounded-xl shadow-2xl p-5 flex flex-col gap-4">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-destructive/10 border border-destructive/20 flex items-center justify-center flex-shrink-0">
            <AlertTriangle size={16} className="text-destructive/80" />
          </div>
          <div>
            <h3 className="text-sm font-mono font-semibold text-foreground/90">Delete Bronze Table</h3>
            <p className="text-[11px] font-mono text-muted-foreground/50">This action cannot be undone</p>
          </div>
        </div>

        <div className="px-3 py-2.5 rounded-lg bg-white/[0.03] border border-white/8">
          <p className="text-[11px] font-mono text-muted-foreground/60">
            Table: <span className="text-foreground/80 font-semibold">{tableName}</span>
          </p>
        </div>

        {/* Purge toggle */}
        <label className="flex items-center gap-3 cursor-pointer group">
          <div
            onClick={() => setPurge((v) => !v)}
            className={cn(
              "w-8 h-4 rounded-full transition-all relative flex-shrink-0 border",
              purge
                ? "bg-destructive/30 border-destructive/40"
                : "bg-white/10 border-white/15"
            )}>
            <div className={cn(
              "w-3 h-3 rounded-full absolute top-0.5 transition-all",
              purge ? "left-4 bg-destructive/80" : "left-0.5 bg-white/40"
            )} />
          </div>
          <div>
            <p className="text-[11px] font-mono text-foreground/70">Delete Parquet files from disk</p>
            <p className="text-[10px] font-mono text-muted-foreground/35">
              {purge ? "Data files will be permanently erased" : "Only removes the catalog entry"}
            </p>
          </div>
        </label>

        <div className="flex gap-2 pt-1">
          <button onClick={onCancel} disabled={isDeleting}
            className="flex-1 py-2 rounded-lg text-[12px] font-mono text-muted-foreground/60 bg-white/5 hover:bg-white/8 border border-white/8 transition-all">
            Cancel
          </button>
          <button onClick={() => onConfirm(purge)} disabled={isDeleting}
            className="flex-1 py-2 rounded-lg text-[12px] font-mono text-white/90 bg-destructive/20 hover:bg-destructive/30 border border-destructive/30 transition-all flex items-center justify-center gap-2 disabled:opacity-50">
            {isDeleting ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
            Delete Table
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Bronze Viewer ─────────────────────────────────────────────────────────────

/** Shape returned by GET /sources/bronze/tables (Iceberg-native) */
interface BronzeTable {
  name:       string;                          // table name in Iceberg
  namespace:  string;                          // "bronze"
  full_name:  string;                          // "bronze.table_name"
  row_count:  number;
  columns:    { name: string; type: string }[];
}

interface TableSqlResult {
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
}

// Built-in known namespaces + allow custom entry
const KNOWN_NAMESPACES = ["bronze", "silver", "gold", "bronze_staging", "bronze_raw"];

function BronzeViewer({ defaultNamespace = "bronze" }: { defaultNamespace?: string }) {
  const qc = useQueryClient();
  const [namespace, setNamespace]           = useState(defaultNamespace);
  const [customNs, setCustomNs]             = useState("");
  const [showCustomNs, setShowCustomNs]     = useState(false);
  const [activeTable, setActiveTable]       = useState<string | null>(null);
  const [activePanel, setActivePanel]       = useState<"preview" | "metadata" | "sql" | null>(null);
  const [previewData, setPreviewData]       = useState<DataGridProps | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [sqlText, setSqlText]               = useState("SELECT * FROM __table__ LIMIT 100");
  const [sqlData, setSqlData]               = useState<DataGridProps | null>(null);
  const [sqlLoading, setSqlLoading]         = useState(false);
  const [filter, setFilter]                 = useState("");
  const [deleteTarget, setDeleteTarget]     = useState<string | null>(null);
  const [isDeleting, setIsDeleting]         = useState(false);

  const effectiveNs = showCustomNs && customNs.trim() ? customNs.trim() : namespace;
  const fixedNamespace = defaultNamespace === "silver" || defaultNamespace === "gold";

  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey:        ["bronze-tables-viewer", effectiveNs],
    queryFn:         () => sourcesApi.bronzeTables(effectiveNs).then((r) => r.data as { tables: BronzeTable[]; total: number; namespace: string }),
    staleTime:        0,
    refetchOnMount:   "always",
    refetchInterval:  5_000,
  });

  const tables   = data?.tables ?? [];
  const filtered = filter
    ? tables.filter((t) => t.name.toLowerCase().includes(filter.toLowerCase()))
    : tables;

  const openTable = async (tableName: string, panel: "preview" | "metadata" | "sql") => {
    // Toggle off if same table + same panel
    if (activeTable === tableName && activePanel === panel) {
      setActiveTable(null); setActivePanel(null); setPreviewData(null);
      return;
    }
    setActiveTable(tableName);
    setActivePanel(panel);
    setPreviewData(null);
    if (panel === "sql") {
      setSqlData(null);
      setSqlText("SELECT * FROM __table__ LIMIT 100");
    }

    if (panel === "preview") {
      setPreviewLoading(true);
      try {
        const res = await sourcesApi.bronzeTablePreview(tableName, 100, effectiveNs);
        const d = res.data as {
          columns: { name: string; type: string }[];
          rows:    Record<string, unknown>[];
          total:   number;
          storage: string;
        };
        setPreviewData({ columns: d.columns.map((c) => c.name), rows: d.rows, total: d.total, tableName });
      } catch (err) {
        toast.error("Failed to load preview", { description: String(err) });
        setActiveTable(null); setActivePanel(null);
      } finally { setPreviewLoading(false); }
    }
  };

  const runSql = async () => {
    if (!activeTable) return;
    setSqlLoading(true);
    try {
      const res = await sourcesApi.bronzeTableQuery(
        activeTable,
        { query: sqlText, limit: 300 },
        effectiveNs,
      );
      const d = res.data as TableSqlResult;
      setSqlData({
        columns: d.columns,
        rows: d.rows,
        total: d.row_count,
        maxRows: 300,
        tableName: `${activeTable} (SQL)`,
      });
    } catch (err: unknown) {
      toast.error("Query failed", { description: apiErrorMessage(err) });
    } finally {
      setSqlLoading(false);
    }
  };

  const handleDelete = async (tableName: string, purge: boolean) => {
    setIsDeleting(true);
    try {
      await sourcesApi.deleteBronzeTable(tableName, purge, effectiveNs);
      toast.success("Table deleted", { description: `${effectiveNs}.${tableName}` });
      qc.invalidateQueries({ queryKey: ["bronze-tables-viewer"] });
      if (activeTable === tableName) { setActiveTable(null); setActivePanel(null); }
    } catch (err) {
      toast.error("Failed to delete table", { description: String(err) });
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      {/* Header with namespace selector */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <div className="w-2.5 h-2.5 rounded-full bg-[#cd7f32]" />
          <h2 className="text-base font-display font-bold text-foreground/90">Layer Viewer</h2>
          {data && (
            <span className="text-[11px] font-mono text-muted-foreground/40 ml-1">
              {data.total} table{data.total !== 1 ? "s" : ""}
            </span>
          )}
          <span className="text-[9px] font-mono px-1.5 py-0.5 rounded-full border border-cyan-glow/20 text-cyan-glow/50 tracking-wider">
            ICEBERG · PARQUET
          </span>
        </div>

        {/* Namespace selector */}
        <div className="flex items-center gap-2">
          {fixedNamespace ? (
            <span className="text-[10px] font-mono px-2 py-1 rounded border border-[#c0c0dc]/25 text-[#c0c0dc] bg-[#c0c0dc]/10 tracking-wide uppercase">
              {effectiveNs}
            </span>
          ) : (
            <>
              <span className="text-[10px] font-mono text-muted-foreground/40 tracking-wider">NAMESPACE</span>

              {showCustomNs ? (
                <div className="flex items-center gap-1.5">
                  <input
                    value={customNs}
                    onChange={(e) => setCustomNs(e.target.value)}
                    placeholder="custom_namespace"
                    className="w-40 px-2 py-1 text-[11px] font-mono bg-white/5 border border-cyan-glow/20 rounded-lg text-foreground/80 focus:outline-none focus:border-cyan-glow/40"
                    autoFocus
                  />
                  <button onClick={() => { setShowCustomNs(false); setCustomNs(""); }}
                    className="p-1 rounded text-muted-foreground/30 hover:text-foreground/60 transition-colors">
                    <X size={11} />
                  </button>
                </div>
              ) : (
                <div className="flex gap-0.5 p-0.5 rounded-lg bg-white/[0.03] border border-border-m">
                  {KNOWN_NAMESPACES.slice(0, 4).map((ns) => (
                    <button key={ns} onClick={() => setNamespace(ns)}
                      className={cn(
                        "px-2.5 py-1 rounded-md text-[10px] font-mono tracking-wide transition-all",
                        effectiveNs === ns
                          ? ns === "bronze"  ? "bg-[#cd7f32]/15 text-[#cd7f32] border border-[#cd7f32]/25"
                          : ns === "silver"  ? "bg-[#c0c0dc]/15 text-[#c0c0dc] border border-[#c0c0dc]/25"
                          : ns === "gold"    ? "bg-gold/15 text-gold border border-gold/25"
                          : "bg-cyan-glow/15 text-cyan-glow border border-cyan-glow/25"
                          : "text-muted-foreground/40 hover:text-foreground/60"
                      )}>
                      {ns}
                    </button>
                  ))}
                  <button onClick={() => setShowCustomNs(true)}
                    title="Browse custom namespace"
                    className="px-2 py-1 rounded-md text-[10px] font-mono text-muted-foreground/30 hover:text-cyan-glow/60 transition-all">
                    <Info size={10} />
                  </button>
                </div>
              )}
            </>
          )}

          <button onClick={() => refetch()}
            className={cn("p-1.5 rounded-lg text-muted-foreground/50 hover:text-foreground/70 hover:bg-white/5 transition-all", isFetching && "animate-spin text-cyan-glow/60")}>
            <RefreshCw size={13} />
          </button>
        </div>
      </div>

      {tables.length > 5 && (
        <div className="relative">
          <Search size={11} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground/40" />
          <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter tables…"
            className="w-full pl-7 py-2 text-[11px] font-mono bg-white/5 border border-border-m rounded-lg text-foreground/80 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/30" />
        </div>
      )}

      {isLoading ? (
        <div className="flex items-center justify-center py-10">
          <Loader2 size={18} className="animate-spin text-cyan-glow/40" />
        </div>
      ) : filtered.length === 0 ? (
        <GlassPanel className="flex flex-col items-center py-12 gap-3">
          <AlertCircle size={28} className="text-muted-foreground/20" />
          <p className="text-sm font-mono text-muted-foreground/40">No tables in <span className="text-cyan-glow/50">{effectiveNs}</span></p>
          <p className="text-[11px] font-mono text-muted-foreground/30">
            {effectiveNs === "bronze" ? "Ingest data from a source to populate the Bronze lakehouse" : "No Iceberg tables found in this namespace"}
          </p>
        </GlassPanel>
      ) : (
        <div className="flex flex-col gap-2">
          {filtered.map((t) => (
            <GlassPanel key={t.name} className="overflow-hidden p-0">
              {/* Table header row */}
              <div className="flex items-center gap-3 px-4 py-3">
                <div className="w-7 h-7 rounded-md bg-[#cd7f32]/10 border border-[#cd7f32]/20 flex items-center justify-center flex-shrink-0">
                  <Table2 size={12} className="text-[#cd7f32]/70" />
                </div>
                {/* Name — click to toggle preview */}
                <button
                  onClick={() => openTable(t.name, "preview")}
                  className="flex-1 min-w-0 text-left">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm text-foreground/85 truncate">{t.name}</span>
                    <span className="text-[9px] font-mono text-cyan-glow/40 hidden sm:inline">{t.full_name}</span>
                  </div>
                  <span className="text-[10px] font-mono text-muted-foreground/40">
                    {t.row_count.toLocaleString()} rows · {t.columns.length} columns · Parquet/Iceberg
                  </span>
                </button>

                {/* Column chips */}
                <div className="hidden lg:flex gap-1 items-center">
                  {t.columns.slice(0, 5).map((c) => (
                    <span key={c.name} title={c.type} className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/5 border border-white/8 text-muted-foreground/50 whitespace-nowrap">
                      {c.name}
                    </span>
                  ))}
                  {t.columns.length > 5 && (
                    <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/5 border border-white/8 text-muted-foreground/30">
                      +{t.columns.length - 5}
                    </span>
                  )}
                </div>

                {/* Action buttons */}
                <div className="flex items-center gap-1 ml-1">
                  {/* Metadata */}
                  <button
                    onClick={() => openTable(t.name, "metadata")}
                    title="View column metadata & glossary"
                    className={cn(
                      "flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-mono transition-all border",
                      activeTable === t.name && activePanel === "metadata"
                        ? "bg-purple-500/15 border-purple-500/25 text-purple-400"
                        : "text-muted-foreground/40 hover:text-purple-400/70 hover:bg-purple-500/5 border-transparent hover:border-purple-500/10"
                    )}>
                    <BookOpen size={11} />
                    <span className="hidden sm:inline">Meta</span>
                  </button>

                  {/* SQL */}
                  <button
                    onClick={() => openTable(t.name, "sql")}
                    title="Run SQL on this table"
                    className={cn(
                      "flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-mono transition-all border",
                      activeTable === t.name && activePanel === "sql"
                        ? "bg-emerald/15 border-emerald/25 text-emerald"
                        : "text-muted-foreground/40 hover:text-emerald/70 hover:bg-emerald/5 border-transparent hover:border-emerald/10"
                    )}>
                    <Code2 size={11} />
                    <span className="hidden sm:inline">SQL</span>
                  </button>

                  {/* Preview toggle */}
                  <button
                    onClick={() => openTable(t.name, "preview")}
                    title="Preview data"
                    className={cn(
                      "flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-[10px] font-mono transition-all border",
                      activeTable === t.name && activePanel === "preview"
                        ? "bg-cyan-glow/15 border-cyan-glow/25 text-cyan-glow"
                        : "text-muted-foreground/40 hover:text-foreground/70 hover:bg-white/5 border-transparent hover:border-white/8"
                    )}>
                    <Eye size={11} />
                    <span className="hidden sm:inline">Data</span>
                    <ChevronDown size={10} className={cn("transition-transform", activeTable === t.name && activePanel === "preview" && "rotate-180")} />
                  </button>

                  {/* Delete */}
                  <button
                    onClick={() => setDeleteTarget(t.name)}
                    title="Delete table"
                    className="p-1.5 rounded-lg text-muted-foreground/30 hover:text-destructive hover:bg-destructive/10 transition-all border border-transparent hover:border-destructive/15">
                    <Trash2 size={12} />
                  </button>
                </div>
              </div>

              {/* Data preview accordion */}
              {activeTable === t.name && activePanel === "preview" && (
                <div className="border-t border-border-m px-4 py-3">
                  {previewLoading ? (
                    <div className="flex items-center justify-center py-6">
                      <Loader2 size={16} className="animate-spin text-cyan-glow/40" />
                    </div>
                  ) : previewData ? (
                    <DataGrid {...previewData} maxRows={100} />
                  ) : null}
                </div>
              )}

              {/* Metadata panel */}
              {activeTable === t.name && activePanel === "metadata" && (
                <MetadataPanel
                  tableName={t.name}
                  namespace={effectiveNs}
                  onClose={() => { setActiveTable(null); setActivePanel(null); }}
                />
              )}

              {/* SQL panel */}
              {activeTable === t.name && activePanel === "sql" && (
                <div className="border-t border-border-m px-4 py-3">
                  <div className="flex flex-col gap-2">
                    <p className="text-[10px] font-mono text-muted-foreground/45">
                      Read-only SQL. Use <span className="text-cyan-glow/65">__table__</span> placeholder for the active table.
                    </p>
                    <textarea
                      value={sqlText}
                      onChange={(e) => setSqlText(e.target.value)}
                      rows={4}
                      className="w-full rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2 text-[11px] font-mono text-foreground/85 focus:outline-none focus:border-cyan-glow/30"
                    />
                    <div className="flex justify-end">
                      <button
                        onClick={runSql}
                        disabled={sqlLoading}
                        className="inline-flex items-center gap-2 rounded-lg border border-emerald/25 bg-emerald/15 px-3 py-1.5 text-[11px] font-mono text-emerald hover:bg-emerald/20 disabled:opacity-60"
                      >
                        {sqlLoading ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
                        Run Query
                      </button>
                    </div>
                    {sqlLoading && (
                      <div className="flex items-center justify-center py-4">
                        <Loader2 size={15} className="animate-spin text-emerald/70" />
                      </div>
                    )}
                    {sqlData && !sqlLoading && (
                      <DataGrid {...sqlData} maxRows={300} />
                    )}
                  </div>
                </div>
              )}
            </GlassPanel>
          ))}
        </div>
      )}

      {/* Delete confirm dialog */}
      {deleteTarget && (
        <DeleteConfirmDialog
          tableName={deleteTarget}
          onConfirm={(purge) => handleDelete(deleteTarget, purge)}
          onCancel={() => setDeleteTarget(null)}
          isDeleting={isDeleting}
        />
      )}
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

type Tab = "databases" | "files" | "bronze" | "silver" | "gold";

export function Sources() {
  const [tab, setTab]               = useState<Tab>("databases");
  const [showDBForm, setShowDBForm]   = useState(false);
  const [showFileForm, setShowFileForm] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["sources"],
    queryFn:  () => sourcesApi.list().then((r) => r.data as { sources: SourceConnection[] }),
    staleTime: 30_000,
  });

  // Also fetch bronze tables to show ingested-but-unregistered files
  const { data: bronzeData } = useQuery({
    queryKey:       ["bronze-tables-viewer", "bronze"],
    queryFn:        () => sourcesApi.bronzeTables("bronze").then((r) => r.data as { tables: BronzeTable[] }),
    staleTime:      0,
    refetchOnMount: "always",
  });
  const { data: silverData } = useQuery({
    queryKey:       ["bronze-tables-viewer", "silver"],
    queryFn:        () => sourcesApi.bronzeTables("silver").then((r) => r.data as { tables: BronzeTable[] }),
    staleTime:      0,
    refetchOnMount: "always",
  });
  const { data: goldData } = useQuery({
    queryKey:       ["bronze-tables-viewer", "gold"],
    queryFn:        () => sourcesApi.bronzeTables("gold").then((r) => r.data as { tables: BronzeTable[] }),
    staleTime:      0,
    refetchOnMount: "always",
  });

  const allSources  = data?.sources ?? [];
  const dbSources   = allSources.filter((s) => !isFileSource(s));
  const fileSources = allSources.filter((s) => isFileSource(s));

  // Bronze tables that came from file ingestion (have _source_file column)
  // and are NOT already registered as a source connection
  const registeredFilePaths = new Set(allSources.map((s) => s.name));
  const bronzeFileTables = (bronzeData?.tables ?? []).filter(
    (t) => t.columns.some((c) => c.name === "_source_file") &&
           !registeredFilePaths.has(t.name)
  );

  const totalFiles = fileSources.length + bronzeFileTables.length;
  const silverCount = (silverData?.tables ?? []).length;
  const goldCount = (goldData?.tables ?? []).length;

  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: "databases", label: "Databases",    count: dbSources.length || undefined },
    { id: "files",     label: "File Sources", count: totalFiles       || undefined },
    { id: "bronze",    label: "Layer Viewer" },
    { id: "silver",    label: "Silver Layer", count: silverCount || undefined },
    { id: "gold",      label: "Gold Layer",   count: goldCount   || undefined },
  ];

  const headerAction =
    tab === "databases" ? (
      <button onClick={() => setShowDBForm((v) => !v)}
        className={cn("flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-mono transition-all border",
          showDBForm
            ? "bg-white/5 border-border-h text-foreground/70"
            : "bg-cyan-glow/15 border-cyan-glow/25 text-cyan-glow hover:bg-cyan-glow/25")}>
        <Plus size={14} />
        {showDBForm ? "Cancel" : "Add Database"}
      </button>
    ) : tab === "files" ? (
      <button onClick={() => setShowFileForm((v) => !v)}
        className={cn("flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-mono transition-all border",
          showFileForm
            ? "bg-white/5 border-border-h text-foreground/70"
            : "bg-warm/15 border-warm/25 text-warm hover:bg-warm/25")}>
        <Upload size={14} />
        {showFileForm ? "Cancel" : "Upload File"}
      </button>
    ) : null;

  return (
    <div className="flex flex-col gap-6 p-6 max-w-5xl mx-auto">
      <MissionHeader
        title="Sources & Lakehouse"
        subtitle="Manage source connections and browse Bronze/Silver/Gold Iceberg tables."
        subtitleClassName="text-cyan-glow/80"
        lastFlowAccent
        icon={<Database size={18} className="text-cyan-glow" />}
        accent="cyan"
        stats={[
          { label: "Databases", value: String(dbSources.length) },
          { label: "Files", value: String(totalFiles) },
          { label: "Silver", value: String(silverCount) },
          { label: "Gold", value: String(goldCount) },
        ]}
        chips={[`Active tab: ${tab}`]}
        flow={{
          from: <span className="text-xs font-mono text-foreground/80">Source Connections</span>,
          middle: <span className="text-xs font-mono text-foreground/80">Bronze Layer</span>,
          to: <span className="text-xs font-mono text-foreground/80">Gold Layer</span>,
        }}
        right={headerAction}
      />

      <TabStrip
        items={tabs}
        active={tab}
        onChange={(id) => setTab(id)}
        getItemClassName={(item, isActive) => {
          if (isActive) return "";
          if (item.id === "databases" || item.id === "bronze") return "text-cyan-glow hover:text-cyan-glow hover:bg-cyan-glow/10";
          return "text-white hover:text-white hover:bg-white/5";
        }}
        getBadgeClassName={(item, isActive) => {
          if (isActive) return "";
          if (item.id === "databases" || item.id === "bronze") return "bg-cyan-glow/15 text-cyan-glow";
          return "bg-white/8 text-white";
        }}
      />

      {/* ── DATABASES TAB ── */}
      {tab === "databases" && (
        <>
          {showDBForm && <AddDBSourceForm onSuccess={() => setShowDBForm(false)} />}
          {isLoading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 size={20} className="animate-spin text-cyan-glow/40" />
            </div>
          ) : dbSources.length === 0 ? (
            <GlassPanel className="flex flex-col items-center py-16 gap-3">
              <Database size={32} className="text-muted-foreground/20" />
              <p className="text-sm font-mono text-muted-foreground/40">No database sources configured</p>
              <button onClick={() => setShowDBForm(true)} className="text-xs font-mono text-cyan-glow/70 hover:text-cyan-glow underline-offset-4 hover:underline">
                Add your first database →
              </button>
            </GlassPanel>
          ) : (
            <div className="flex flex-col gap-3">
              {dbSources.map((s) => <SourceCard key={s.id} source={s} />)}
            </div>
          )}
        </>
      )}

      {/* ── FILES TAB ── */}
      {tab === "files" && (
        <>
          {showFileForm && <FileSourceUpload onSuccess={() => setShowFileForm(false)} />}
          {isLoading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 size={20} className="animate-spin text-cyan-glow/40" />
            </div>
          ) : totalFiles === 0 ? (
            <GlassPanel className="flex flex-col items-center py-16 gap-3">
              <Upload size={32} className="text-muted-foreground/20" />
              <p className="text-sm font-mono text-muted-foreground/40">No file sources yet</p>
              <button onClick={() => setShowFileForm(true)} className="text-xs font-mono text-warm/70 hover:text-warm underline-offset-4 hover:underline">
                Upload your first file →
              </button>
            </GlassPanel>
          ) : (
            <div className="flex flex-col gap-3">
              {fileSources.map((s) => <SourceCard key={s.id} source={s} />)}
              {bronzeFileTables.map((t) => (
                <GlassPanel key={t.name} className="flex items-center gap-3 py-3 px-4">
                  <div className="w-9 h-9 rounded-lg border bg-warm/10 border-warm/15 flex items-center justify-center flex-shrink-0">
                    <FileText size={15} className="text-warm/80" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-mono font-semibold text-foreground/80 truncate">{t.name}</p>
                    <p className="text-xs font-mono text-muted-foreground/40">
                      {t.row_count.toLocaleString()} rows · bronze.{t.name}
                    </p>
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded border border-[#cd7f32]/25 text-[#cd7f32]/70 bg-[#cd7f32]/10">
                    ingested
                  </span>
                </GlassPanel>
              ))}
            </div>
          )}
        </>
      )}

      {/* ── BRONZE TAB (now "Layer Viewer") ── */}
      {tab === "bronze" && <BronzeViewer defaultNamespace="bronze" />}
      {tab === "silver" && <BronzeViewer defaultNamespace="silver" />}
      {tab === "gold" && <BronzeViewer defaultNamespace="gold" />}
    </div>
  );
}
