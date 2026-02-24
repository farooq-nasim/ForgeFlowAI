import { useQuery } from "@tanstack/react-query";
import { healthApi } from "@/lib/api";
import { MedallionBadge } from "./MedallionBadge";
import { GlassPanel } from "./GlassPanel";
import { formatNumber } from "@/lib/utils";
import { Loader2, RefreshCw } from "lucide-react";
import type { DataLayer, LayerStats as TLayerStats } from "@/types";

const LAYERS: DataLayer[] = ["bronze", "silver", "gold"];

export function LayerStats() {
  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ["pipeline-status"],
    queryFn:  () => healthApi.pipelineStatus().then((r) => r.data as Record<DataLayer, TLayerStats>),
    refetchInterval: 30_000,
    staleTime: 10_000,
  });

  return (
    <GlassPanel className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-mono text-cyan-glow/85 tracking-widest uppercase">
          Medallion Layers
        </span>
        <button
          onClick={() => refetch()}
          disabled={isFetching}
          className="p-1 rounded hover:bg-white/5 text-muted-foreground/40 hover:text-foreground/60 transition-colors disabled:opacity-40"
          title="Refresh"
        >
          <RefreshCw size={11} className={isFetching ? "animate-spin" : ""} />
        </button>
      </div>

      <div className="grid grid-cols-3 gap-3">
        {LAYERS.map((layer) => {
          const stats = data?.[layer];
          return (
            <div
              key={layer}
              className="flex flex-col gap-2 p-3 rounded-lg bg-white/3 border border-white/5"
            >
              <MedallionBadge layer={layer} size="xs" />

              {isLoading ? (
                <Loader2 size={12} className="animate-spin text-muted-foreground/40 mt-1" />
              ) : stats ? (
                <>
                  <div className="text-xl font-display font-bold text-foreground/90 leading-none">
                    {formatNumber(stats.table_count)}
                  </div>
                    <div className="text-[10px] font-mono text-white">
                      tables
                    </div>
                  {stats.total_rows != null && (
                    <div className="text-[10px] font-mono text-white">
                      {formatNumber(stats.total_rows)} rows
                    </div>
                  )}
                </>
              ) : (
                <div className="text-[11px] font-mono text-cyan-glow/60 mt-1">—</div>
              )}
            </div>
          );
        })}
      </div>
    </GlassPanel>
  );
}
