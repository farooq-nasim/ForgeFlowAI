import { useEffect, useState } from "react";
import { Bell, X, CheckCheck, Activity, Cpu, PlayCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { useAppStore } from "@/store/useAppStore";
import { cn, timeAgo } from "@/lib/utils";
import type { ActivityLevel } from "@/types";

const LEVEL_STYLES: Record<ActivityLevel, string> = {
  success: "text-emerald border-l-emerald",
  error:   "text-destructive border-l-destructive",
  warning: "text-yellow-400 border-l-yellow-400",
  info:    "text-cyan-glow border-l-cyan-glow",
};

const LEVEL_DOT: Record<ActivityLevel, string> = {
  success: "bg-emerald",
  error:   "bg-destructive",
  warning: "bg-yellow-400",
  info:    "bg-cyan-glow",
};

interface ActiveRun {
  key: "ingest" | "quality" | "transform";
  route: string;
  label: string;
  progress: number;
}

const ACTIVE_RUN_CONFIG: Array<{ key: "ingest" | "quality" | "transform"; route: string; label: string }> = [
  { key: "ingest", route: "/ingest", label: "Ingest" },
  { key: "quality", route: "/quality", label: "Quality" },
  { key: "transform", route: "/transform", label: "Transform" },
];

function readActiveRuns(): ActiveRun[] {
  if (typeof window === "undefined") return [];
  const out: ActiveRun[] = [];
  for (const cfg of ACTIVE_RUN_CONFIG) {
    try {
      const raw = window.sessionStorage.getItem(`sse:${cfg.key}`);
      if (!raw) continue;
      const parsed = JSON.parse(raw) as { isRunning?: boolean; progress?: number };
      if (!parsed?.isRunning) continue;
      out.push({
        key: cfg.key,
        route: cfg.route,
        label: cfg.label,
        progress: Number(parsed.progress ?? 0),
      });
    } catch {
      // ignore malformed persisted run state
    }
  }
  return out;
}

export function TopBar() {
  const [panelOpen, setPanelOpen] = useState(false);
  const [activeRuns, setActiveRuns] = useState<ActiveRun[]>([]);

  const activities    = useAppStore((s) => s.activities);
  const unreadCount   = useAppStore((s) => s.unreadCount);
  const markAllRead   = useAppStore((s) => s.markAllRead);
  const clearActivities = useAppStore((s) => s.clearActivities);
  const selectedModel = useAppStore((s) => s.selectedModel);

  useEffect(() => {
    const sync = () => setActiveRuns(readActiveRuns());
    sync();
    const timer = window.setInterval(sync, 1000);
    const onStorage = () => sync();
    window.addEventListener("storage", onStorage);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const handleBellClick = () => {
    setPanelOpen((v) => !v);
    if (!panelOpen && unreadCount > 0) markAllRead();
  };

  return (
    <header className="relative z-40 flex h-12 flex-shrink-0 items-center justify-between border-b border-cyan-glow/12 bg-[linear-gradient(90deg,rgba(10,18,32,0.86),rgba(13,22,40,0.74))] px-5 backdrop-blur-xl">
      {/* Left: breadcrumb / status */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5">
          <div className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald shadow-[0_0_8px_rgba(52,211,153,0.65)]" />
          <span className="font-mono text-xs tracking-widest text-white">LIVE</span>
        </div>

        <span className="select-none text-[rgba(79,248,232,0.2)]">│</span>

        <div className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.03] px-2.5 py-1 text-xs font-mono text-white">
          <Cpu size={11} className="text-cyan-glow/90" />
          <span className="tracking-wide text-slate-100">{selectedModel}</span>
        </div>

        {activeRuns.length > 0 && (
          <>
            <span className="select-none text-[rgba(79,248,232,0.2)]">│</span>
            <div className="flex items-center gap-1.5">
              {activeRuns.map((run) => (
                <Link
                  key={run.key}
                  to={run.route}
                  className="inline-flex items-center gap-1.5 rounded-md border border-cyan-glow/30 bg-cyan-glow/12 px-2 py-1 text-[10px] font-mono text-cyan-glow transition-colors hover:bg-cyan-glow/20"
                  title={`Open ${run.label} run`}
                >
                  <PlayCircle size={10} />
                  <span>{run.label}</span>
                  <span className="text-cyan-glow/80">{Math.max(0, Math.min(100, run.progress))}%</span>
                </Link>
              ))}
            </div>
          </>
        )}
      </div>

      {/* Right: activity bell */}
      <div className="flex items-center gap-2">
        <button
          onClick={handleBellClick}
          className={cn(
            "relative flex h-8 w-8 items-center justify-center rounded-lg border border-transparent",
            "text-white hover:border-white/15 hover:bg-white/5 hover:text-white",
            "transition-all duration-200",
            panelOpen && "bg-cyan-glow/10 text-cyan-glow border border-cyan-glow/20"
          )}
          title="Activity log"
        >
          <Bell size={15} />
          {unreadCount > 0 && (
            <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 rounded-full bg-cyan-glow text-void text-[9px] font-bold flex items-center justify-center px-0.5 shadow-[0_0_8px_rgba(79,248,232,0.5)]">
              {unreadCount > 99 ? "99+" : unreadCount}
            </span>
          )}
        </button>
      </div>

      {/* ── Activity Panel ─────────────────────────────────────── */}
      {panelOpen && (
        <>
          {/* Backdrop */}
          <div
            className="fixed inset-0 z-40 bg-black/20 backdrop-blur-[1px]"
            onClick={() => setPanelOpen(false)}
          />

          {/* Panel */}
          <div className="absolute right-3 top-full z-50 mt-2 w-80 overflow-hidden rounded-xl border border-cyan-glow/20 bg-[linear-gradient(160deg,rgba(11,18,33,0.95),rgba(16,22,40,0.92))] shadow-2xl">
            {/* Panel header */}
            <div className="flex items-center justify-between border-b border-cyan-glow/12 px-4 py-3">
              <div className="flex items-center gap-2">
                <Activity size={14} className="text-cyan-glow" />
                <span className="text-sm font-mono text-foreground/90 tracking-wide">Activity Log</span>
                {activities.length > 0 && (
                  <span className="text-xs font-mono text-muted-foreground/50">
                    ({activities.length})
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1">
                {activities.length > 0 && (
                  <button
                    onClick={clearActivities}
                    className="rounded p-1 text-muted-foreground/50 transition-colors hover:bg-white/5 hover:text-foreground/70"
                    title="Clear all"
                  >
                    <CheckCheck size={12} />
                  </button>
                )}
                <button
                  onClick={() => setPanelOpen(false)}
                  className="rounded p-1 text-muted-foreground/50 transition-colors hover:bg-white/5 hover:text-foreground/70"
                >
                  <X size={12} />
                </button>
              </div>
            </div>

            {/* Activity list */}
            <div className="max-h-96 overflow-y-auto">
              {activities.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-10 gap-2 text-muted-foreground/40">
                  <Activity size={24} />
                  <span className="text-xs font-mono">No activity yet</span>
                </div>
              ) : (
                activities.map((act) => (
                  <div
                    key={act.id}
                    className={cn(
                      "flex gap-3 border-b border-cyan-glow/10 border-l-2 px-4 py-3",
                      "transition-colors hover:bg-white/3",
                      LEVEL_STYLES[act.level],
                      !act.read && "bg-white/2"
                    )}
                  >
                    <div className="flex-shrink-0 mt-1">
                      <div className={cn("w-1.5 h-1.5 rounded-full", LEVEL_DOT[act.level])} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-xs font-mono text-foreground/90 leading-snug truncate">
                          {act.title}
                        </span>
                        <span className="text-[10px] font-mono text-muted-foreground/40 flex-shrink-0">
                          {timeAgo(act.timestamp)}
                        </span>
                      </div>
                      {act.detail && (
                        <div className="text-[11px] text-muted-foreground/60 mt-0.5 truncate font-mono">
                          {act.detail}
                        </div>
                      )}
                      {act.source && (
                        <div className="text-[10px] text-muted-foreground/40 mt-0.5 font-mono tracking-wide">
                          {act.source}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </>
      )}
    </header>
  );
}
