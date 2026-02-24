import { NavLink, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Database,
  Download,
  ShieldCheck,
  ArrowRightLeft,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Settings2,
  Zap,
} from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { cn } from "@/lib/utils";

type NavItem = {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
};

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Overview",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/setup", label: "Setup", icon: Settings2 },
    ],
  },
  {
    title: "Pipeline",
    items: [
      { to: "/sources", label: "Sources & Bronze", icon: Database },
      { to: "/ingest", label: "Ingest", icon: Download },
      { to: "/quality", label: "Quality", icon: ShieldCheck },
      { to: "/transform", label: "Transform", icon: ArrowRightLeft },
    ],
  },
  {
    title: "Control",
    items: [{ to: "/approvals", label: "Approvals", icon: CheckSquare }],
  },
];

export function Sidebar() {
  const collapsed = useAppStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useAppStore((s) => s.toggleSidebar);
  const location = useLocation();

  return (
    <aside
      className={cn(
        "relative flex h-full flex-col border-r transition-all duration-300 ease-in-out",
        "border-r-cyan-glow/15 bg-[linear-gradient(180deg,rgba(11,18,32,0.95),rgba(8,14,25,0.98))] backdrop-blur-xl",
        collapsed ? "w-16" : "w-56"
      )}
    >
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_10%_10%,rgba(79,248,232,0.1),transparent_36%)]" />

      {/* ── Logo ─────────────────────────────────────────────── */}
      <div
        className={cn(
          "relative flex items-center gap-3 border-b border-cyan-glow/12 px-3 py-4",
          collapsed && "justify-center px-0"
        )}
      >
        <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg border border-cyan-glow/35 bg-gradient-to-br from-cyan-glow/35 to-purple-glow/30 shadow-[0_0_20px_rgba(79,248,232,0.2)]">
          <Zap size={14} className="text-cyan-glow" />
        </div>
        {!collapsed && (
          <div>
            <div className="font-display text-sm font-semibold leading-none tracking-wider text-cyan-glow">
              AETHER
            </div>
            <div className="mt-0.5 font-mono text-[11px] leading-none tracking-[0.22em] text-cyan-glow/80">
              FRAME
            </div>
          </div>
        )}
      </div>

      {/* ── Nav Items ─────────────────────────────────────────── */}
      <nav className="relative flex-1 overflow-x-hidden overflow-y-auto py-3">
        {NAV_GROUPS.map((group, i) => (
          <div key={group.title} className={cn(i > 0 && "mt-3")}>
            {!collapsed && (
              <div className="px-3 pb-1 font-mono text-[10px] uppercase tracking-[0.16em] text-slate-400/90">
                {group.title}
              </div>
            )}
            {group.items.map(({ to, label, icon: Icon }) => {
              const isActive =
                to === "/" ? location.pathname === "/" : location.pathname.startsWith(to);

              return (
                <NavLink
                  key={to}
                  to={to}
                  title={collapsed ? label : undefined}
                  className={cn(
                    "group relative mx-2 mb-1 flex items-center gap-3 rounded-xl px-2.5 py-2.5",
                    "text-sm font-mono font-normal transition-all duration-200",
                    "text-slate-300/85 hover:bg-cyan-glow/10 hover:text-cyan-glow",
                    isActive &&
                      "border border-cyan-glow/30 bg-cyan-glow/15 font-bold !text-cyan-glow shadow-[0_0_20px_rgba(79,248,232,0.15)]",
                    collapsed && "justify-center px-0 mx-auto w-10"
                  )}
                >
                  {isActive && (
                    <span className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-5 rounded-r bg-cyan-glow shadow-[0_0_8px_rgba(79,248,232,0.6)]" />
                  )}

                  <Icon
                    size={16}
                    className={cn(
                      "flex-shrink-0 transition-colors duration-200",
                      isActive ? "text-cyan-glow" : "text-slate-400 group-hover:text-cyan-glow"
                    )}
                  />

                  {!collapsed && (
                    <span className="flex-1 truncate tracking-wide">{label}</span>
                  )}

                  {collapsed && (
                    <div className="absolute left-full z-50 ml-2 whitespace-nowrap rounded border border-cyan-glow/20 bg-surface px-2 py-1 text-xs text-foreground/90 opacity-0 shadow-lg transition-opacity pointer-events-none group-hover:opacity-100">
                      {label}
                    </div>
                  )}
                </NavLink>
              );
            })}
          </div>
        ))}
      </nav>

      {/* ── Collapse Toggle ───────────────────────────────────── */}
      <div className="border-t border-cyan-glow/12 pb-4 pt-3">
        <button
          onClick={toggleSidebar}
          className={cn(
            "mx-2 flex w-[calc(100%-16px)] items-center gap-2 rounded-lg px-2.5 py-2",
            "font-mono text-xs text-slate-400 transition-all duration-200 hover:bg-white/5 hover:text-white/80",
            collapsed && "justify-center w-10 mx-auto"
          )}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? (
            <ChevronRight size={14} />
          ) : (
            <>
              <ChevronLeft size={14} />
              <span className="tracking-wide">Collapse</span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
}
