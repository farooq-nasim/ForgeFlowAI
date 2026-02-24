import { Activity, Clock } from "lucide-react";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { useAppStore } from "@/store/useAppStore";
import { cn, timeAgo } from "@/lib/utils";

interface ActivityRailProps {
  title?: string;
  maxItems?: number;
}

export function ActivityRail({ title = "Activity Log", maxItems = 10 }: ActivityRailProps) {
  const activities = useAppStore((s) => s.activities);

  return (
    <GlassPanel className="mt-4">
      <div className="flex items-center gap-2 mb-3">
        <Activity size={14} className="text-purple" />
        <span className="text-xs font-mono text-cyan-glow/85 tracking-wide">{title}</span>
      </div>

      {activities.length === 0 ? (
        <div className="flex items-center justify-center h-20 text-[11px] font-mono text-muted-foreground/50 tracking-widest">
          — NO ACTIVITY —
        </div>
      ) : (
        <div className="flex flex-col gap-1.5 max-h-64 overflow-y-auto">
          {activities.slice(0, maxItems).map((act) => (
            <div key={act.id} className="flex items-start gap-2.5 p-2 rounded-lg bg-white/6 border border-white/10">
              <div
                className={cn(
                  "w-1.5 h-1.5 rounded-full flex-shrink-0 mt-1.5",
                  act.level === "success" && "bg-emerald",
                  act.level === "error" && "bg-destructive",
                  act.level === "warning" && "bg-yellow-400",
                  act.level === "info" && "bg-cyan-glow"
                )}
              />
              <div className="flex-1 min-w-0">
                <div className="text-xs font-mono text-foreground/95 truncate">{act.title}</div>
                {act.detail && <div className="text-[10px] font-mono text-foreground/75 truncate">{act.detail}</div>}
              </div>
              <span className="flex-shrink-0 text-[10px] font-mono text-foreground/70 flex items-center gap-1">
                <Clock size={9} />
                {timeAgo(act.timestamp)}
              </span>
            </div>
          ))}
        </div>
      )}
    </GlassPanel>
  );
}

