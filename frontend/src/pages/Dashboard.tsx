import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  CheckSquare,
  Clock3,
  Database,
  Download,
  Radar,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";
import { Link } from "react-router-dom";
import { agentsApi, healthApi } from "@/lib/api";
import { useAppStore } from "@/store/useAppStore";
import { cn, timeAgo, capitalize } from "@/lib/utils";
import type { AgentRun } from "@/types";

const AGENT_LINKS = [
  { to: "/setup", label: "Setup", icon: Sparkles, desc: "Lakehouse + LLM stack" },
  { to: "/sources", label: "Sources", icon: Database, desc: "Connection registry" },
  { to: "/ingest", label: "Ingest", icon: Download, desc: "Source → Bronze" },
  { to: "/quality", label: "Quality", icon: ShieldCheck, desc: "Bronze → Silver" },
  { to: "/transform", label: "Transform", icon: Workflow, desc: "Silver → Gold" },
  { to: "/approvals", label: "Approvals", icon: CheckSquare, desc: "Human gatekeeping" },
] as const;

export function Dashboard() {
  const recentRuns = useAppStore((s) => s.recentRuns);

  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: () => healthApi.check().then((r) => r.data),
    refetchInterval: 15_000,
  });

  const { data: agentRunsData } = useQuery({
    queryKey: ["agent-runs"],
    queryFn: () => agentsApi.runs(10).then((r) => r.data as { runs: AgentRun[] }),
    refetchInterval: 30_000,
  });

  const { data: pipelineStatus } = useQuery({
    queryKey: ["pipeline-status"],
    queryFn: () =>
      healthApi.pipelineStatus().then(
        (r) =>
          r.data as {
            layers?: {
              bronze?: { table_count?: number };
              silver?: { table_count?: number };
              gold?: { table_count?: number };
            };
          }
      ),
    refetchInterval: 30_000,
  });

  const allRuns = agentRunsData?.runs ?? recentRuns;
  const layerCounts = [
    { label: "Bronze", value: pipelineStatus?.layers?.bronze?.table_count ?? 0, route: "/ingest" },
    { label: "Silver", value: pipelineStatus?.layers?.silver?.table_count ?? 0, route: "/quality" },
    { label: "Gold", value: pipelineStatus?.layers?.gold?.table_count ?? 0, route: "/transform" },
  ];
  const totalTables = layerCounts.reduce((sum, layer) => sum + layer.value, 0);
  const activeLayers = layerCounts.filter((layer) => layer.value > 0).length;
  const healthy = health?.status === "healthy";
  const maxLayerCount = Math.max(1, ...layerCounts.map((layer) => layer.value));

  return (
    <div className="relative mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 md:px-6">
      <div className="pointer-events-none absolute inset-x-8 top-4 h-56 rounded-[40px] bg-[radial-gradient(ellipse_at_center,rgba(79,248,232,0.24),transparent_68%)] blur-3xl" />

      <section className="relative overflow-hidden rounded-[30px] border border-cyan-glow/20 bg-[linear-gradient(140deg,rgba(9,14,30,0.92),rgba(20,18,44,0.9)_48%,rgba(30,14,24,0.9))] p-5 shadow-[0_24px_90px_rgba(4,9,22,0.75)] md:p-7">
        <div className="pointer-events-none absolute -right-12 -top-12 h-48 w-48 rounded-full bg-cyan-glow/20 blur-3xl" />
        <div className="pointer-events-none absolute bottom-[-72px] left-[-42px] h-56 w-56 rounded-full bg-warm-glow/15 blur-3xl" />

        <div className="relative flex flex-col gap-5">
          <div className="inline-flex w-fit items-center gap-2 rounded-full border border-cyan-glow/35 bg-cyan-glow/12 px-3 py-1 text-[10px] font-mono uppercase tracking-[0.2em] text-cyan-glow">
            <Radar size={12} />
            Command Nebula
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
            <div>
              <h1 className="max-w-[14ch] text-3xl font-display font-semibold leading-[0.95] text-white md:text-5xl">
                Run the lakehouse like a mission control room.
              </h1>
              <p className="mt-4 max-w-[58ch] text-sm leading-relaxed text-slate-200/75 md:text-base">
                Monitor source reliability, push clean data across Bronze, Silver, and Gold,
                and keep every decision visible with human approval gates.
              </p>
              <div className="mt-5 flex flex-wrap gap-2.5">
                <Link
                  to="/sources"
                  className="inline-flex items-center gap-2 rounded-full bg-cyan-glow px-4 py-2 text-xs font-mono font-bold uppercase tracking-[0.12em] text-void transition-transform duration-200 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-glow focus-visible:ring-offset-2 focus-visible:ring-offset-void"
                >
                  Configure Sources
                  <ArrowUpRight size={12} />
                </Link>
                <Link
                  to="/approvals"
                  className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/5 px-4 py-2 text-xs font-mono uppercase tracking-[0.12em] text-white transition-colors hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-glow focus-visible:ring-offset-2 focus-visible:ring-offset-void"
                >
                  Review Approvals
                  <ArrowUpRight size={12} />
                </Link>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
              <div className="rounded-2xl border border-white/14 bg-white/[0.04] p-4 backdrop-blur-md">
                <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-slate-300/70">System Health</div>
                <div className="mt-2 flex items-center gap-2">
                  <span
                    className={cn(
                      "h-2.5 w-2.5 rounded-full",
                      healthy
                        ? "bg-emerald-400 shadow-[0_0_14px_rgba(52,211,153,0.75)]"
                        : "bg-red-400 shadow-[0_0_14px_rgba(248,113,113,0.72)]"
                    )}
                  />
                  <span className="text-xl font-display text-white">{healthy ? "Healthy" : "Checking"}</span>
                </div>
                <p className="mt-2 text-xs text-slate-300/65">Live heartbeat checks every 15 seconds.</p>
              </div>

              <div className="rounded-2xl border border-white/14 bg-white/[0.04] p-4 backdrop-blur-md">
                <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-slate-300/70">Pipeline Footprint</div>
                <div className="mt-2 text-3xl font-display leading-none text-white">{totalTables}</div>
                <p className="mt-2 text-xs text-slate-300/65">{activeLayers}/3 layers currently active</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="grid gap-6 xl:grid-cols-[1.4fr_0.9fr]">
        <div className="rounded-[26px] border border-cyan-glow/20 bg-[linear-gradient(155deg,rgba(10,17,35,0.9),rgba(13,19,32,0.82))] p-5 md:p-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-lg font-display text-white">Agent Command Deck</h2>
              <p className="mt-1 text-xs text-slate-300/70">Launch each stage with clear operational context.</p>
            </div>
            <Link
              to="/setup"
              className="inline-flex items-center gap-1 rounded-full border border-white/20 px-3 py-1 text-[10px] font-mono uppercase tracking-[0.14em] text-white/85 transition-colors hover:bg-white/10"
            >
              tune stack
              <ArrowUpRight size={11} />
            </Link>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {AGENT_LINKS.map(({ to, label, icon: Icon, desc }) => (
              <Link
                key={to}
                to={to}
                className="group rounded-2xl border border-white/12 bg-white/[0.04] p-4 transition-all duration-200 hover:-translate-y-1 hover:border-cyan-glow/35 hover:bg-cyan-glow/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-glow"
              >
                <div className="flex items-start justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-glow/30 bg-cyan-glow/12">
                    <Icon size={16} className="text-cyan-glow" />
                  </div>
                  <ArrowUpRight size={14} className="text-slate-400 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-cyan-glow" />
                </div>
                <div className="mt-4">
                  <h3 className="text-sm font-mono font-semibold uppercase tracking-[0.08em] text-white">{label}</h3>
                  <p className="mt-1 text-xs text-slate-300/70">{desc}</p>
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div className="rounded-[26px] border border-white/15 bg-[linear-gradient(165deg,rgba(19,12,38,0.78),rgba(14,26,46,0.88))] p-5 md:p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-display text-white">Layer Pulse</h2>
            <span className="rounded-full border border-cyan-glow/30 bg-cyan-glow/10 px-2 py-1 text-[10px] font-mono uppercase tracking-[0.12em] text-cyan-glow">
              Live
            </span>
          </div>
          <div className="mt-5 space-y-4">
            {layerCounts.map((layer) => (
              <Link key={layer.label} to={layer.route} className="block rounded-xl border border-white/12 bg-white/[0.03] p-3.5 hover:border-cyan-glow/30 hover:bg-cyan-glow/8">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono uppercase tracking-[0.12em] text-white/90">{layer.label}</span>
                  <span className="font-display text-lg text-white">{layer.value}</span>
                </div>
                <div className="mt-2 h-2 rounded-full bg-white/10">
                  <div
                    className="h-2 rounded-full bg-[linear-gradient(90deg,#4ff8e8,#84d1ff,#ff9f5a)] transition-all duration-700"
                    style={{ width: `${Math.max(8, Math.round((layer.value / maxLayerCount) * 100))}%` }}
                  />
                </div>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="rounded-[26px] border border-white/12 bg-[linear-gradient(165deg,rgba(10,16,27,0.92),rgba(11,17,33,0.82))] p-5 md:p-6">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-display text-white">Recent Agent Runs</h2>
            <p className="mt-1 text-xs text-slate-300/70">Operational timeline with stage, source, and status.</p>
          </div>
          <Link
            to="/analytics"
            className="inline-flex items-center gap-1 rounded-full border border-white/20 px-3 py-1 text-[10px] font-mono uppercase tracking-[0.14em] text-white/85 transition-colors hover:bg-white/10"
          >
            analytics
            <ArrowUpRight size={11} />
          </Link>
        </div>

        {allRuns.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/20 bg-white/[0.02] px-5 py-10 text-center">
            <p className="text-sm font-mono uppercase tracking-[0.15em] text-slate-300/75">No runs yet</p>
            <p className="mt-2 text-xs text-slate-400">Trigger ingest or quality to begin your pipeline history.</p>
          </div>
        ) : (
          <div className="grid gap-2.5">
            {allRuns.slice(0, 7).map((run) => (
              <div
                key={run.id}
                className="group grid items-center gap-3 rounded-2xl border border-white/12 bg-white/[0.03] p-3.5 transition-colors hover:border-cyan-glow/35 hover:bg-cyan-glow/10 md:grid-cols-[1.1fr_1fr_auto]"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span
                    className={cn(
                      "h-2.5 w-2.5 flex-shrink-0 rounded-full",
                      run.status === "running" && "animate-pulse bg-cyan-glow",
                      run.status === "completed" && "bg-emerald-400",
                      run.status === "failed" && "bg-red-400",
                      run.status === "pending" && "bg-slate-500"
                    )}
                  />
                  <div className="min-w-0">
                    <div className="truncate text-sm font-mono uppercase tracking-[0.08em] text-white">
                      {capitalize(run.agent_type)} Agent
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-300/70">{run.id.slice(0, 12)}</div>
                  </div>
                </div>
                <div className="min-w-0 text-[11px] text-slate-300/75">
                  {run.parameters && typeof run.parameters === "object" && "source_name" in run.parameters ? (
                    <span className="truncate">{String((run.parameters as Record<string, unknown>).source_name)}</span>
                  ) : (
                    <span className="text-slate-400">No source metadata</span>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 md:justify-end">
                  <span className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/[0.04] px-2 py-1 text-[10px] font-mono uppercase tracking-[0.1em] text-slate-200">
                    <Clock3 size={10} />
                    {timeAgo(run.started_at)}
                  </span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-1 text-[10px] font-mono uppercase tracking-[0.1em]",
                      run.status === "running" && "border border-cyan-glow/35 bg-cyan-glow/12 text-cyan-glow",
                      run.status === "completed" && "border border-emerald-400/30 bg-emerald-400/12 text-emerald-300",
                      run.status === "failed" && "border border-red-400/35 bg-red-400/12 text-red-200",
                      run.status === "pending" && "border border-slate-400/30 bg-slate-500/10 text-slate-300"
                    )}
                  >
                    {run.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-4">
          <div className="text-[10px] font-mono uppercase tracking-[0.14em] text-slate-300/70">Runs Tracked</div>
          <div className="mt-1 text-3xl font-display text-white">{allRuns.length}</div>
        </div>
        <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-4">
          <div className="text-[10px] font-mono uppercase tracking-[0.14em] text-slate-300/70">Agent Modules</div>
          <div className="mt-1 text-3xl font-display text-white">{AGENT_LINKS.length}</div>
        </div>
        <Link
          to="/sources"
          className="group rounded-2xl border border-cyan-glow/25 bg-cyan-glow/10 p-4 transition-colors hover:bg-cyan-glow/14"
        >
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[10px] font-mono uppercase tracking-[0.14em] text-cyan-glow/80">Launch</div>
              <div className="mt-1 text-lg font-display text-white">Manage Data Sources</div>
            </div>
            <ArrowUpRight size={16} className="text-cyan-glow transition-transform duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
          </div>
        </Link>
      </section>
    </div>
  );
}
