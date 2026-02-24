import { useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useSSE } from "./useSSE";
import { useActivity, useAppStore } from "@/store/useAppStore";
import type { AgentType, IngestRunRequest } from "@/types";

export function useAgentRun(agentType: AgentType) {
  const activity  = useActivity(agentType);
  const addRun    = useAppStore((s) => s.addRun);
  const updateRun = useAppStore((s) => s.updateRun);
  const qc        = useQueryClient();
  const runId     = () => Math.random().toString(36).slice(2);

  const { isRunning, events, lastEvent, progress, resumed, run, cancel, reset } = useSSE({
    persistKey: agentType,
    onDone: (result) => {
      const count = (result as Record<string, unknown>).table_count ?? 0;
      activity.success(`${agentType} completed`, `${count} item(s) ingested`);
      // Refresh Layer Viewer and File Sources list
      qc.invalidateQueries({ queryKey: ["bronze-tables-viewer"] });
      qc.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (msg) => activity.error(`${agentType} failed`, msg),
  });

  /** Run agent against a database source */
  const runIngest = useCallback(async (body: IngestRunRequest) => {
    const id = runId();
    addRun({ id, agent_type: "ingest", status: "running",
             started_at: new Date().toISOString(), parameters: body as Record<string, unknown> });
    try {
      await run("/api/v1/ingest/run", body);
      updateRun(id, { status: "completed", completed_at: new Date().toISOString() });
    } catch {
      updateRun(id, { status: "failed", completed_at: new Date().toISOString() });
    }
  }, [run, addRun, updateRun]);

  /** Run agent against staged uploaded files */
  const runFileIngest = useCallback(async (body: {
    session_id: string;
    files?: string[];
    source_name?: string;
    target_namespace?: string;
    target_schema?: string;
    extract_with_llm?: boolean;
    model?: string;
  }) => {
    const id = runId();
    addRun({ id, agent_type: "ingest", status: "running",
             started_at: new Date().toISOString(), parameters: body as Record<string, unknown> });
    try {
      await run("/api/v1/ingest/run-files", body);
      updateRun(id, { status: "completed", completed_at: new Date().toISOString() });
    } catch {
      updateRun(id, { status: "failed", completed_at: new Date().toISOString() });
    }
  }, [run, addRun, updateRun]);

  return { isRunning, events, lastEvent, progress, resumed, cancel, reset, runIngest, runFileIngest };
}
