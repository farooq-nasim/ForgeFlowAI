import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";
import type { SSEEvent } from "@/types";

interface ProgressStreamProps {
  events:     SSEEvent[];
  isRunning:  boolean;
  progress:   number;
  className?: string;
  maxHeight?: string;
}

export function ProgressStream({
  events,
  isRunning,
  progress,
  className,
  maxHeight = "320px",
}: ProgressStreamProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new events
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events]);

  const logEvents = events.filter((e) => e.event === "log" || e.event === "start");
  const doneEvent = events.find((e) => e.event === "done");
  const errEvent  = events.find((e) => e.event === "error");

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      {/* Progress bar */}
      {(isRunning || progress > 0) && (
        <div className="flex items-center gap-3">
          <div className="flex-1 h-1 bg-white/5 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-cyan-glow/60 to-cyan-glow transition-all duration-500 ease-out"
              style={{ width: `${Math.max(2, progress)}%` }}
            />
          </div>
          <span className="text-[10px] font-mono text-muted-foreground/60 flex-shrink-0 w-8 text-right">
            {Math.round(progress)}%
          </span>
        </div>
      )}

      {/* Log stream */}
      <div
        className="log-stream rounded-lg font-mono text-xs overflow-y-auto"
        style={{ maxHeight }}
      >
        {events.length === 0 && !isRunning ? (
          <div className="flex items-center justify-center h-20 text-muted-foreground/30 text-[11px] tracking-widest">
            — NO OUTPUT —
          </div>
        ) : (
          <>
            {logEvents.map((evt, i) => (
              <div
                key={i}
                className={cn(
                  "flex gap-2 py-0.5 leading-relaxed",
                  evt.event === "start" && "text-cyan-glow/80"
                )}
              >
                <span className="text-muted-foreground/30 select-none flex-shrink-0 w-6 text-right">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span className="text-foreground/80 break-words">{evt.msg}</span>
              </div>
            ))}

            {isRunning && (
              <div className="flex gap-2 py-0.5 text-cyan-glow/60">
                <span className="text-muted-foreground/30 select-none flex-shrink-0 w-6 text-right">
                  {String(logEvents.length + 1).padStart(2, "0")}
                </span>
                <span className="flex items-center gap-1">
                  <span className="inline-flex gap-0.5">
                    <span className="w-1 h-1 rounded-full bg-cyan-glow animate-bounce" style={{ animationDelay: "0ms" }} />
                    <span className="w-1 h-1 rounded-full bg-cyan-glow animate-bounce" style={{ animationDelay: "100ms" }} />
                    <span className="w-1 h-1 rounded-full bg-cyan-glow animate-bounce" style={{ animationDelay: "200ms" }} />
                  </span>
                  <span className="text-[10px] tracking-widest">RUNNING</span>
                </span>
              </div>
            )}

            {doneEvent && (
              <div className="flex gap-2 py-0.5 text-emerald border-t border-emerald/10 mt-1 pt-1">
                <span className="text-emerald/40 select-none flex-shrink-0 w-6 text-right">✓</span>
                <span>Agent completed successfully</span>
              </div>
            )}

            {errEvent && (
              <div className="flex gap-2 py-0.5 text-destructive border-t border-destructive/10 mt-1 pt-1">
                <span className="text-destructive/40 select-none flex-shrink-0 w-6 text-right">✗</span>
                <span>{errEvent.msg || "Agent encountered an error"}</span>
              </div>
            )}
          </>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
