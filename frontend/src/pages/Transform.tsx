import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, Loader2, Play, RefreshCw, RotateCcw, Table2 } from "lucide-react";
import { toast } from "sonner";

import { AgentStatusCard } from "@/components/meridian/AgentStatusCard";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MissionHeader } from "@/components/meridian/MissionHeader";
import { MedallionBadge } from "@/components/meridian/MedallionBadge";
import { ActivityRail } from "@/components/meridian/ActivityRail";
import { useSSE } from "@/hooks/useSSE";
import { sourcesApi, transformApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Textarea } from "@/components/ui/textarea";

interface SilverTable {
  name: string;
  full_name: string;
  row_count: number;
}

export function Transform() {
  const qc = useQueryClient();
  const [selectedTables, setSelectedTables] = useState<string[]>([]);
  const [userPrompt, setUserPrompt] = useState(
    "Create useful analytics-ready Gold outputs. If possible, build group aggregates with meaningful dimensions and metrics."
  );

  const { data: silverData, isLoading, refetch, isFetching } = useQuery({
    queryKey: ["transform-silver-tables"],
    queryFn: () => sourcesApi.bronzeTables("silver").then((r) => r.data as { tables: SilverTable[] }),
    staleTime: 0,
    refetchOnMount: "always",
  });

  const { data: status } = useQuery({
    queryKey: ["transform-status"],
    queryFn: () =>
      transformApi.status().then(
        (r) => r.data as { silver_tables: number; gold_tables: number; engine?: string }
      ),
    refetchInterval: 30_000,
  });

  const { isRunning, events, progress, run, cancel, reset, resumed } = useSSE({
    persistKey: "transform",
    onDone: () => {
      toast.success("Transform completed");
      qc.invalidateQueries({ queryKey: ["pipeline-status"] });
      qc.invalidateQueries({ queryKey: ["bronze-tables-viewer"] });
      qc.invalidateQueries({ queryKey: ["transform-status"] });
    },
    onError: (msg) => toast.error("Transform failed", { description: msg }),
  });

  const tables = silverData?.tables ?? [];
  const done = events.find((e) => e.event === "done");
  const result = (done?.result ?? {}) as Record<string, unknown>;
  const canResume = resumed && !isRunning && events.length > 0;
  const statusRef = useRef<HTMLDivElement | null>(null);

  const handleRun = async () => {
    if (tables.length === 0) {
      toast.error("No Silver tables available");
      return;
    }
    await run("/api/v1/transform/run", {
      source_namespace: "silver",
      target_namespace: "gold",
      tables: selectedTables.length > 0 ? selectedTables : undefined,
      user_prompt: userPrompt,
      overwrite: true,
    });
  };

  return (
    <div className="flex flex-col gap-6 p-6 max-w-5xl mx-auto">
      <MissionHeader
        title="Transform Agent"
        subtitle="Silver to Gold summary aggregates"
        icon={<ArrowRightLeft size={18} className="text-gold" />}
        accent="gold"
        stats={[
          { label: "Selected", value: String(selectedTables.length > 0 ? selectedTables.length : tables.length) },
          { label: "Silver", value: String(status?.silver_tables ?? "—") },
          { label: "Gold", value: String(status?.gold_tables ?? "—") },
        ]}
        flow={{
          from: (
            <div className="flex items-center gap-2 text-xs font-mono text-foreground/85">
              <MedallionBadge layer="silver" size="xs" />
              Silver Tables
            </div>
          ),
          middle: (
            <div className="flex items-center gap-2 text-xs font-mono text-foreground/85">
              <ArrowRightLeft size={12} className="text-gold" />
              Transform Logic
            </div>
          ),
          to: (
            <div className="flex items-center gap-2 text-xs font-mono text-foreground/85">
              <MedallionBadge layer="gold" size="xs" />
              Gold Tables
            </div>
          ),
        }}
      />

      {resumed && (
        <GlassPanel className="py-2.5 px-3 text-xs font-mono text-cyan-glow/80 border border-cyan-glow/20">
          Resumed previous transform run session.
        </GlassPanel>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-2 flex flex-col gap-4">
          <GlassPanel accent="gold" className="flex flex-col gap-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono text-muted-foreground/60 tracking-widest uppercase">
                Silver Tables
              </span>
              <button onClick={() => refetch()} className="p-1 rounded text-muted-foreground/40 hover:text-foreground/70 hover:bg-white/5">
                <RefreshCw size={12} className={isFetching ? "animate-spin" : ""} />
              </button>
            </div>

            {isLoading ? (
              <div className="flex items-center gap-2 text-sm font-mono text-muted-foreground/40">
                <Loader2 size={12} className="animate-spin" />
                Loading tables...
              </div>
            ) : tables.length === 0 ? (
              <div className="text-sm font-mono text-muted-foreground/40">No Silver tables found</div>
            ) : (
              <>
                <div className="flex flex-col gap-1 max-h-64 overflow-y-auto pr-1">
                  {tables.map((t) => (
                    <label
                      key={t.name}
                      className={cn(
                        "flex items-center gap-2.5 px-2.5 py-2 rounded-lg border cursor-pointer transition-all",
                        selectedTables.includes(t.name)
                          ? "bg-gold/10 border-gold/25 text-gold"
                          : "bg-white/3 border-transparent hover:border-white/8 text-foreground/70"
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={selectedTables.includes(t.name)}
                        onChange={() =>
                          setSelectedTables((prev) =>
                            prev.includes(t.name) ? prev.filter((x) => x !== t.name) : [...prev, t.name]
                          )
                        }
                        className="accent-yellow-500 w-3.5 h-3.5 flex-shrink-0"
                      />
                      <Table2 size={12} className="opacity-60" />
                      <span className="text-sm font-mono truncate flex-1">{t.name}</span>
                      <span className="text-[10px] font-mono text-muted-foreground/40">{t.row_count.toLocaleString()}</span>
                    </label>
                  ))}
                </div>
                <div className="flex gap-3 text-xs font-mono">
                  <button onClick={() => setSelectedTables(tables.map((t) => t.name))} className="text-gold/80 hover:text-gold">
                    Select all
                  </button>
                  <span className="text-muted-foreground/20">·</span>
                  <button onClick={() => setSelectedTables([])} className="text-muted-foreground/50 hover:text-foreground/70">
                    Clear
                  </button>
                  <span className="ml-auto text-muted-foreground/40">{selectedTables.length} selected</span>
                </div>
              </>
            )}
          </GlassPanel>

          <GlassPanel className="flex flex-col gap-3">
            <span className="text-xs font-mono text-muted-foreground/60 tracking-widest uppercase">
              AI Modeling Prompt
            </span>
            <Textarea
              value={userPrompt}
              onChange={(e) => setUserPrompt(e.target.value)}
              className="min-h-[110px] bg-white/5 border-white/10 text-foreground/85 placeholder:text-muted-foreground/50 font-mono text-xs"
              placeholder="Describe the gold outputs to create (aggregations, dimensions, joins, KPIs)..."
              disabled={isRunning}
            />
            <div className="text-[11px] font-mono text-muted-foreground/45">
              Prompt is passed directly to the AI Gold agent for reasoning and tool execution.
            </div>
          </GlassPanel>

          <div className="flex gap-2">
            <button
              onClick={handleRun}
              disabled={isRunning || tables.length === 0}
              className="flex-1 flex items-center justify-center gap-2 py-3 rounded-lg text-sm font-mono font-semibold tracking-wide transition-all border disabled:opacity-40 disabled:cursor-not-allowed bg-gold/15 border-gold/25 text-gold hover:bg-gold/25"
            >
              {isRunning ? <><Loader2 size={15} className="animate-spin" /> Running…</> : <><Play size={15} /> Run Transform</>}
            </button>
              {(isRunning || events.length > 0) && (
                <button
                  onClick={() => {
                    cancel();
                    reset();
                }}
                className="px-3.5 py-3 rounded-lg border border-border-m text-muted-foreground/60 hover:text-foreground/70 hover:border-border-h transition-all"
              >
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

          <GlassPanel className="flex items-center justify-between text-xs font-mono text-muted-foreground/50">
            <span>Silver: {status?.silver_tables ?? "—"} tables</span>
            <span>Gold: {status?.gold_tables ?? "—"} tables</span>
            <span>Engine: {status?.engine ?? "—"}</span>
          </GlassPanel>
        </div>

        <div className="lg:col-span-3">
          <div ref={statusRef}>
            <AgentStatusCard
              agentType="transform"
              isRunning={isRunning}
              events={events}
              progress={progress}
              onCancel={cancel}
              onClear={() => { cancel(); reset(); }}
            />
          </div>

          {done && (
            <GlassPanel className="mt-4 flex flex-col gap-3">
              <div className="text-sm font-mono text-emerald/80 tracking-widest">✓ TRANSFORM COMPLETE</div>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                <Stat label="Processed" value={String(result.processed ?? "0")} />
                <Stat label="Failed" value={String(result.failed ?? "0")} />
                <Stat label="Gold Tables" value={String((result.created_tables as unknown[] | undefined)?.length ?? 0)} />
              </div>
            </GlassPanel>
          )}
          <ActivityRail title="Transform Activity" maxItems={8} />
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 p-3 rounded-lg bg-white/3 border border-white/5">
      <span className="text-xs font-mono text-muted-foreground/50 tracking-widest uppercase">{label}</span>
      <span className="text-xl font-display font-bold text-foreground/90">{value}</span>
    </div>
  );
}
