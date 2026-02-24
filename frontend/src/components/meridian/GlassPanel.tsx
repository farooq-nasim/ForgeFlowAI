import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface GlassPanelProps {
  children: ReactNode;
  className?: string;
  /** Highlight colour on the top border: cyan (default) | purple | warm | gold */
  accent?: "cyan" | "purple" | "warm" | "gold" | "none";
  hover?: boolean;
  onClick?: () => void;
}

const ACCENT_CLASSES: Record<string, string> = {
  cyan:   "border-t-cyan-glow/40",
  purple: "border-t-purple/40",
  warm:   "border-t-warm/40",
  gold:   "border-t-gold/40",
  none:   "",
};

export function GlassPanel({
  children,
  className,
  accent = "none",
  hover = false,
  onClick,
}: GlassPanelProps) {
  return (
    <div
      onClick={onClick}
      className={cn(
        "glass-panel rounded-xl p-4",
        accent !== "none" && "border-t-2",
        ACCENT_CLASSES[accent],
        hover && "cursor-pointer hover:border-[rgba(79,248,232,0.22)] hover:shadow-[0_0_20px_rgba(79,248,232,0.06)] transition-all duration-300",
        onClick && "cursor-pointer",
        className
      )}
    >
      {children}
    </div>
  );
}
