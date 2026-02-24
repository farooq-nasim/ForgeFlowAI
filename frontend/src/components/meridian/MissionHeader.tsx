import type { ReactNode } from "react";
import { ArrowRight } from "lucide-react";

import { cn } from "@/lib/utils";
import { GlassPanel } from "@/components/meridian/GlassPanel";

interface MissionHeaderProps {
  title: string;
  subtitle: string;
  icon: ReactNode;
  accent?: "cyan" | "purple" | "warm" | "gold" | "none";
  subtitleClassName?: string;
  whiteText?: boolean;
  lastFlowAccent?: boolean;
  stats?: { label: string; value: string }[];
  chips?: string[];
  flow?: {
    from: ReactNode;
    middle: ReactNode;
    to: ReactNode;
  };
  right?: ReactNode;
}

export function MissionHeader({
  title,
  subtitle,
  icon,
  accent = "cyan",
  subtitleClassName,
  whiteText = false,
  lastFlowAccent = false,
  stats = [],
  chips = [],
  flow,
  right,
}: MissionHeaderProps) {
  return (
    <GlassPanel accent={accent} className="relative overflow-hidden p-5 md:p-6">
      <div className="absolute -top-20 -right-20 w-56 h-56 rounded-full bg-cyan-glow/10 blur-3xl pointer-events-none" />
      <div className="absolute -bottom-20 -left-16 w-48 h-48 rounded-full bg-purple/10 blur-3xl pointer-events-none" />
      <div className="relative flex flex-col gap-4">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-11 h-11 rounded-xl bg-cyan-glow/10 border border-cyan-glow/25 flex items-center justify-center">
              {icon}
            </div>
            <div>
              <div className={cn(
                "text-[11px] font-mono uppercase tracking-[0.18em]",
                whiteText ? "text-white/80" : "text-cyan-glow/70"
              )}>
                Aetherframe
              </div>
              <h1 className={cn(
                "text-2xl font-bold leading-tight",
                whiteText ? "text-white" : "gradient-text"
              )}>
                {title}
              </h1>
              <p className={cn("text-xs font-mono text-muted-foreground/60 mt-1", subtitleClassName)}>{subtitle}</p>
            </div>
          </div>

          {right && <div className="md:ml-auto">{right}</div>}

          {stats.length > 0 && (
            <div className={cn("grid gap-2", stats.length <= 2 ? "grid-cols-2" : "grid-cols-3")}>
              {stats.slice(0, 3).map((s) => (
                <div key={s.label} className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 min-w-[96px]">
                  <div className={cn(
                    "text-[10px] font-mono tracking-widest uppercase",
                    whiteText ? "text-white/70" : "text-muted-foreground/60"
                  )}>
                    {s.label}
                  </div>
                  <div className={cn(
                    "text-base font-semibold",
                    whiteText ? "text-white" : "text-foreground/90"
                  )}>
                    {s.value}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {flow && (
          <div className="grid grid-cols-1 md:grid-cols-11 gap-2">
            <FlowNode className={cn("md:col-span-3", whiteText && "text-white")}>{flow.from}</FlowNode>
            <FlowArrow className="md:col-span-1" />
            <FlowNode className={cn("md:col-span-3", whiteText && "text-white")}>{flow.middle}</FlowNode>
            <FlowArrow className="md:col-span-1" />
            <FlowNode
              className={cn(
                "md:col-span-3",
                whiteText && !lastFlowAccent && "text-white",
                lastFlowAccent && "border-cyan-glow/35 bg-cyan-glow/12 text-cyan-glow"
              )}
            >
              {flow.to}
            </FlowNode>
          </div>
        )}

        {chips.length > 0 && (
          <div className={cn(
            "flex flex-wrap items-center gap-2 text-[11px] font-mono",
            whiteText ? "text-white/80" : "text-muted-foreground/70"
          )}>
            {chips.map((c) => (
              <span key={c} className="inline-flex rounded-md border border-white/15 bg-white/5 px-2 py-1">
                {c}
              </span>
            ))}
          </div>
        )}
      </div>
    </GlassPanel>
  );
}

function FlowNode({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("rounded-lg border border-white/10 bg-white/5 px-3 py-2.5", className)}>{children}</div>;
}

function FlowArrow({ className }: { className?: string }) {
  return (
    <div className={cn("flex items-center justify-center text-cyan-glow/70", className)}>
      <ArrowRight size={14} />
    </div>
  );
}
