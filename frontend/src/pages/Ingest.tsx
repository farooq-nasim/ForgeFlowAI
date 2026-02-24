import { useState, useRef, useCallback, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  Download, Play, RotateCcw, Settings2, Database, Table2,
  Cpu, Loader2, Upload, FileText, Image, FileJson,
  FileSpreadsheet, File, X, CheckCircle2, AlertCircle,
  Layers, RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import { sourcesApi, healthApi, ingestApi } from "@/lib/api";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MissionHeader } from "@/components/meridian/MissionHeader";
import { AgentStatusCard } from "@/components/meridian/AgentStatusCard";
import { MedallionBadge } from "@/components/meridian/MedallionBadge";
import { ActivityRail } from "@/components/meridian/ActivityRail";
import { TabStrip } from "@/components/meridian/TabStrip";
import { useAgentRun } from "@/hooks/useAgentRun";
import { useAppStore } from "@/store/useAppStore";
import { cn } from "@/lib/utils";
import type { SourceConnection } from "@/types";

// ── Helpers ───────────────────────────────────────────────────────────────────

const FILE_TYPES = new Set(["csv","parquet","json","jsonl","avro","excel","text","image","tsv","pq","ndjson"]);
function isFileSource(s: SourceConnection) { return FILE_TYPES.has(s.source_type); }

function SourceIcon({ source, size = 14 }: { source: SourceConnection; size?: number }) {
  if (!isFileSource(source)) return <Database size={size} className="text-cyan-glow/70 flex-shrink-0" />;
  const t = source.source_type;
  if (t === "image")                return <Image size={size} className="text-purple-400 flex-shrink-0" />;
  if (t === "json" || t === "jsonl") return <FileJson size={size} className="text-warm flex-shrink-0" />;
  if (t === "excel")                return <FileSpreadsheet size={size} className="text-emerald flex-shrink-0" />;
  if (t === "parquet" || t === "avro") return <Layers size={size} className="text-gold flex-shrink-0" />;
  return <FileText size={size} className="text-cyan-glow/70 flex-shrink-0" />;
}

function FileIcon({ name, className }: { name: string; className?: string }) {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  if (["png","jpg","jpeg","gif","tiff","bmp","webp"].includes(ext))
    return <Image size={14} className={cn("text-purple", className)} />;
  if (["json","jsonl","ndjson"].includes(ext))
    return <FileJson size={14} className={cn("text-yellow-400", className)} />;
  if (["csv","tsv","xlsx","xls"].includes(ext))
    return <FileSpreadsheet size={14} className={cn("text-emerald", className)} />;
  if (["parquet","pq","avro"].includes(ext))
    return <FileText size={14} className={cn("text-cyan-glow", className)} />;
  if (ext === "txt")
    return <FileText size={14} className={cn("text-muted-foreground/60", className)} />;
  return <File size={14} className={cn("text-muted-foreground/40", className)} />;
}

function formatBytes(b: number) {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${(b / 1024 / 1024).toFixed(1)} MB`;
}

const ACCEPT = [
  ".csv",".tsv",".parquet",".pq",".avro",
  ".json",".jsonl",".ndjson",
  ".xlsx",".xls",
  ".txt",
  ".png",".jpg",".jpeg",".tiff",".tif",".bmp",".gif",".webp",
].join(",");

const NAMESPACE_PRESETS = ["bronze", "silver", "gold", "bronze_staging"];

// ── Namespace Selector ────────────────────────────────────────────────────────

function NamespaceSelector({ value, onChange, label = "TARGET NAMESPACE" }: {
  value: string; onChange: (v: string) => void; label?: string;
}) {
  const [custom, setCustom] = useState(!NAMESPACE_PRESETS.includes(value));

  return (
    <div>
      <label className="text-xs font-mono text-muted-foreground/60 tracking-wider mb-2 block">{label}</label>
      {/* Preset pills */}
      <div className="flex gap-1 flex-wrap mb-2">
        {NAMESPACE_PRESETS.map((ns) => (
          <button key={ns} type="button"
            onClick={() => { onChange(ns); setCustom(false); }}
            className={cn(
              "px-2.5 py-1 rounded-md text-xs font-mono tracking-wide transition-all border",
              value === ns && !custom
                ? ns === "bronze"  ? "bg-[#cd7f32]/15 border-[#cd7f32]/30 text-[#cd7f32]"
                : ns === "silver"  ? "bg-[#c0c0dc]/15 border-[#c0c0dc]/30 text-[#c0c0dc]"
                : ns === "gold"    ? "bg-gold/15 border-gold/30 text-gold"
                : "bg-cyan-glow/15 border-cyan-glow/25 text-cyan-glow"
                : "text-muted-foreground/40 hover:text-foreground/60 border-white/8 hover:border-white/15"
            )}>
            {ns}
          </button>
        ))}
        <button type="button"
          onClick={() => setCustom(true)}
          className={cn(
            "px-2.5 py-1 rounded-md text-xs font-mono tracking-wide transition-all border",
            custom
              ? "bg-cyan-glow/15 border-cyan-glow/25 text-cyan-glow"
              : "text-muted-foreground/30 hover:text-foreground/50 border-white/5 hover:border-white/12"
          )}>
          custom…
        </button>
      </div>
      {/* Custom text input */}
      {custom && (
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="my_namespace"
          autoFocus
          className="w-full bg-white/5 border border-cyan-glow/25 rounded-lg px-3 py-2 text-sm font-mono text-foreground/90 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/50 transition-all"
        />
      )}
    </div>
  );
}

// ── DB Ingest Tab ─────────────────────────────────────────────────────────────

function DBIngestTab({
  isRunning, events, progress, lastEvent, resumed,
  cancel, reset, runIngest,
}: ReturnType<typeof useAgentRun>) {
  const selectedModel    = useAppStore((s) => s.selectedModel);
  const setSelectedModel = useAppStore((s) => s.setSelectedModel);
  const recentRun        = useAppStore((s) => s.recentRuns.find((r) => r.agent_type === "ingest") ?? null);

  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedSourceId, setSelectedSourceId] = useState(searchParams.get("source") ?? "");
  const [selectedTables, setSelectedTables]     = useState<string[]>([]);
  const [targetNamespace, setTargetNamespace]   = useState("bronze");
  const [incremental, setIncremental]           = useState(false);
  const [showAdvanced, setShowAdvanced]         = useState(false);
  const sourceSelectRef = useRef<HTMLSelectElement | null>(null);

  const { data: sourcesData, isLoading: srcLoading, refetch: refetchSources } = useQuery({
    queryKey: ["sources"],
    queryFn:  () => sourcesApi.list().then((r) => r.data as { sources: SourceConnection[] }),
    staleTime: 30_000,      // cache 30s — prevents blank allSources flash on navigation
    refetchOnMount: true,
  });
  const { data: modelsData } = useQuery({
    queryKey: ["ollama-models"],
    queryFn:  () => healthApi.ollamaModels().then((r) => r.data as { models: string[] }),
    staleTime: 60_000,
  });

  const allSources     = sourcesData?.sources ?? [];
  const models         = modelsData?.models ?? [selectedModel];
  const selectedSource = allSources.find((s) => s.id === selectedSourceId);
  // isFileSrc: true even while sources are loading if we already know the type from cache
  const isFileSrc      = !!selectedSource && isFileSource(selectedSource);

  const { data: tablesData, isLoading: tblLoading } = useQuery({
    queryKey: ["source-tables", selectedSourceId],
    queryFn:  () => sourcesApi.tables(selectedSourceId).then((r) => {
      const raw = (r.data as { tables: unknown[] }).tables ?? [];
      return raw.map((t) => typeof t === "string" ? t : (t as { full_name: string }).full_name);
    }),
    // Don't fetch tables for file sources — they go straight to ingest
    enabled: !!selectedSourceId && !isFileSrc,
    staleTime: 60_000,
  });

  const tables         = isFileSrc ? [] : (tablesData ?? []);
  const canResume      = resumed && !isRunning && events.length > 0;
  const statusRef      = useRef<HTMLDivElement | null>(null);

  // Group sources for the dropdown
  const dbSources   = allSources.filter((s) => !isFileSource(s));
  const fileSources = allSources.filter((s) => isFileSource(s));

  const setSelectedSource = useCallback((nextId: string) => {
    setSelectedSourceId(nextId);
    setSelectedTables([]);
    const next = new URLSearchParams(searchParams);
    if (nextId) {
      next.set("source", nextId);
      const nextSource = allSources.find((s) => s.id === nextId);
      if (nextSource?.name) next.set("source_name", nextSource.name);
    } else {
      next.delete("source");
      next.delete("source_name");
    }
    setSearchParams(next, { replace: true });
  }, [allSources, searchParams, setSearchParams]);

  const handleRun = async () => {
    const selectedIdAtRun = sourceSelectRef.current?.value || selectedSourceId;
    const selectedAtRun = allSources.find((s) => s.id === selectedIdAtRun);
    if (!selectedIdAtRun) { toast.error("Select a data source first"); return; }
    if (!selectedAtRun) {
      toast.error(srcLoading ? "Still loading sources, please wait…" : "Source not found — try refreshing");
      return;
    }
    toast.info(`Starting ingest for ${selectedAtRun.name} (${selectedIdAtRun})`);
    await runIngest({
      source_id:        selectedIdAtRun,
      source_name:      selectedAtRun.name,
      tables:           selectedTables.length > 0 ? selectedTables : undefined,
      target_namespace: targetNamespace,
      model:            selectedModel,
      incremental,
    });
  };

  const inputCls = "w-full bg-white/5 border border-border-m rounded-lg px-3 py-2 text-sm font-mono text-foreground/90 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/40 transition-all";

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      {/* Config panel */}
      <div className="lg:col-span-2 flex flex-col gap-4">
        <GlassPanel accent="cyan" className="flex flex-col gap-5">
          {/* Source selector */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-mono text-muted-foreground/60 tracking-wider">DATA SOURCE</label>
              <button onClick={() => refetchSources()} title="Refresh sources"
                className="text-muted-foreground/30 hover:text-cyan-glow/70 transition-colors">
                <RotateCcw size={11} className={srcLoading ? "animate-spin" : ""} />
              </button>
            </div>
            {srcLoading ? (
              <div className="flex items-center gap-2 h-9">
                <Loader2 size={12} className="animate-spin text-cyan-glow/40" />
                <span className="text-sm font-mono text-muted-foreground/40">Loading sources…</span>
              </div>
            ) : allSources.length === 0 ? (
              <div className="flex items-center gap-2 px-3 py-2.5 rounded-lg bg-white/3 border border-white/8">
                <AlertCircle size={13} className="text-muted-foreground/30" />
                <span className="text-sm font-mono text-muted-foreground/40">No sources configured — add one in Sources</span>
              </div>
            ) : (
              <select value={selectedSourceId}
                ref={sourceSelectRef}
                onChange={(e) => setSelectedSource(e.target.value)}
                className={cn(inputCls, "cursor-pointer")}>
                <option value="" className="bg-void">Select a source…</option>
                {dbSources.length > 0 && (
                  <optgroup label="── Databases" className="bg-void text-muted-foreground/50">
                    {dbSources.map((s) => (
                      <option key={s.id} value={s.id} className="bg-void">{s.name} ({s.source_type})</option>
                    ))}
                  </optgroup>
                )}
                {fileSources.length > 0 && (
                  <optgroup label="── File Sources" className="bg-void text-muted-foreground/50">
                    {fileSources.map((s) => (
                      <option key={s.id} value={s.id} className="bg-void">{s.name} ({s.source_type})</option>
                    ))}
                  </optgroup>
                )}
              </select>
            )}
            {/* Selected source badge */}
            {selectedSource && (
              <div className="flex items-center gap-2 mt-2 px-2.5 py-1.5 rounded-lg bg-white/3 border border-white/6">
                <SourceIcon source={selectedSource} size={12} />
                <span className="text-xs font-mono text-foreground/70 truncate">{selectedSource.name}</span>
                <span className="text-xs font-mono text-muted-foreground/35">{selectedSource.id}</span>
                <span className="text-xs font-mono text-muted-foreground/30 uppercase ml-auto">{selectedSource.source_type}</span>
              </div>
            )}
          </div>

          {/* Table selector — shown only for DB sources */}
          {selectedSourceId && !isFileSrc && tables.length > 0 && (
            <div>
              <label className="text-xs font-mono text-muted-foreground/60 tracking-wider mb-2 block">
                TABLES <span className="text-muted-foreground/30 normal-case">(leave empty to ingest all)</span>
              </label>
              {tblLoading ? (
                <div className="flex items-center gap-2 h-8">
                  <Loader2 size={12} className="animate-spin text-cyan-glow/40" />
                  <span className="text-sm font-mono text-muted-foreground/40">Loading…</span>
                </div>
              ) : tables.length === 0 ? (
                <div className="text-sm font-mono text-muted-foreground/40">No tables found</div>
              ) : (
                <>
                  <div className="flex flex-col gap-1 max-h-52 overflow-y-auto pr-1">
                    {tables.map((t) => (
                      <label key={t} className={cn(
                        "flex items-center gap-2.5 px-2.5 py-2 rounded-lg cursor-pointer transition-all border",
                        selectedTables.includes(t)
                          ? "bg-cyan-glow/10 border-cyan-glow/25 text-cyan-glow"
                          : "bg-white/3 border-transparent hover:border-white/8 text-foreground/70"
                      )}>
                        <input type="checkbox" checked={selectedTables.includes(t)}
                          onChange={() => setSelectedTables((p) => p.includes(t) ? p.filter((x) => x !== t) : [...p, t])}
                          className="accent-cyan-500 w-3.5 h-3.5 flex-shrink-0" />
                        <Table2 size={12} className="flex-shrink-0 opacity-60" />
                        <span className="text-sm font-mono truncate">{t}</span>
                      </label>
                    ))}
                  </div>
                  <div className="flex gap-3 mt-1.5">
                    <button onClick={() => setSelectedTables(tables)}
                      className="text-xs font-mono text-cyan-glow/60 hover:text-cyan-glow transition-colors">Select all</button>
                    <span className="text-muted-foreground/20">·</span>
                    <button onClick={() => setSelectedTables([])}
                      className="text-xs font-mono text-muted-foreground/40 hover:text-foreground/60 transition-colors">Clear</button>
                    {selectedTables.length > 0 && (
                      <span className="text-xs font-mono text-cyan-glow/50 ml-auto">{selectedTables.length} selected</span>
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          {/* Target namespace — ALWAYS visible */}
          <NamespaceSelector value={targetNamespace} onChange={setTargetNamespace} />
        </GlassPanel>

        {/* Advanced options (model + incremental) */}
        <GlassPanel className="flex flex-col gap-3">
          <button onClick={() => setShowAdvanced((v) => !v)}
            className="flex items-center gap-2 text-sm font-mono text-muted-foreground/60 hover:text-foreground/70 transition-colors">
            <Settings2 size={13} />
            <span>Advanced options</span>
          </button>
          {showAdvanced && (
            <div className="flex flex-col gap-4 pt-3 border-t border-border-m">
              <div>
                <label className="text-xs font-mono text-muted-foreground/60 tracking-wider mb-2 block">
                  <Cpu size={10} className="inline mr-1.5 opacity-60" />LLM MODEL
                </label>
                <select value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)}
                  className={cn(inputCls, "cursor-pointer")}>
                  {models.map((m) => <option key={m} value={m} className="bg-void">{m}</option>)}
                </select>
              </div>
              <ToggleRow label="Incremental load"
                hint="Only ingest rows newer than the last run's watermark timestamp"
                val={incremental} set={setIncremental} />
            </div>
          )}
        </GlassPanel>

        <RunButton isRunning={isRunning} disabled={!selectedSourceId || srcLoading}
          events={events}
          canResume={canResume}
          onResume={() => statusRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
          onRun={handleRun}
          onReset={() => { cancel(); reset(); }}
        />
        <StatusBanner lastEvent={lastEvent} isRunning={isRunning} />
      </div>

      {/* Stream panel */}
      <div ref={statusRef} className="lg:col-span-3">
        <AgentStatusCard agentType="ingest" isRunning={isRunning} events={events}
          progress={progress} lastRun={recentRun} onCancel={cancel} onClear={() => { cancel(); reset(); }} />
        <ResultCard events={events} />
        <ActivityRail title="Ingest Activity" maxItems={8} />
      </div>
    </div>
  );
}

// ── File Upload Tab ───────────────────────────────────────────────────────────

interface StagedFile { name: string; size: number; format: string; }

function FileIngestTab({
  isRunning, events, progress, lastEvent, resumed,
  cancel, reset, runFileIngest,
}: ReturnType<typeof useAgentRun>) {
  const selectedModel    = useAppStore((s) => s.selectedModel);
  const setSelectedModel = useAppStore((s) => s.setSelectedModel);
  const recentRun        = useAppStore((s) => s.recentRuns.find((r) => r.agent_type === "ingest") ?? null);

  const [dragOver, setDragOver]         = useState(false);
  const [uploading, setUploading]       = useState(false);
  const [sessionId, setSessionId]       = useState<string | null>(null);
  const [stagedFiles, setStagedFiles]   = useState<StagedFile[]>([]);
  const [sourceName, setSourceName]     = useState("file_upload");
  const [targetNamespace, setTargetNamespace] = useState("bronze");
  const [extractWithLlm, setExtractWithLlm]   = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const canResume = resumed && !isRunning && events.length > 0;
  const statusRef = useRef<HTMLDivElement | null>(null);

  const inputCls = "w-full bg-white/5 border border-border-m rounded-lg px-3 py-2 text-sm font-mono text-foreground/90 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/40 transition-all";

  const uploadFiles = useCallback(async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      const fd = new FormData();
      Array.from(fileList).forEach((f) => fd.append("files", f));
      const res = await ingestApi.uploadFiles(fd);
      const data = res.data as { session_id: string; files: StagedFile[]; errors?: string[] };
      setSessionId(data.session_id);
      setStagedFiles(data.files);
      if (data.errors?.length) toast.warning(`${data.errors.length} file(s) skipped`, { description: data.errors[0] });
      toast.success(`${data.files.length} file(s) staged`, { description: "Ready to ingest" });
    } catch (e: unknown) {
      toast.error("Upload failed", { description: String(e) });
    } finally {
      setUploading(false);
    }
  }, []);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault(); setDragOver(false);
    uploadFiles(e.dataTransfer.files);
  };

  const handleRun = async () => {
    if (!sessionId) { toast.error("Upload files first"); return; }
    await runFileIngest({
      session_id:       sessionId,
      source_name:      sourceName,
      target_namespace: targetNamespace,
      extract_with_llm: extractWithLlm,
      model:            selectedModel,
    });
  };

  const clearFiles = () => { setSessionId(null); setStagedFiles([]); reset(); };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      {/* Left config */}
      <div className="lg:col-span-2 flex flex-col gap-4">
        {/* Drop zone */}
        <div
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={cn(
            "relative flex flex-col items-center justify-center gap-3 p-8 rounded-xl cursor-pointer border-2 border-dashed transition-all",
            dragOver
              ? "border-cyan-glow/60 bg-cyan-glow/8 scale-[1.01]"
              : stagedFiles.length > 0
              ? "border-emerald/40 bg-emerald/5"
              : "border-border-m hover:border-cyan-glow/30 hover:bg-white/3"
          )}
        >
          <input ref={fileInputRef} type="file" multiple accept={ACCEPT}
            className="hidden" onChange={(e) => uploadFiles(e.target.files)} />

          {uploading ? (
            <>
              <Loader2 size={26} className="animate-spin text-cyan-glow" />
              <span className="text-sm font-mono text-cyan-glow/70">Uploading…</span>
            </>
          ) : stagedFiles.length > 0 ? (
            <>
              <CheckCircle2 size={26} className="text-emerald" />
              <span className="text-base font-mono text-emerald font-semibold">{stagedFiles.length} file(s) ready</span>
              <span className="text-xs font-mono text-muted-foreground/50">Click to add more · drag new files here</span>
            </>
          ) : (
            <>
              <Upload size={26} className="text-muted-foreground/30" />
              <span className="text-base font-mono text-foreground/60">Drop files or click to browse</span>
              <div className="flex flex-wrap gap-1.5 justify-center max-w-xs">
                {["CSV","Parquet","JSON","Avro","Excel","Images","TXT"].map((f) => (
                  <span key={f} className="text-xs font-mono px-2 py-0.5 rounded bg-white/5 border border-white/8 text-muted-foreground/50">{f}</span>
                ))}
              </div>
            </>
          )}
        </div>

        {/* Staged file list */}
        {stagedFiles.length > 0 && (
          <GlassPanel className="flex flex-col gap-2 py-3">
            <div className="flex items-center justify-between mb-1">
              <span className="text-xs font-mono text-muted-foreground/60 tracking-widest">STAGED FILES</span>
              <button onClick={clearFiles} className="text-xs font-mono text-muted-foreground/40 hover:text-destructive flex items-center gap-1.5 transition-colors">
                <X size={11} /> Clear all
              </button>
            </div>
            {stagedFiles.map((f) => (
              <div key={f.name} className="flex items-center gap-2.5 px-2.5 py-2 rounded-lg bg-white/3 border border-white/5">
                <FileIcon name={f.name} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-mono text-foreground/80 truncate">{f.name}</div>
                  <div className="text-xs font-mono text-muted-foreground/40">{f.format} · {formatBytes(f.size)}</div>
                </div>
              </div>
            ))}
          </GlassPanel>
        )}

        {/* Namespace — always visible */}
        <GlassPanel className="flex flex-col gap-4">
          <NamespaceSelector value={targetNamespace} onChange={setTargetNamespace} />

          {/* Advanced options */}
          <button onClick={() => setShowAdvanced((v) => !v)}
            className="flex items-center gap-2 text-sm font-mono text-muted-foreground/50 hover:text-foreground/70 transition-colors border-t border-border-m pt-3 -mb-1">
            <Settings2 size={13} />
            <span>Advanced options</span>
          </button>
          {showAdvanced && (
            <div className="flex flex-col gap-4">
              <div>
                <label className="text-xs font-mono text-muted-foreground/60 tracking-wider mb-2 block">SOURCE NAME</label>
                <input value={sourceName} onChange={(e) => setSourceName(e.target.value)} className={inputCls} placeholder="file_upload" />
              </div>
              <div>
                <label className="text-xs font-mono text-muted-foreground/60 tracking-wider mb-2 block">
                  <Cpu size={10} className="inline mr-1.5 opacity-60" />LLM MODEL
                </label>
                <input value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)} className={inputCls} />
              </div>
              <ToggleRow label="LLM extraction for text/images"
                hint="Use LLM to extract structured fields from clinical notes and scanned documents"
                val={extractWithLlm} set={setExtractWithLlm} />
            </div>
          )}
        </GlassPanel>

        <RunButton isRunning={isRunning} disabled={!sessionId}
          events={events}
          canResume={canResume}
          onResume={() => statusRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
          onRun={handleRun}
          onReset={() => { cancel(); clearFiles(); }}
        />
        <StatusBanner lastEvent={lastEvent} isRunning={isRunning} />
      </div>

      {/* Stream panel */}
      <div ref={statusRef} className="lg:col-span-3">
        <AgentStatusCard agentType="ingest" isRunning={isRunning} events={events}
          progress={progress} lastRun={recentRun} onCancel={cancel} onClear={() => { cancel(); reset(); }} />
        <ResultCard events={events} />
        <ActivityRail title="Ingest Activity" maxItems={8} />
      </div>
    </div>
  );
}

// ── Shared sub-components ─────────────────────────────────────────────────────

function ToggleRow({ label, hint, val, set }: { label: string; hint?: string; val: boolean; set: (v: boolean) => void }) {
  return (
    <label className="flex items-start gap-3 cursor-pointer group">
      <div onClick={() => set(!val)}
        className={cn("w-9 h-5 rounded-full border flex-shrink-0 mt-0.5 transition-all relative cursor-pointer",
          val ? "bg-cyan-glow/30 border-cyan-glow/50" : "bg-white/5 border-white/15")}>
        <span className={cn("absolute top-0.5 w-4 h-4 rounded-full transition-all",
          val ? "left-4 bg-cyan-glow" : "left-0.5 bg-muted-foreground/40")} />
      </div>
      <div>
        <span className="text-sm font-mono text-muted-foreground/70 group-hover:text-foreground/70 transition-colors">{label}</span>
        {hint && <div className="text-xs font-mono text-muted-foreground/40 mt-0.5 leading-snug">{hint}</div>}
      </div>
    </label>
  );
}

function RunButton({ isRunning, disabled, events, canResume, onResume, onRun, onReset }: {
  isRunning: boolean; disabled: boolean;
  events: ReturnType<typeof useAgentRun>["events"];
  canResume?: boolean;
  onResume?: () => void;
  onRun: () => void; onReset: () => void;
}) {
  return (
    <div className="flex gap-2">
      <button onClick={onRun} disabled={isRunning || disabled}
        className={cn(
          "flex-1 flex items-center justify-center gap-2 py-3 rounded-lg text-sm font-mono font-semibold tracking-wide transition-all border disabled:opacity-40 disabled:cursor-not-allowed",
          isRunning
            ? "bg-cyan-glow/10 border-cyan-glow/30 text-cyan-glow"
            : "bg-cyan-glow/15 border-cyan-glow/25 text-cyan-glow hover:bg-cyan-glow/30"
        )}>
        {isRunning
          ? <><Loader2 size={15} className="animate-spin" /> Running…</>
          : <><Play size={15} /> Run Ingest Agent</>}
      </button>
      {(isRunning || events.length > 0) && (
        <button onClick={onReset}
          className="px-3.5 py-3 rounded-lg border border-border-m text-muted-foreground/60 hover:text-foreground/70 hover:border-border-h transition-all"
          title="Cancel / Reset">
          <RotateCcw size={15} />
        </button>
      )}
      {!isRunning && !!canResume && !!onResume && (
        <button
          onClick={onResume}
          className="px-3.5 py-3 rounded-lg border border-cyan-glow/25 bg-cyan-glow/10 text-cyan-glow hover:bg-cyan-glow/20 transition-all text-xs font-mono"
        >
          Resume Last Session
        </button>
      )}
    </div>
  );
}

function StatusBanner({ lastEvent, isRunning }: {
  lastEvent: ReturnType<typeof useAgentRun>["lastEvent"]; isRunning: boolean;
}) {
  if (!lastEvent || isRunning) return null;
  return (
    <div className={cn("px-3.5 py-2.5 rounded-lg text-sm font-mono border",
      lastEvent.event === "done"  ? "bg-emerald/10 border-emerald/20 text-emerald"
      : lastEvent.event === "error" ? "bg-destructive/10 border-destructive/20 text-destructive"
      : "bg-white/4 border-border-m text-muted-foreground/70")}>
      {lastEvent.event === "done"  && "✓ Ingest completed successfully"}
      {lastEvent.event === "error" && `✗ ${lastEvent.msg}`}
    </div>
  );
}

function ResultCard({ events }: { events: ReturnType<typeof useAgentRun>["events"] }) {
  const doneEvt = [...events].reverse().find((e) => e.event === "done");
  if (!doneEvt) return null;
  const result = doneEvt.result ?? {};
  return (
    <GlassPanel className="mt-4 flex flex-col gap-3">
      <div className="text-sm font-mono text-emerald/80 tracking-widest">✓ INGEST COMPLETE</div>
      <div className="grid grid-cols-3 gap-3">
        {[
          { label: "Items",    val: result.table_count    ?? "—" },
          { label: "Rows",     val: result.total_rows     ?? "—" },
          { label: "Glossary", val: result.glossary_terms_generated ?? "—" },
        ].map(({ label, val }) => (
          <div key={label} className="flex flex-col gap-1 p-3 rounded-lg bg-white/3 border border-white/5">
            <span className="text-xs font-mono text-muted-foreground/50 tracking-widest uppercase">{label}</span>
            <span className="text-xl font-display font-bold text-foreground/90">{String(val)}</span>
          </div>
        ))}
      </div>
      {result.namespace != null && (
        <div className="flex items-center gap-2 text-sm font-mono text-muted-foreground/50">
          <span>Target:</span>
          <MedallionBadge layer="bronze" size="xs" />
          <span className="text-cyan-glow/60">{String(result.namespace)}</span>
        </div>
      )}
      {result.source != null && (
        <div className="flex items-center gap-2 text-sm font-mono text-muted-foreground/50">
          <span>Source:</span>
          <span className="text-foreground/70">{String(result.source)}</span>
          {result.source_id != null && (
            <span className="text-muted-foreground/35">({String(result.source_id)})</span>
          )}
        </div>
      )}
    </GlassPanel>
  );
}

// ── Bronze layer live view ─────────────────────────────────────────────────────

function BronzeTablesPanel() {
  const qc = useQueryClient();
  const { data, isFetching } = useQuery({
    queryKey:       ["bronze-tables-viewer", "bronze"],
    queryFn:        () => sourcesApi.bronzeTables("bronze").then((r) => r.data as { tables: { name: string; row_count: number }[]; total: number }),
    staleTime:      0,
    refetchOnMount: "always",
    refetchInterval: 5_000,
  });

  const tables = data?.tables ?? [];

  return (
    <GlassPanel className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-2 h-2 rounded-full bg-[#cd7f32]" />
          <span className="text-sm font-display font-bold text-foreground/80">Bronze Layer</span>
          {data && (
            <span className="text-[11px] font-mono text-muted-foreground/40">{data.total} table{data.total !== 1 ? "s" : ""}</span>
          )}
        </div>
        <button
          onClick={() => qc.invalidateQueries({ queryKey: ["bronze-tables-viewer"] })}
          className="flex items-center gap-1.5 px-2 py-1 rounded-md text-[11px] font-mono text-muted-foreground/40 hover:text-cyan-glow/70 hover:bg-white/5 transition-all"
        >
          <RefreshCw size={11} className={isFetching ? "animate-spin" : ""} />
          refresh
        </button>
      </div>

      {tables.length === 0 ? (
        <p className="text-xs font-mono text-muted-foreground/30 py-2">
          No bronze tables yet — run an ingest to populate the lakehouse
        </p>
      ) : (
        <div className="flex flex-col gap-1">
          {tables.map((t) => (
            <div key={t.name} className="flex items-center justify-between px-3 py-2 rounded-lg bg-white/3 border border-white/5">
              <div className="flex items-center gap-2">
                <Table2 size={12} className="text-[#cd7f32]/60 flex-shrink-0" />
                <span className="text-xs font-mono text-foreground/70">{t.name}</span>
              </div>
              <span className="text-[11px] font-mono text-muted-foreground/40">{t.row_count.toLocaleString()} rows</span>
            </div>
          ))}
        </div>
      )}
    </GlassPanel>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export function Ingest() {
  const [tab, setTab] = useState<"db" | "files">("db");
  const agentRun      = useAgentRun("ingest");

  const TAB_CONFIG = [
    { id: "db"    as const, label: "Source / Database", icon: Database,
      desc: "Connect to PostgreSQL, MySQL, SQLite or any registered source (including uploaded files) and ingest tables into the lakehouse" },
    { id: "files" as const, label: "Upload & Ingest",   icon: Upload,
      desc: "Directly upload CSV, Parquet, JSON, Avro, Excel, images, or plain text — stage and ingest in one step" },
  ];

  return (
    <div className="flex flex-col gap-6 p-6 max-w-5xl mx-auto">
      <MissionHeader
        title="Ingest Agent"
        subtitle="Autonomous ingestion from databases and files into Bronze with metadata and glossary generation."
        icon={<Download size={18} className="text-cyan-glow" />}
        accent="cyan"
        stats={[
          { label: "Mode", value: tab === "db" ? "Source" : "Upload" },
          { label: "Status", value: agentRun.isRunning ? "Running" : "Idle" },
          { label: "Events", value: String(agentRun.events.length) },
        ]}
        chips={[`Target layer: bronze`, `Tab: ${tab}`]}
        flow={{
          from: <span className="text-xs font-mono text-foreground/80">Source / File Input</span>,
          middle: <span className="text-xs font-mono text-foreground/80">Ingest Agent</span>,
          to: <span className="text-xs font-mono text-foreground/80">Bronze Lakehouse</span>,
        }}
      />

      {agentRun.resumed && (
        <GlassPanel className="py-2.5 px-3 text-xs font-mono text-cyan-glow/80 border border-cyan-glow/20">
          Resumed previous ingest run session.
        </GlassPanel>
      )}

      {/* Tabs */}
      <TabStrip
        items={TAB_CONFIG.map((t) => ({ id: t.id, label: t.label, icon: t.icon }))}
        active={tab}
        onChange={(id) => setTab(id)}
      />

      {/* Tab description */}
      <p className="text-sm font-mono text-muted-foreground/40 -mt-3">
        {TAB_CONFIG.find((t) => t.id === tab)?.desc}
      </p>

      {/* Tab content */}
      {tab === "db"
        ? <DBIngestTab    {...agentRun} />
        : <FileIngestTab  {...agentRun} />
      }

      {/* Bronze layer live view — always visible, auto-refreshes after ingest */}
      <BronzeTablesPanel />
    </div>
  );
}
