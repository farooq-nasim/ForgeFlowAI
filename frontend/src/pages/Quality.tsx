import { useMemo, useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  AlertTriangle,
  CheckCircle2,
  Database,
  FileText,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
  Table2,
  Wand2,
} from "lucide-react";
import { toast } from "sonner";

import { AgentStatusCard } from "@/components/meridian/AgentStatusCard";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MedallionBadge } from "@/components/meridian/MedallionBadge";
import { ActivityRail } from "@/components/meridian/ActivityRail";
import { useSSE } from "@/hooks/useSSE";
import { qualityApi, sourcesApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { SSEEvent } from "@/types";

interface BronzeTable {
  name: string;
  full_name: string;
  row_count: number;
}

interface TemplateMap {
  [name: string]: Record<string, unknown>;
}

interface PreviewResp {
  policy: Record<string, unknown>;
  issues: string[];
  explanation: string;
  template_name: string;
}

interface TablePreview {
  columns: { name: string; type: string }[];
  rows: Record<string, unknown>[];
  total: number;
}

interface SavedPolicy {
  id: number;
  policy_id: string;
  version: number;
  scope_type: string;
  scope_id: string;
  template_name: string;
  user_prompt?: string;
  policy: Record<string, unknown> | string;
  active: boolean;
  created_at: string;
}

export function Quality() {
  const qc = useQueryClient();
  const [selectedTables, setSelectedTables] = useState<string[]>([]);
  const [tableSearch, setTableSearch] = useState("");
  const [selectedSilverTable, setSelectedSilverTable] = useState<string | null>(null);

  const [templateName, setTemplateName] = useState("balanced");
  const [userPrompt, setUserPrompt] = useState("Apply balanced quality checks and explain the policy decisions.");
  const [dryRun, setDryRun] = useState(false);
  const [forceCopyOnZeroWrites, setForceCopyOnZeroWrites] = useState(true);
  const [policyId, setPolicyId] = useState("quality_default");
  const [scopeType, setScopeType] = useState("project");
  const [scopeId, setScopeId] = useState("default");
  const [savePolicy, setSavePolicy] = useState(false);
  const [useSavedPolicy, setUseSavedPolicy] = useState(false);
  const [selectedSavedPolicyId, setSelectedSavedPolicyId] = useState("");
  const [selectedSavedVersion, setSelectedSavedVersion] = useState<number>(0);
  const [previewPolicy, setPreviewPolicy] = useState<Record<string, unknown> | null>(null);
  const [previewExplanation, setPreviewExplanation] = useState("");
  const [previewIssues, setPreviewIssues] = useState<string[]>([]);

  const { data: bronzeData, isLoading: bronzeLoading, refetch: refetchBronze, isFetching: bronzeFetching } = useQuery({
    queryKey: ["quality-bronze-tables"],
    queryFn: () => sourcesApi.bronzeTables("bronze").then((r) => r.data as { tables: BronzeTable[] }),
    staleTime: 0,
    refetchOnMount: "always",
  });

  const { data: qualityStatus } = useQuery({
    queryKey: ["quality-status"],
    queryFn: () =>
      qualityApi.status().then(
        (r) =>
          r.data as {
            silver_tables: number;
            bronze_tables: number;
            quarantine_tables?: number;
            engine?: string;
            fallback_on_ai_failure?: boolean;
            fail_on_zero_writes?: boolean;
            force_copy_on_zero_writes?: boolean;
          }
      ),
    refetchInterval: 30_000,
  });

  const { data: templateData } = useQuery({
    queryKey: ["quality-templates"],
    queryFn: () => qualityApi.templates().then((r) => r.data as { templates: TemplateMap }),
    staleTime: 60_000,
  });

  const { data: policiesData, isFetching: policiesFetching, refetch: refetchPolicies } = useQuery({
    queryKey: ["quality-policies", scopeType, scopeId],
    queryFn: () =>
      qualityApi
        .listPolicies({ scope_type: scopeType, scope_id: scopeId || "default", limit: 200 })
        .then((r) => r.data as { policies: SavedPolicy[]; total: number }),
    staleTime: 0,
  });

  const { data: silverData, isLoading: silverLoading, isFetching: silverFetching, refetch: refetchSilver } = useQuery({
    queryKey: ["quality-silver-tables"],
    queryFn: () => sourcesApi.bronzeTables("silver").then((r) => r.data as { tables: BronzeTable[] }),
    staleTime: 0,
    refetchOnMount: "always",
  });

  const { data: silverPreview, isLoading: silverPreviewLoading } = useQuery({
    queryKey: ["quality-silver-preview", selectedSilverTable],
    queryFn: () => sourcesApi.bronzeTablePreview(selectedSilverTable ?? "", 20, "silver").then((r) => r.data as TablePreview),
    enabled: !!selectedSilverTable,
    staleTime: 0,
  });

  const previewMutation = useMutation({
    mutationFn: () =>
      qualityApi.previewPolicy({
        user_prompt: userPrompt,
        template_name: templateName,
        policy_json: { dry_run: dryRun },
        table_profile: {},
      }),
    onSuccess: (resp) => {
      const data = resp.data as PreviewResp;
      setPreviewPolicy(data.policy);
      setPreviewExplanation(data.explanation);
      setPreviewIssues(data.issues ?? []);
      toast.success("Policy preview generated");
    },
    onError: (err) => toast.error("Preview failed", { description: String(err) }),
  });

  const evalMutation = useMutation({
    mutationFn: () => qualityApi.evaluate({ persist_report: true }),
    onSuccess: () => toast.success("Evaluation completed"),
    onError: (err) => toast.error("Evaluation failed", { description: String(err) }),
  });

  const saveCurrentPolicyMutation = useMutation({
    mutationFn: async () => {
      const pid = (policyId || selectedSavedPolicyId || "").trim();
      if (!pid) throw new Error("Policy ID is required");

      const basePolicy = (previewPolicy ?? {}) as Record<string, unknown>;
      const policyJson = { ...basePolicy, dry_run: dryRun };

      const resp = await qualityApi.savePolicy(pid, {
        scope_type: scopeType,
        scope_id: scopeId || "default",
        template_name: templateName,
        user_prompt: userPrompt,
        policy_json: policyJson,
        active: true,
      });
      return resp.data as { saved?: { policy_id?: string; version?: number } };
    },
    onSuccess: (data) => {
      const saved = data?.saved;
      if (saved?.policy_id) setPolicyId(saved.policy_id);
      if (saved?.policy_id) setSelectedSavedPolicyId(saved.policy_id);
      if (typeof saved?.version === "number") setSelectedSavedVersion(saved.version);
      toast.success(
        saved?.policy_id && saved?.version != null
          ? `Saved ${saved.policy_id} v${saved.version}`
          : "Policy saved"
      );
      qc.invalidateQueries({ queryKey: ["quality-policies"] });
      refetchPolicies();
    },
    onError: (err) => toast.error("Failed to save policy version", { description: String(err) }),
  });

  const loadPolicyMutation = useMutation({
    mutationFn: async () => {
      if (!selectedSavedPolicyId) throw new Error("Select a saved policy first");
      const resp = await qualityApi.getPolicy(
        selectedSavedPolicyId,
        selectedSavedVersion > 0 ? selectedSavedVersion : undefined
      );
      return resp.data as SavedPolicy;
    },
    onSuccess: (row) => {
      const parsedPolicy =
        typeof row.policy === "string" ? (JSON.parse(row.policy || "{}") as Record<string, unknown>) : row.policy;
      setPolicyId(row.policy_id);
      setTemplateName(row.template_name || "balanced");
      setUserPrompt(row.user_prompt || userPrompt);
      setPreviewPolicy(parsedPolicy || null);
      setDryRun(Boolean((parsedPolicy as Record<string, unknown> | null)?.dry_run));
      setPreviewExplanation(`Loaded saved policy ${row.policy_id} v${row.version}`);
      setPreviewIssues([]);
      toast.success(`Loaded policy ${row.policy_id} v${row.version}`);
    },
    onError: (err) => toast.error("Failed to load policy", { description: String(err) }),
  });

  const { isRunning, events, progress, run, cancel, reset, resumed } = useSSE({
    persistKey: "quality",
    onDone: (result) => {
      const writes = Number((result?.writes_succeeded as number | undefined) ?? 0);
      const dryRuns = Number((result?.dry_run_tables as number | undefined) ?? 0);
      const failed = Number((result?.failed_tables as number | undefined) ?? 0);
      const forceCopy = Boolean(result?.force_copy_mode);
      if (writes > 0) {
        const suffix = forceCopy ? " via force-copy safety net" : "";
        toast.success(`Quality run completed (${writes} table${writes === 1 ? "" : "s"} written to silver${suffix})`);
      } else if (dryRuns > 0) {
        toast.warning("Quality run completed in dry-run mode. No tables were written to silver.");
      } else if (failed > 0) {
        toast.error("Quality run completed with table failures. No tables were written to silver.");
      } else {
        toast.success("Quality run completed");
      }
      qc.invalidateQueries({ queryKey: ["pipeline-status"] });
      qc.invalidateQueries({ queryKey: ["quality-status"] });
      qc.invalidateQueries({ queryKey: ["quality-silver-tables"] });
      qc.invalidateQueries({ queryKey: ["quality-policies"] });
    },
    onError: (msg) => toast.error("Quality run failed", { description: msg }),
  });

  const tables = bronzeData?.tables ?? [];
  const silverTables = silverData?.tables ?? [];
  const filteredTables = useMemo(
    () => tables.filter((t) => (tableSearch.trim() ? t.name.toLowerCase().includes(tableSearch.toLowerCase()) : true)),
    [tables, tableSearch]
  );

  const templateOptions = Object.keys(templateData?.templates ?? {}).sort();
  const policies = policiesData?.policies ?? [];
  const policyGroups = useMemo(() => {
    const byId: Record<string, SavedPolicy[]> = {};
    for (const p of policies) {
      if (!byId[p.policy_id]) byId[p.policy_id] = [];
      byId[p.policy_id].push(p);
    }
    for (const k of Object.keys(byId)) {
      byId[k].sort((a, b) => b.version - a.version);
    }
    return byId;
  }, [policies]);
  const savedPolicyOptions = Object.keys(policyGroups).sort();
  const versionOptions = selectedSavedPolicyId ? policyGroups[selectedSavedPolicyId] ?? [] : [];

  const handleRun = async () => {
    if (tables.length === 0) {
      toast.error("No Bronze tables available");
      return;
    }
    await run("/api/v1/quality/run", {
      source_namespace: "bronze",
      target_namespace: "silver",
      tables: selectedTables.length > 0 ? selectedTables : undefined,
      user_prompt: userPrompt,
      template_name: templateName,
      policy_json: { ...(previewPolicy ?? {}), dry_run: dryRun },
      policy_id: useSavedPolicy ? selectedSavedPolicyId || undefined : undefined,
      policy_version: useSavedPolicy && selectedSavedVersion > 0 ? selectedSavedVersion : undefined,
      save_policy: savePolicy,
      scope_type: scopeType,
      scope_id: scopeId || "default",
      overwrite: true,
      force_copy_on_zero_writes: forceCopyOnZeroWrites,
    });
  };

  const resultEvent = events.find((e) => e.event === "done") as SSEEvent | undefined;
  const result = (resultEvent?.result ?? {}) as Record<string, unknown>;
  const resultTables = (result.table_results as Record<string, unknown>[] | undefined) ?? [];
  const runId = (result.run_id as string | undefined) ?? "";
  const writesCount = Number((result.writes_succeeded as number | undefined) ?? 0);
  const failedCount = Number((result.failed_tables as number | undefined) ?? 0);
  const forceCopyUsed = Boolean(result.force_copy_mode);
  const fallbackUsed = Boolean(result.fallback_mode);
  const selectedCount = selectedTables.length > 0 ? selectedTables.length : tables.length;
  const canResume = resumed && !isRunning && events.length > 0;
  const statusRef = useRef<HTMLDivElement | null>(null);

  return (
    <div className="flex flex-col gap-6 p-6 max-w-5xl mx-auto">
      <GlassPanel accent="cyan" className="relative overflow-hidden p-5 md:p-6">
        <div className="absolute -top-20 -right-20 w-64 h-64 rounded-full bg-cyan-glow/10 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-20 -left-16 w-56 h-56 rounded-full bg-purple/10 blur-3xl pointer-events-none" />
        <div className="relative flex flex-col gap-5">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="w-11 h-11 rounded-xl bg-cyan-glow/10 border border-cyan-glow/25 flex items-center justify-center">
                <ShieldCheck size={18} className="text-cyan-glow" />
              </div>
              <div>
                <div className="text-[11px] font-mono uppercase tracking-[0.18em] text-cyan-glow/70">Mission Control</div>
                <h1 className="text-2xl font-bold gradient-text leading-tight">Quality Agent</h1>
                <p className="text-xs font-mono text-muted-foreground/60 mt-1">
                  AI-first quality reasoning, policy synthesis, and silver writes through <code>quality_agent.py</code>
                </p>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 md:min-w-[320px]">
              <HeroStat label="Selected" value={String(selectedCount)} />
              <HeroStat label="Writes" value={String(writesCount)} />
              <HeroStat label="Failed" value={String(failedCount)} />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-11 gap-2">
            <FlowNode
              className="md:col-span-3"
              title="Bronze Layer"
              subtitle={`${qualityStatus?.bronze_tables ?? "—"} tables`}
              badge={<MedallionBadge layer="bronze" size="xs" />}
            />
            <FlowArrow className="md:col-span-1" />
            <FlowNode
              className="md:col-span-3"
              title="AI Quality"
              subtitle={isRunning ? "Running policy reasoning" : "Ready"}
              badge={<Sparkles size={12} className={isRunning ? "text-cyan-glow animate-pulse" : "text-cyan-glow/70"} />}
              active={isRunning}
            />
            <FlowArrow className="md:col-span-1" />
            <FlowNode
              className="md:col-span-3"
              title="Silver Layer"
              subtitle={`${qualityStatus?.silver_tables ?? "—"} tables`}
              badge={<MedallionBadge layer="silver" size="xs" />}
            />
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono text-muted-foreground/70">
            <StatusChip label={`Fallback: ${String(qualityStatus?.fallback_on_ai_failure ?? true)}`} />
            <StatusChip label={`Zero-Write Guard: ${String(qualityStatus?.fail_on_zero_writes ?? true)}`} />
            <StatusChip label={`Force-Copy: ${String(qualityStatus?.force_copy_on_zero_writes ?? forceCopyOnZeroWrites)}`} />
            {(forceCopyUsed || fallbackUsed) && (
              <span className="inline-flex items-center gap-1 rounded-md border border-amber-400/30 bg-amber-400/10 px-2 py-1 text-amber-300">
                <AlertTriangle size={11} />
                Recovery path used in latest run
              </span>
            )}
          </div>
        </div>
      </GlassPanel>

      {resumed && (
        <GlassPanel className="py-2.5 px-3 text-xs font-mono text-cyan-glow/80 border border-cyan-glow/20">
          Resumed previous quality run session.
        </GlassPanel>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-2 flex flex-col gap-4">
          <GlassPanel accent="purple" className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono text-muted-foreground/60 tracking-widest uppercase">Bronze Tables</span>
              <button onClick={() => refetchBronze()} className="p-1 rounded text-muted-foreground/40 hover:text-foreground/70 hover:bg-white/5">
                <RefreshCw size={12} className={bronzeFetching ? "animate-spin" : ""} />
              </button>
            </div>

            <div className="relative">
              <Search size={12} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground/40" />
              <input
                value={tableSearch}
                onChange={(e) => setTableSearch(e.target.value)}
                disabled={isRunning}
                className={cn(
                  "w-full bg-white/5 border border-border-m rounded-lg pl-8 pr-3 py-2 text-xs font-mono text-foreground/90",
                  isRunning && "opacity-60 cursor-not-allowed"
                )}
                placeholder="Search table..."
              />
            </div>

            {bronzeLoading ? (
              <div className="flex items-center gap-2 text-sm font-mono text-muted-foreground/40">
                <Loader2 size={12} className="animate-spin" /> Loading tables...
              </div>
            ) : (
              <>
                <div className="flex flex-col gap-1 max-h-64 overflow-y-auto pr-1">
                  {filteredTables.map((t) => (
                    <label
                      key={t.name}
                      className={cn(
                        "flex items-center gap-2.5 px-2.5 py-2 rounded-lg border cursor-pointer",
                        selectedTables.includes(t.name)
                          ? "bg-purple/10 border-purple/25 text-purple"
                          : "bg-white/3 border-transparent hover:border-white/8 text-foreground/70"
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={selectedTables.includes(t.name)}
                        disabled={isRunning}
                        onChange={() =>
                          setSelectedTables((prev) => (prev.includes(t.name) ? prev.filter((x) => x !== t.name) : [...prev, t.name]))
                        }
                        className="accent-purple-500 w-3.5 h-3.5"
                      />
                      <Table2 size={12} className="opacity-60" />
                      <div className="flex-1 min-w-0">
                        <div className="text-sm font-mono truncate">{t.name}</div>
                      </div>
                      <span className="text-[10px] font-mono text-muted-foreground/40">{t.row_count.toLocaleString()}</span>
                    </label>
                  ))}
                </div>
                <div className="flex gap-3 text-xs font-mono">
                  <button
                    onClick={() => setSelectedTables(filteredTables.map((t) => t.name))}
                    disabled={isRunning}
                    className={cn("text-purple/70 hover:text-purple", isRunning && "opacity-50 cursor-not-allowed")}
                  >
                    Select all
                  </button>
                  <span className="text-muted-foreground/20">·</span>
                  <button
                    onClick={() => setSelectedTables([])}
                    disabled={isRunning}
                    className={cn("text-muted-foreground/50 hover:text-foreground/70", isRunning && "opacity-50 cursor-not-allowed")}
                  >
                    Clear
                  </button>
                </div>
                {isRunning && (
                  <div className="text-[11px] font-mono text-amber-300/80">
                    Table selection is locked while quality is running.
                  </div>
                )}
              </>
            )}
          </GlassPanel>

          <GlassPanel className="flex flex-col gap-3">
            <label className="text-xs font-mono text-muted-foreground/60 tracking-wider">TEMPLATE</label>
            <select
              value={templateName}
              onChange={(e) => setTemplateName(e.target.value)}
              className="w-full bg-white/5 border border-border-m rounded-lg px-3 py-2 text-sm font-mono text-foreground/90"
            >
              {(templateOptions.length ? templateOptions : ["balanced"]).map((opt) => (
                <option key={opt} value={opt} className="bg-void">
                  {opt}
                </option>
              ))}
            </select>

            <label className="text-xs font-mono text-muted-foreground/60 tracking-wider">USER PROMPT</label>
            <textarea
              value={userPrompt}
              onChange={(e) => setUserPrompt(e.target.value)}
              rows={5}
              className="w-full bg-white/5 border border-border-m rounded-lg px-3 py-2 text-sm font-mono text-foreground/90"
              placeholder="Describe quality requirements..."
            />

            <div className="grid grid-cols-1 gap-2">
              <Toggle label="Dry run" checked={dryRun} onChange={setDryRun} />
              <Toggle label="Save policy" checked={savePolicy} onChange={setSavePolicy} />
              <Toggle
                label="Force copy on zero writes"
                checked={forceCopyOnZeroWrites}
                onChange={setForceCopyOnZeroWrites}
              />
            </div>

            <div className="grid grid-cols-1 gap-2 rounded-lg border border-white/10 p-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-mono text-muted-foreground/60 tracking-wider">POLICY VERSIONS</span>
                <button
                  onClick={() => refetchPolicies()}
                  className="p-1 rounded text-muted-foreground/40 hover:text-foreground/70 hover:bg-white/5"
                  title="Refresh saved policies"
                >
                  <RefreshCw size={12} className={policiesFetching ? "animate-spin" : ""} />
                </button>
              </div>
              <Toggle label="Use saved policy" checked={useSavedPolicy} onChange={setUseSavedPolicy} />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={selectedSavedPolicyId}
                  onChange={(e) => {
                    const id = e.target.value;
                    setSelectedSavedPolicyId(id);
                    setSelectedSavedVersion(0);
                  }}
                  className="bg-white/5 border border-border-m rounded-lg px-2 py-2 text-xs font-mono text-foreground/90"
                >
                  <option value="" className="bg-void">policy id</option>
                  {savedPolicyOptions.map((id) => (
                    <option key={id} value={id} className="bg-void">{id}</option>
                  ))}
                </select>
                <select
                  value={String(selectedSavedVersion)}
                  onChange={(e) => setSelectedSavedVersion(Number(e.target.value))}
                  className="bg-white/5 border border-border-m rounded-lg px-2 py-2 text-xs font-mono text-foreground/90"
                  disabled={!selectedSavedPolicyId}
                >
                  <option value="0" className="bg-void">latest</option>
                  {versionOptions.map((p) => (
                    <option key={`${p.policy_id}-${p.version}`} value={String(p.version)} className="bg-void">
                      v{p.version}
                    </option>
                  ))}
                </select>
              </div>
              <button
                onClick={() => loadPolicyMutation.mutate()}
                disabled={loadPolicyMutation.isPending || !selectedSavedPolicyId}
                className="w-full py-2 rounded-lg border border-cyan-glow/25 bg-cyan-glow/10 text-cyan-glow text-xs font-mono hover:bg-cyan-glow/20 disabled:opacity-50"
              >
                {loadPolicyMutation.isPending ? "Loading policy..." : "Load Selected Policy"}
              </button>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <input
                value={policyId}
                onChange={(e) => setPolicyId(e.target.value)}
                className="bg-white/5 border border-border-m rounded-lg px-2 py-2 text-xs font-mono text-foreground/90"
                placeholder="policy id"
              />
              <input
                value={scopeType}
                onChange={(e) => setScopeType(e.target.value)}
                className="bg-white/5 border border-border-m rounded-lg px-2 py-2 text-xs font-mono text-foreground/90"
                placeholder="scope type"
              />
              <input
                value={scopeId}
                onChange={(e) => setScopeId(e.target.value)}
                className="bg-white/5 border border-border-m rounded-lg px-2 py-2 text-xs font-mono text-foreground/90"
                placeholder="scope id"
              />
            </div>

            <div className="flex gap-2">
              <button
                onClick={() => previewMutation.mutate()}
                disabled={previewMutation.isPending}
                className="flex-1 py-2 rounded-lg border border-cyan-glow/25 bg-cyan-glow/10 text-cyan-glow text-xs font-mono hover:bg-cyan-glow/20"
              >
                {previewMutation.isPending ? "Previewing..." : "Preview Policy"}
              </button>
              <button
                onClick={() => saveCurrentPolicyMutation.mutate()}
                disabled={saveCurrentPolicyMutation.isPending || !(policyId || selectedSavedPolicyId)}
                className="flex-1 py-2 rounded-lg border border-emerald-400/25 bg-emerald-400/10 text-emerald-300 text-xs font-mono hover:bg-emerald-400/20 disabled:opacity-50"
                title="Save current preview/draft as a new policy version"
              >
                {saveCurrentPolicyMutation.isPending ? "Saving..." : "Save as New Version"}
              </button>
              <button
                onClick={() => evalMutation.mutate()}
                disabled={evalMutation.isPending}
                className="px-3 py-2 rounded-lg border border-white/15 text-xs font-mono text-foreground/80 hover:bg-white/5"
                title="Run evaluation suite"
              >
                <Wand2 size={12} />
              </button>
            </div>

            <div className="flex gap-2">
              <button
                onClick={handleRun}
                disabled={isRunning || tables.length === 0}
                className="flex-1 flex items-center justify-center gap-2 py-3 rounded-lg text-sm font-mono font-semibold tracking-wide border disabled:opacity-40 bg-purple/15 border-purple/25 text-purple hover:bg-purple/25"
              >
                {isRunning ? (
                  <>
                    <Loader2 size={15} className="animate-spin" /> Running…
                  </>
                ) : (
                  <>
                    <Play size={15} /> Run Quality
                  </>
                )}
              </button>
              {(isRunning || events.length > 0) && (
                <button onClick={() => { cancel(); reset(); }} className="px-3.5 py-3 rounded-lg border border-border-m text-muted-foreground/60">
                  <RotateCcw size={15} />
                </button>
              )}
              {canResume && (
                <button
                  onClick={() => statusRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
                  className="px-3.5 py-3 rounded-lg border border-cyan-glow/25 bg-cyan-glow/10 text-cyan-glow hover:bg-cyan-glow/20 transition-all text-xs font-mono"
                >
                  Resume Last Session
                </button>
              )}
            </div>

            <GlassPanel className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs font-mono text-muted-foreground/50">
              <span className="truncate">Engine: {qualityStatus?.engine ?? "—"}</span>
              <span className="truncate">Bronze: {qualityStatus?.bronze_tables ?? "—"}</span>
              <span className="truncate">Silver: {qualityStatus?.silver_tables ?? "—"}</span>
              <span className="truncate">Force-Copy: {String(qualityStatus?.force_copy_on_zero_writes ?? forceCopyOnZeroWrites)}</span>
            </GlassPanel>
          </GlassPanel>
        </div>

        <div className="lg:col-span-3">
          <div ref={statusRef}>
            <AgentStatusCard agentType="quality" isRunning={isRunning} events={events} progress={progress} onCancel={cancel} onClear={() => { cancel(); reset(); }} />
          </div>

          {!!previewPolicy && (
            <GlassPanel className="mt-4 flex flex-col gap-2">
              <div className="text-sm font-mono text-cyan-glow/80 tracking-widest flex items-center gap-2">
                <FileText size={13} /> POLICY PREVIEW
              </div>
              <div className="text-xs font-mono text-muted-foreground/60">{previewExplanation}</div>
              {previewIssues.length > 0 && (
                <div className="text-xs font-mono text-amber-300/80">{previewIssues.join(" | ")}</div>
              )}
              <pre className="text-[11px] font-mono text-foreground/80 bg-black/20 rounded-lg p-2 max-h-56 overflow-auto">
                {JSON.stringify(previewPolicy, null, 2)}
              </pre>
            </GlassPanel>
          )}

          {resultEvent && (
            <GlassPanel className="mt-4 flex flex-col gap-3">
              <div className="text-sm font-mono text-emerald/80 tracking-widest flex items-center gap-2">
                <CheckCircle2 size={14} /> QUALITY COMPLETE
              </div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <Stat label="Processed" value={String(result.processed_tables ?? result.table_count ?? 0)} />
                <Stat label="Dry Run" value={String(Boolean(resultTables.find((r) => r.status === "dry_run")))} />
                <Stat label="Tables" value={String(resultTables.length)} />
                <Stat label="Run ID" value={runId || "n/a"} />
              </div>
              {resultTables.length > 0 && (
                <div className="rounded-lg border border-white/10 overflow-auto max-h-64">
                  <table className="w-full text-[11px] font-mono">
                    <thead className="sticky top-0 bg-void/95">
                      <tr>
                        <th className="text-left px-3 py-2 text-muted-foreground/50 border-b border-white/10">Table</th>
                        <th className="text-right px-3 py-2 text-muted-foreground/50 border-b border-white/10">Rows In</th>
                        <th className="text-right px-3 py-2 text-muted-foreground/50 border-b border-white/10">Rows Out</th>
                        <th className="text-right px-3 py-2 text-muted-foreground/50 border-b border-white/10">Dupes</th>
                        <th className="text-left px-3 py-2 text-muted-foreground/50 border-b border-white/10">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {resultTables.map((r, idx) => (
                        <tr key={`${String(r.table)}-${idx}`} className="border-b border-white/5">
                          <td className="px-3 py-2 text-foreground/80">{String(r.table ?? "")}</td>
                          <td className="px-3 py-2 text-right text-foreground/80">{Number(r.rows_in ?? 0).toLocaleString()}</td>
                          <td className="px-3 py-2 text-right text-foreground/80">{Number(r.rows_out ?? r.rows_out_estimate ?? 0).toLocaleString()}</td>
                          <td className="px-3 py-2 text-right text-foreground/80">{Number(r.duplicates_removed ?? r.duplicates_removed_estimate ?? 0).toLocaleString()}</td>
                          <td className="px-3 py-2">
                            <span
                              className={cn(
                                "inline-flex rounded-md border px-2 py-0.5 text-[10px] font-mono uppercase tracking-wider",
                                String(r.status ?? "completed") === "completed" &&
                                  "border-emerald-400/30 bg-emerald-400/10 text-emerald-300",
                                String(r.status ?? "completed") === "dry_run" &&
                                  "border-amber-400/30 bg-amber-400/10 text-amber-300",
                                !["completed", "dry_run"].includes(String(r.status ?? "completed")) &&
                                  "border-rose-400/30 bg-rose-400/10 text-rose-300"
                              )}
                            >
                              {String(r.status ?? "completed")}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </GlassPanel>
          )}

          <GlassPanel className="mt-4 flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-mono text-cyan-glow/80 tracking-widest">
                <Database size={13} /> SILVER LAYER
              </div>
              <button
                onClick={() => refetchSilver()}
                disabled={isRunning}
                className={cn(
                  "p-1 rounded text-muted-foreground/40 hover:text-foreground/70 hover:bg-white/5",
                  isRunning && "opacity-50 cursor-not-allowed"
                )}
              >
                <RefreshCw size={12} className={silverFetching ? "animate-spin" : ""} />
              </button>
            </div>

            {silverLoading ? (
              <div className="flex items-center gap-2 text-sm font-mono text-muted-foreground/40">
                <Loader2 size={12} className="animate-spin" /> Loading silver tables...
              </div>
            ) : silverTables.length === 0 ? (
              <div className="text-sm font-mono text-muted-foreground/40">No tables in silver yet</div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {silverTables.map((t) => (
                  <button
                    key={t.name}
                    onClick={() => {
                      if (isRunning) return;
                      setSelectedSilverTable(t.name);
                    }}
                    disabled={isRunning}
                    className={cn(
                      "text-left px-3 py-2 rounded-lg border transition-all",
                      selectedSilverTable === t.name
                        ? "bg-cyan-glow/12 border-cyan-glow/30 text-cyan-glow"
                        : "bg-white/3 border-white/8 text-foreground/70 hover:border-cyan-glow/20",
                      isRunning && "opacity-60 cursor-not-allowed"
                    )}
                  >
                    <div className="text-sm font-mono truncate">{t.name}</div>
                    <div className="text-[10px] font-mono text-muted-foreground/45 mt-0.5">{t.row_count.toLocaleString()} rows</div>
                  </button>
                ))}
              </div>
            )}

            {selectedSilverTable && (
              <div className="rounded-lg border border-white/10 p-2">
                <div className="text-xs font-mono text-muted-foreground/50 mb-2">Preview: {selectedSilverTable}</div>
                {silverPreviewLoading ? (
                  <div className="flex items-center gap-2 text-sm font-mono text-muted-foreground/40">
                    <Loader2 size={12} className="animate-spin" /> Loading preview...
                  </div>
                ) : (silverPreview?.rows ?? []).length === 0 ? (
                  <div className="text-sm font-mono text-muted-foreground/40">No rows to preview</div>
                ) : (
                  <div className="overflow-auto max-h-52">
                    <table className="w-full text-[11px] font-mono">
                      <thead className="sticky top-0 bg-void/95">
                        <tr>
                          {silverPreview?.columns.map((c) => (
                            <th key={c.name} className="text-left px-2 py-1.5 text-muted-foreground/50 border-b border-white/10">
                              {c.name}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {silverPreview?.rows.map((row, i) => (
                          <tr key={i} className="border-b border-white/5">
                            {silverPreview.columns.map((c) => (
                              <td key={c.name} className="px-2 py-1.5 text-foreground/70 max-w-[180px] truncate">
                                {String(row[c.name] ?? "")}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </GlassPanel>
          <ActivityRail title="Quality Activity" maxItems={10} />
        </div>
      </div>
    </div>
  );
}

function Toggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-2 rounded-lg border border-white/10 px-3 py-2">
      <span className="text-xs font-mono text-foreground/80">{label}</span>
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={cn(
          "w-10 h-5 rounded-full border transition-all relative",
          checked ? "bg-purple/25 border-purple/35" : "bg-white/5 border-white/15"
        )}
      >
        <span
          className={cn(
            "absolute top-0.5 w-4 h-4 rounded-full bg-white transition-all",
            checked ? "left-5" : "left-0.5"
          )}
        />
      </button>
    </label>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-white/10 bg-white/3 px-3 py-2">
      <div className="text-[10px] font-mono text-muted-foreground/50 tracking-widest">{label}</div>
      <div className="text-sm font-mono text-foreground/85 mt-1">{value}</div>
    </div>
  );
}

function HeroStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-white/10 bg-white/5 px-3 py-2">
      <div className="text-[10px] font-mono text-muted-foreground/60 tracking-widest uppercase">{label}</div>
      <div className="text-base font-semibold text-foreground/90">{value}</div>
    </div>
  );
}

function FlowNode({
  title,
  subtitle,
  badge,
  className,
  active,
}: {
  title: string;
  subtitle: string;
  badge: ReactNode;
  className?: string;
  active?: boolean;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border bg-white/5 px-3 py-2.5",
        active ? "border-cyan-glow/35 shadow-[0_0_20px_rgba(79,248,232,0.12)]" : "border-white/10",
        className
      )}
    >
      <div className="flex items-center gap-2">
        {badge}
        <span className="text-xs font-mono text-foreground/90">{title}</span>
      </div>
      <div className="text-[10px] font-mono text-muted-foreground/60 mt-1">{subtitle}</div>
    </div>
  );
}

function FlowArrow({ className }: { className?: string }) {
  return (
    <div className={cn("flex items-center justify-center text-cyan-glow/70", className)}>
      <ArrowRight size={14} />
    </div>
  );
}

function StatusChip({ label }: { label: string }) {
  return <span className="inline-flex rounded-md border border-white/15 bg-white/5 px-2 py-1">{label}</span>;
}
