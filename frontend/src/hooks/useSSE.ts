import { useState, useRef, useCallback, useEffect } from "react";
import type { SSEEvent } from "@/types";

interface UseSSEOptions {
  onEvent?: (event: SSEEvent) => void;
  onDone?:  (result: Record<string, unknown>) => void;
  onError?: (msg: string) => void;
  persistKey?: string;
}

interface UseSSEReturn {
  isRunning:  boolean;
  events:     SSEEvent[];
  lastEvent:  SSEEvent | null;
  progress:   number;
  resumed:    boolean;
  run:        (url: string, body: unknown) => Promise<void>;
  cancel:     () => void;
  reset:      () => void;
}

interface PersistedSSEState {
  isRunning: boolean;
  events: SSEEvent[];
  lastEvent: SSEEvent | null;
  progress: number;
  updatedAt: number;
}

function readPersisted(key?: string): PersistedSSEState | null {
  if (!key || typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(`sse:${key}`);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PersistedSSEState;
    if (!parsed || typeof parsed !== "object") return null;
    return parsed;
  } catch {
    return null;
  }
}

function writePersisted(key: string | undefined, state: PersistedSSEState) {
  if (!key || typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(`sse:${key}`, JSON.stringify(state));
  } catch {
    // ignore storage failures
  }
}

function clearPersisted(key?: string) {
  if (!key || typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(`sse:${key}`);
  } catch {
    // ignore storage failures
  }
}

/**
 * Generic SSE hook: POST a body to start, then stream SSE events.
 *
 * The FastAPI backend sends: data: {"event":"log","msg":"...","pct":50}\n\n
 *
 * Callbacks are stored in a ref so they never appear in the `run` dependency
 * array — this prevents the infinite re-render loop caused by a new options
 * object being created on every parent render.
 */
export function useSSE(options: UseSSEOptions = {}): UseSSEReturn {
  const persisted = readPersisted(options.persistKey);
  // Persisted streams cannot be reattached after refresh/restart.
  // Preserve history/progress, but do not restore "running" blindly.
  const [isRunning, setIsRunning]  = useState(false);
  const [events, setEvents]        = useState<SSEEvent[]>(persisted?.events ?? []);
  const [lastEvent, setLastEvent]  = useState<SSEEvent | null>(persisted?.lastEvent ?? null);
  const [progress, setProgress]    = useState(persisted?.progress ?? 0);
  const [resumed]                  = useState(Boolean(persisted && (persisted.isRunning || persisted.events.length > 0)));
  const abortRef   = useRef<AbortController | null>(null);
  const runTokenRef = useRef(0);
  const mountedRef = useRef(true);
  // Keep latest callbacks in a ref so `run` never needs them as deps
  const callbacksRef = useRef(options);
  useEffect(() => { callbacksRef.current = options; });
  useEffect(() => () => { mountedRef.current = false; }, []);

  const persistSnapshot = useCallback((snapshot: PersistedSSEState) => {
    writePersisted(options.persistKey, snapshot);
  }, [options.persistKey]);

  useEffect(() => {
    if (persisted?.isRunning) {
      persistSnapshot({
        isRunning: false,
        events: persisted.events ?? [],
        lastEvent: persisted.lastEvent ?? null,
        progress: persisted.progress ?? 0,
        updatedAt: Date.now(),
      });
    }
  }, [persisted, persistSnapshot]);

  const reset = useCallback(() => {
    // Invalidate any in-flight stream so late chunks are ignored.
    runTokenRef.current += 1;
    abortRef.current?.abort();
    if (mountedRef.current) {
      setIsRunning(false);
      setEvents([]);
      setLastEvent(null);
      setProgress(0);
    }
    clearPersisted(options.persistKey);
  }, [options.persistKey]);

  const cancel = useCallback(() => {
    // Invalidate current stream before aborting.
    runTokenRef.current += 1;
    abortRef.current?.abort();
    if (mountedRef.current) setIsRunning(false);
    const snapshot: PersistedSSEState = {
      isRunning: false,
      events,
      lastEvent,
      progress,
      updatedAt: Date.now(),
    };
    persistSnapshot(snapshot);
  }, [events, lastEvent, progress, persistSnapshot]);

  const run = useCallback(async (url: string, body: unknown) => {
    reset();
    const myRunToken = runTokenRef.current;
    if (mountedRef.current) setIsRunning(true);
    persistSnapshot({
      isRunning: true,
      events: [],
      lastEvent: null,
      progress: 0,
      updatedAt: Date.now(),
    });

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      let streamError: string | null = null;
      let streamCompleted = false;
      const resp = await fetch(url, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify(body),
        signal:  controller.signal,
      });

      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText);
        throw new Error(`HTTP ${resp.status}: ${text}`);
      }

      const reader = resp.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        if (myRunToken !== runTokenRef.current) break;
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (myRunToken !== runTokenRef.current) break;
          if (!line.startsWith("data: ")) continue;
          const jsonStr = line.slice(6).trim();
          if (!jsonStr) continue;

          try {
            const evt = JSON.parse(jsonStr) as SSEEvent;
            if (myRunToken !== runTokenRef.current) break;
            const latest = readPersisted(options.persistKey);
            const nextProgress = evt.pct !== undefined ? evt.pct : (latest?.progress ?? progress);
            if (mountedRef.current) {
              setEvents((prev) => [...prev, evt]);
              setLastEvent(evt);
              if (evt.pct !== undefined) setProgress(evt.pct);
            }
            const nextEvents = [...(latest?.events ?? []), evt];
            persistSnapshot({
              isRunning: evt.event !== "done" && evt.event !== "error",
              events: nextEvents,
              lastEvent: evt,
              progress: nextProgress,
              updatedAt: Date.now(),
            });
            callbacksRef.current.onEvent?.(evt);

            if (evt.event === "done") {
              callbacksRef.current.onDone?.(evt.result ?? {});
              streamCompleted = true;
              if (mountedRef.current) setIsRunning(false);
            } else if (evt.event === "error") {
              callbacksRef.current.onError?.(evt.msg);
              streamError = evt.msg || "Stream returned error";
              if (mountedRef.current) setIsRunning(false);
              break;
            }
          } catch {
            // skip malformed JSON lines
          }
        }
        if (streamError) break;
      }

      if (streamError) {
        throw new Error(streamError);
      }
      if (!streamCompleted) {
        throw new Error("Stream ended before completion");
      }
    } catch (err: unknown) {
      if ((err as Error).name !== "AbortError") {
        const msg = (err as Error).message || "Stream failed";
        callbacksRef.current.onError?.(msg);
        const latest = readPersisted(options.persistKey);
        persistSnapshot({
          isRunning: false,
          events: latest?.events ?? [],
          lastEvent: latest?.lastEvent ?? null,
          progress: latest?.progress ?? 0,
          updatedAt: Date.now(),
        });
      }
    } finally {
      if (mountedRef.current && myRunToken === runTokenRef.current) setIsRunning(false);
    }
  }, [reset, options.persistKey, persistSnapshot, progress]); // callbacks read from ref

  return { isRunning, events, lastEvent, progress, resumed, run, cancel, reset };
}
