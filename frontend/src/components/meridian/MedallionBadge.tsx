import { cn } from "@/lib/utils";
import type { DataLayer } from "@/types";

interface MedallionBadgeProps {
  layer: DataLayer;
  size?: "xs" | "sm" | "md" | "lg";
  className?: string;
  showLabel?: boolean;
}

const LAYER_CONFIG: Record<DataLayer, { label: string; cls: string; dotCls: string }> = {
  bronze: {
    label:  "Bronze",
    cls:    "glow-bronze text-bronze border border-bronze/30 bg-bronze/10",
    dotCls: "bg-bronze",
  },
  silver: {
    label:  "Silver",
    cls:    "glow-silver text-silver border border-silver/30 bg-silver/10",
    dotCls: "bg-silver",
  },
  gold: {
    label:  "Gold",
    cls:    "glow-gold text-gold border border-gold/30 bg-gold/10",
    dotCls: "bg-gold",
  },
};

const SIZE_CLASSES = {
  xs: "text-[9px] px-1.5 py-0.5 gap-1",
  sm: "text-[10px] px-2 py-0.5 gap-1",
  md: "text-xs px-2.5 py-1 gap-1.5",
  lg: "text-sm px-3 py-1.5 gap-2",
};

const DOT_SIZES = {
  xs: "w-1 h-1",
  sm: "w-1 h-1",
  md: "w-1.5 h-1.5",
  lg: "w-2 h-2",
};

export function MedallionBadge({
  layer,
  size = "sm",
  className,
  showLabel = true,
}: MedallionBadgeProps) {
  const cfg = LAYER_CONFIG[layer];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded font-mono font-semibold tracking-wider uppercase",
        cfg.cls,
        SIZE_CLASSES[size],
        className
      )}
    >
      <span className={cn("rounded-full flex-shrink-0", cfg.dotCls, DOT_SIZES[size])} />
      {showLabel && cfg.label}
    </span>
  );
}
