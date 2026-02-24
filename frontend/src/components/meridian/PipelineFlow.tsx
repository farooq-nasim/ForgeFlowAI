import { Database, Download, ShieldCheck, ArrowRightLeft, Brain } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { cn } from "@/lib/utils";
import { GlassPanel } from "@/components/meridian/GlassPanel";

type StageStatus = "active" | "idle";

interface Stage {
  id: string;
  name: string;
  description: string;
  count: number | string;
  status: StageStatus;
  route: string;
}

interface PipelineFlowProps {
  stages: Stage[];
}

const ICONS: Record<string, typeof Database> = {
  sources: Database,
  bronze: Download,
  silver: ShieldCheck,
  gold: ArrowRightLeft,
  ml: Brain,
};

export function PipelineFlow({ stages }: PipelineFlowProps) {
  const navigate = useNavigate();

  return (
    <GlassPanel className="overflow-hidden">
      <div className="flex items-center justify-between gap-2 sm:gap-3 overflow-x-auto py-2">
        {stages.map((stage, index) => {
          const Icon = ICONS[stage.id] ?? Database;
          return (
            <div key={stage.id} className="flex items-center gap-2 sm:gap-3 flex-shrink-0">
              <button
                onClick={() => navigate(stage.route)}
                className={cn(
                  "min-w-[110px] rounded-xl border px-3 py-2.5 text-left transition-all",
                  stage.status === "active"
                    ? "border-cyan-glow/30 bg-cyan-glow/10 hover:bg-cyan-glow/15"
                    : "border-white/10 bg-white/5 hover:border-white/20"
                )}
              >
                <div className="flex items-center justify-between">
                  <Icon size={14} className={stage.status === "active" ? "text-cyan-glow" : "text-foreground/60"} />
                  <span className={cn(
                    "w-2 h-2 rounded-full",
                    stage.status === "active" ? "bg-emerald animate-pulse" : "bg-muted-foreground/40"
                  )} />
                </div>
                <div className="mt-1 text-xs font-mono text-foreground/90">{stage.name}</div>
                <div className="text-[11px] font-mono text-muted-foreground/60">{stage.description}</div>
                <div className="mt-1 text-sm font-semibold text-foreground/90">{String(stage.count)}</div>
              </button>
              {index < stages.length - 1 && (
                <div className="text-cyan-glow/60 text-xs font-mono">→</div>
              )}
            </div>
          );
        })}
      </div>
    </GlassPanel>
  );
}

