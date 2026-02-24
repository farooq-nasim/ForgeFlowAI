import { Activity, CheckCircle2, XCircle, Clock, Loader2 } from "lucide-react";
import { GlassPanel } from "./GlassPanel";
import { ProgressStream } from "./ProgressStream";
import { cn, formatDuration, timeAgo } from "@/lib/utils";
import type { AgentRun, AgentType, SSEEvent } from "@/types";

interface AgentStatusCardProps {
  agentType:  AgentType;
  isRunning:  boolean;
  events:     SSEEvent[];
  progress:   number;
  lastRun?:   AgentRun | null;
  onCancel?:  () => void;
  onClear?:   () => void;
}

const AGENT_LABEL: Record<AgentType, string> = {
  ingest:     "Ingest Agent",
  quality:    "Quality Agent",
  transform:  "Transform Agent",
  ml:         "ML Agent",
  analytics:  "Analytics Agent",
  export:     "Export Agent",
  validator:  "Validator Agent",
};

export function AgentStatusCard({
  agentType,
  isRunning,
  events,
  progress,
  lastRun,
  onCancel,
  onClear,
}: AgentStatusCardProps) {
  const hasOutput = events.length > 0;
  const isDone    = events.some((e) => e.event === "done");
  const isError   = events.some((e) => e.event === "error");

  return (
    <GlassPanel
      accent={isRunning ? "cyan" : isDone ? "none" : isError ? "warm" : "none"}
      className="flex flex-col gap-3"
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {isRunning ? (
            <Loader2 size={14} className="text-cyan-glow animate-spin" />
          ) : isDone ? (
            <CheckCircle2 size={14} className="text-emerald" />
          ) : isError ? (
            <XCircle size={14} className="text-destructive" />
          ) : (
            <Activity size={14} className="text-muted-foreground/40" />
          )}
          <span className="text-sm font-mono font-semibold text-foreground/90 tracking-wide">
            {AGENT_LABEL[agentType]}
          </span>
        </div>

        <div className="flex items-center gap-2">
          {isRunning && onCancel && (
            <button
              onClick={onCancel}
              className="text-[10px] font-mono px-2 py-1 rounded border border-warm/30 text-warm hover:bg-warm/10 transition-colors tracking-widest"
            >
              CANCEL
            </button>
          )}
          {!isRunning && events.length > 0 && onClear && (
            <button
              onClick={onClear}
              className="text-[10px] font-mono px-2 py-1 rounded border border-white/15 text-muted-foreground/60 hover:text-foreground/80 hover:bg-white/5 transition-colors tracking-widest"
              title="Clear run logs"
            >
              CLEAR LOGS
            </button>
          )}

          {!isRunning && lastRun && (
            <span className="text-[10px] font-mono text-muted-foreground/40 flex items-center gap-1">
              <Clock size={10} />
              {timeAgo(lastRun.started_at)}
            </span>
          )}

          {isRunning && (
            <span className="flex items-center gap-1.5 text-[10px] font-mono text-cyan-glow/80 tracking-widest">
              <span className="w-1.5 h-1.5 rounded-full bg-cyan-glow animate-pulse" />
              RUNNING
            </span>
          )}
        </div>
      </div>

      {/* Duration if finished */}
      {!isRunning && lastRun?.completed_at && (
        <div className="text-[11px] font-mono text-muted-foreground/50 -mt-1">
          Duration:{" "}
          <span className="text-foreground/60">
            {formatDuration(
              (new Date(lastRun.completed_at).getTime() -
               new Date(lastRun.started_at).getTime()) / 1000
            )}
          </span>
        </div>
      )}

      {/* Stream output */}
      {hasOutput && (
        <ProgressStream
          events={events}
          isRunning={isRunning}
          progress={progress}
          maxHeight="240px"
        />
      )}

      {/* Idle state */}
      {!hasOutput && !isRunning && (
        <div className={cn(
          "flex items-center justify-center h-16 rounded-lg",
          "bg-white/2 border border-white/4",
          "text-[11px] font-mono text-muted-foreground/30 tracking-widest"
        )}>
          — IDLE —
        </div>
      )}
    </GlassPanel>
  );
}
