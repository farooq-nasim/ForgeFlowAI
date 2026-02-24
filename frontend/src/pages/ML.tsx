import { Brain } from "lucide-react";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MissionHeader } from "@/components/meridian/MissionHeader";

export function ML() {
  return (
    <div className="flex flex-col gap-6 p-6 max-w-4xl mx-auto">
      <MissionHeader
        title="ML Agent"
        subtitle="Autonomous model selection, training, evaluation, and registry operations."
        icon={<Brain size={18} className="text-warm" />}
        accent="warm"
        stats={[
          { label: "Pipelines", value: "11" },
          { label: "Status", value: "Planned" },
          { label: "Registry", value: "Ready" },
        ]}
        chips={["MLOps", "Auto-training", "Evaluation"]}
        flow={{
          from: <span className="text-xs font-mono text-foreground/80">Feature Inputs</span>,
          middle: <span className="text-xs font-mono text-foreground/80">Model Search & Training</span>,
          to: <span className="text-xs font-mono text-foreground/80">Registry & Serving</span>,
        }}
      />

      <GlassPanel accent="warm" className="flex flex-col items-center justify-center py-20 gap-6 text-center">
        <div className="w-16 h-16 rounded-2xl bg-warm/10 border border-warm/20 flex items-center justify-center">
          <Brain size={28} className="text-warm/70" />
        </div>
        <div>
          <div className="text-lg font-display font-bold text-foreground/80">ML Ops Agent</div>
          <div className="text-sm font-mono text-muted-foreground/50 mt-1 max-w-sm">
            11-tool MLOps pipeline: autonomous feature analysis, model comparison,
            hyperparameter tuning, evaluation metrics, and model registry.
          </div>
        </div>
        <span className="px-4 py-2 rounded-full bg-warm/15 border border-warm/25 text-warm text-xs font-mono tracking-widest">
          COMING SOON
        </span>
      </GlassPanel>
    </div>
  );
}
