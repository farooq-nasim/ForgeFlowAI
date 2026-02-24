import { BarChart3 } from "lucide-react";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MissionHeader } from "@/components/meridian/MissionHeader";

export function Analytics() {
  return (
    <div className="flex flex-col gap-6 p-6 max-w-4xl mx-auto">
      <MissionHeader
        title="Analytics"
        subtitle="Natural language to SQL to chart workflows over trusted Gold datasets."
        icon={<BarChart3 size={18} className="text-cyan-glow" />}
        accent="cyan"
        stats={[
          { label: "Interface", value: "NLQ" },
          { label: "Queries", value: "SQL" },
          { label: "Output", value: "Charts" },
        ]}
        chips={["Gold Layer", "Recharts", "Self-serve BI"]}
        flow={{
          from: <span className="text-xs font-mono text-foreground/80">Natural Language Question</span>,
          middle: <span className="text-xs font-mono text-foreground/80">SQL Generation</span>,
          to: <span className="text-xs font-mono text-foreground/80">Interactive Visualization</span>,
        }}
      />

      <GlassPanel accent="cyan" className="flex flex-col items-center justify-center py-20 gap-6 text-center">
        <div className="w-16 h-16 rounded-2xl bg-cyan-glow/10 border border-cyan-glow/20 flex items-center justify-center">
          <BarChart3 size={28} className="text-cyan-glow/70" />
        </div>
        <div>
          <div className="text-lg font-display font-bold text-foreground/80">NL Analytics</div>
          <div className="text-sm font-mono text-muted-foreground/50 mt-1 max-w-sm">
            Ask questions in plain English, get instant SQL queries executed against
            the Gold layer, rendered as interactive Recharts visualizations.
          </div>
        </div>
        <span className="px-4 py-2 rounded-full bg-cyan-glow/15 border border-cyan-glow/25 text-cyan-glow text-xs font-mono tracking-widest">
          COMING SOON
        </span>
      </GlassPanel>
    </div>
  );
}
