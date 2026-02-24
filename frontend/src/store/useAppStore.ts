import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Activity, ActivityLevel, AgentRun, SourceConnection } from "@/types";

function uid() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}

interface AppState {
  // ── Activity log ────────────────────────────────────────────────────────────
  activities: Activity[];
  unreadCount: number;
  addActivity: (level: ActivityLevel, title: string, detail?: string, source?: string) => void;
  markAllRead: () => void;
  clearActivities: () => void;

  // ── Sidebar ──────────────────────────────────────────────────────────────────
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;

  // ── Agent runs (recent, cached) ──────────────────────────────────────────────
  recentRuns: AgentRun[];
  addRun: (run: AgentRun) => void;
  updateRun: (id: string, updates: Partial<AgentRun>) => void;

  // ── Sources (cached) ─────────────────────────────────────────────────────────
  sources: SourceConnection[];
  setSources: (sources: SourceConnection[]) => void;
  addSource: (source: SourceConnection) => void;
  removeSource: (id: string) => void;

  // ── Selected model ────────────────────────────────────────────────────────────
  selectedModel: string;
  setSelectedModel: (model: string) => void;
}

const MAX_ACTIVITIES = 100;
const MAX_RUNS = 50;

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      // ── Activity log ──────────────────────────────────────────────────────────
      activities: [],
      unreadCount: 0,

      addActivity: (level, title, detail, source = "System") => {
        const entry: Activity = {
          id:        uid(),
          level,
          title,
          detail,
          source,
          timestamp: new Date().toISOString(),
          read:      false,
        };
        set((s) => ({
          activities:  [entry, ...s.activities].slice(0, MAX_ACTIVITIES),
          unreadCount: s.unreadCount + 1,
        }));
      },

      markAllRead: () =>
        set((s) => ({
          activities:  s.activities.map((a) => ({ ...a, read: true })),
          unreadCount: 0,
        })),

      clearActivities: () => set({ activities: [], unreadCount: 0 }),

      // ── Sidebar ────────────────────────────────────────────────────────────────
      sidebarCollapsed: false,
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),

      // ── Agent runs ─────────────────────────────────────────────────────────────
      recentRuns: [],
      addRun: (run) =>
        set((s) => ({ recentRuns: [run, ...s.recentRuns].slice(0, MAX_RUNS) })),
      updateRun: (id, updates) =>
        set((s) => ({
          recentRuns: s.recentRuns.map((r) => (r.id === id ? { ...r, ...updates } : r)),
        })),

      // ── Sources ────────────────────────────────────────────────────────────────
      sources: [],
      setSources: (sources) => set({ sources }),
      addSource: (source) =>
        set((s) => ({ sources: [...s.sources.filter((x) => x.id !== source.id), source] })),
      removeSource: (id) =>
        set((s) => ({ sources: s.sources.filter((x) => x.id !== id) })),

      // ── LLM model ──────────────────────────────────────────────────────────────
      selectedModel: "qwen2.5:7b",
      setSelectedModel: (model) => set({ selectedModel: model }),
    }),
    {
      name: "meridianflowai-store",
      partialize: (s) => ({
        activities:       s.activities,
        unreadCount:      s.unreadCount,
        sidebarCollapsed: s.sidebarCollapsed,
        selectedModel:    s.selectedModel,
        // Don't persist sources/runs (fetched from API)
      }),
    }
  )
);

// ── Activity hook shorthand ────────────────────────────────────────────────────
export function useActivity(source: string) {
  const add = useAppStore((s) => s.addActivity);
  return {
    success: (title: string, detail?: string) => add("success", title, detail, source),
    error:   (title: string, detail?: string) => add("error",   title, detail, source),
    warning: (title: string, detail?: string) => add("warning", title, detail, source),
    info:    (title: string, detail?: string) => add("info",    title, detail, source),
  };
}
