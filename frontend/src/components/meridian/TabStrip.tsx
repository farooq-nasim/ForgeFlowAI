import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export interface TabStripItem<T extends string> {
  id: T;
  label: string;
  icon?: LucideIcon;
  count?: number;
}

interface TabStripProps<T extends string> {
  items: TabStripItem<T>[];
  active: T;
  onChange: (id: T) => void;
  className?: string;
  getItemClassName?: (item: TabStripItem<T>, isActive: boolean) => string;
  getBadgeClassName?: (item: TabStripItem<T>, isActive: boolean) => string;
}

export function TabStrip<T extends string>({
  items,
  active,
  onChange,
  className,
  getItemClassName,
  getBadgeClassName,
}: TabStripProps<T>) {
  return (
    <div className={cn("flex gap-1 p-1 rounded-xl bg-white/[0.03] border border-border-m w-fit", className)}>
      {items.map((t) => (
        <button
          key={t.id}
          onClick={() => onChange(t.id)}
          className={cn(
            "flex items-center gap-1.5 px-4 py-2 rounded-lg text-[12px] font-mono transition-all",
            active === t.id
              ? "bg-cyan-glow/15 text-cyan-glow border border-cyan-glow/20"
              : "text-foreground/80 hover:text-foreground hover:bg-white/5",
            getItemClassName?.(t, active === t.id)
          )}
        >
          {t.icon && <t.icon size={13} />}
          {t.label}
          {t.count != null && (
            <span
              className={cn(
                "text-[10px] px-1.5 py-0.5 rounded-full",
                active === t.id ? "bg-cyan-glow/20 text-cyan-glow" : "bg-white/8 text-foreground/85",
                getBadgeClassName?.(t, active === t.id)
              )}
            >
              {t.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}
