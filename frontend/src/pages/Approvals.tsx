import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  CheckSquare,
  ChevronDown,
  ChevronUp,
  Clock,
  Loader2,
  PlayCircle,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";

import { MissionHeader } from "@/components/meridian/MissionHeader";
import { TabStrip } from "@/components/meridian/TabStrip";
import { GlassPanel } from "@/components/meridian/GlassPanel";
import { approvalApi } from "@/lib/api";
import { cn, timeAgo } from "@/lib/utils";

type ApprovalState = "pending" | "approved" | "rejected" | "expired" | "timeout";

interface ApprovalRecord {
  approvalId: string;
  tenantId: string;
  sourceId: string;
  runId?: string;
  agentType: string;
  action: string;
  reason: string;
  details?: Record<string, unknown>;
  status: ApprovalState;
  createdAt: string;
  decidedAt?: string;
  decidedBy?: string;
}

const STATUS_CONFIG: Record<ApprovalState, { label: string; cls: string; dot: string }> = {
  pending: { label: "Pending", cls: "text-yellow-400 border-l-yellow-400", dot: "bg-yellow-400 animate-pulse" },
  approved: { label: "Approved", cls: "text-emerald border-l-emerald", dot: "bg-emerald" },
  rejected: { label: "Rejected", cls: "text-destructive border-l-destructive", dot: "bg-destructive" },
  expired: { label: "Expired", cls: "text-muted-foreground/50 border-l-muted-foreground/30", dot: "bg-muted-foreground/30" },
  timeout: { label: "Timeout", cls: "text-muted-foreground/50 border-l-muted-foreground/30", dot: "bg-muted-foreground/30" },
};

function normalizeApproval(raw: Record<string, unknown>): ApprovalRecord {
  const approvalId = String(raw.approval_id ?? raw.id ?? "");
  const tenantId = String(raw.tenant_id ?? "default");
  const sourceId = String(raw.source_id ?? "");
  const runId = raw.run_id ? String(raw.run_id) : undefined;
  const action = String(raw.action ?? raw.title ?? "Approval request");
  const reason = String(raw.reason ?? raw.description ?? raw.impact_summary ?? "No details provided");
  const statusRaw = String(raw.status ?? "pending").toLowerCase();
  const status: ApprovalState =
    statusRaw === "approved" || statusRaw === "rejected" || statusRaw === "expired" || statusRaw === "timeout"
      ? (statusRaw as ApprovalState)
      : "pending";
  const createdAt = String(raw.requested_at ?? raw.created_at ?? new Date().toISOString());
  const decidedAt = raw.decided_at ? String(raw.decided_at) : raw.approved_at ? String(raw.approved_at) : undefined;
  const decidedBy = raw.decided_by ? String(raw.decided_by) : undefined;

  const details = (raw.details ?? raw.tool_args) as Record<string, unknown> | undefined;

  return {
    approvalId,
    tenantId,
    sourceId,
    runId,
    agentType: String(raw.agent_type ?? "ingest"),
    action,
    reason,
    details,
    status,
    createdAt,
    decidedAt,
    decidedBy,
  };
}

function ApprovalCard({ req }: { req: ApprovalRecord }) {
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const [comment, setComment] = useState("");

  const decideMut = useMutation({
    mutationFn: async (approved: boolean) => {
      try {
        return await approvalApi.decide(req.approvalId, {
          approved,
          decided_by: "user",
          note: comment || undefined,
        });
      } catch {
        return approvalApi.decide(req.approvalId, {
          approved,
          decided_by: "user",
          note: comment || undefined,
        });
      }
    },
    onSuccess: (_res, approved) => {
      qc.invalidateQueries({ queryKey: ["approvals-pending"] });
      qc.invalidateQueries({ queryKey: ["approvals-history"] });
      toast.success(approved ? "Approval granted" : "Approval rejected");
    },
    onError: () => toast.error("Failed to save decision"),
  });

  const resumeMut = useMutation({
    mutationFn: () =>
      approvalApi.resumeIngest({
        tenant_id: req.tenantId || "default",
        source_id: req.sourceId,
        approval_id: req.approvalId,
        policy: {},
      }),
    onSuccess: () => {
      toast.success("Ingest resumed from approval");
      qc.invalidateQueries({ queryKey: ["approvals-pending"] });
    },
    onError: () => toast.error("Failed to resume ingest"),
  });

  const cfg = STATUS_CONFIG[req.status];
  const canResume = !!req.sourceId && req.status === "approved";

  return (
    <div className={cn("glass-panel rounded-xl border-l-2 p-4", cfg.cls)}>
      <div className="flex items-start gap-3">
        <div className={cn("mt-1 h-2 w-2 rounded-full", cfg.dot)} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="truncate text-sm font-mono font-semibold text-foreground/90">{req.action}</span>
            <span className="rounded border px-1.5 py-0.5 text-[10px] font-mono tracking-widest">
              {cfg.label.toUpperCase()}
            </span>
          </div>
          <div className="mt-0.5 text-[11px] font-mono text-muted-foreground/60">
            {req.agentType} · {timeAgo(req.createdAt)}
          </div>
        </div>
        <button
          onClick={() => setExpanded((v) => !v)}
          className="rounded p-1.5 text-muted-foreground/40 transition-colors hover:bg-white/5 hover:text-foreground/70"
        >
          {expanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
        </button>
      </div>

      <div className="mt-3 rounded-lg bg-white/3 px-3 py-2 text-xs font-mono text-muted-foreground/70">{req.reason}</div>

      {expanded && (
        <div className="mt-2 space-y-2">
          <div className="rounded-lg bg-white/2 px-3 py-2">
            <pre className="overflow-x-auto whitespace-pre-wrap text-[10px] font-mono text-muted-foreground/60">
              {JSON.stringify(
                {
                  approval_id: req.approvalId,
                  tenant_id: req.tenantId,
                  source_id: req.sourceId,
                  run_id: req.runId,
                  decided_by: req.decidedBy,
                  decided_at: req.decidedAt,
                  details: req.details,
                },
                null,
                2
              )}
            </pre>
          </div>
        </div>
      )}

      <div className="mt-3 border-t border-border-m pt-2">
        {req.status === "pending" && (
          <>
            <input
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Optional comment..."
              className="mb-2 w-full rounded-lg border border-border-m bg-white/5 px-3 py-1.5 text-xs font-mono text-foreground/80 placeholder:text-muted-foreground/30 focus:border-cyan-glow/40 focus:outline-none"
            />
            <div className="flex gap-2">
              <button
                onClick={() => decideMut.mutate(true)}
                disabled={decideMut.isPending}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-emerald/25 bg-emerald/15 py-2 text-xs font-mono text-emerald transition-all hover:bg-emerald/25 disabled:opacity-40"
              >
                {decideMut.isPending ? <Loader2 size={12} className="animate-spin" /> : <CheckCircle2 size={12} />}
                Approve
              </button>
              <button
                onClick={() => decideMut.mutate(false)}
                disabled={decideMut.isPending}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-destructive/25 bg-destructive/15 py-2 text-xs font-mono text-destructive transition-all hover:bg-destructive/25 disabled:opacity-40"
              >
                {decideMut.isPending ? <Loader2 size={12} className="animate-spin" /> : <XCircle size={12} />}
                Reject
              </button>
            </div>
          </>
        )}

        {canResume && (
          <button
            onClick={() => resumeMut.mutate()}
            disabled={resumeMut.isPending}
            className="mt-1 flex w-full items-center justify-center gap-1.5 rounded-lg border border-cyan-glow/25 bg-cyan-glow/12 py-2 text-xs font-mono text-cyan-glow transition-all hover:bg-cyan-glow/20 disabled:opacity-50"
          >
            {resumeMut.isPending ? <Loader2 size={12} className="animate-spin" /> : <PlayCircle size={12} />}
            Resume Ingest
          </button>
        )}
      </div>
    </div>
  );
}

export function Approvals() {
  const [tab, setTab] = useState<"pending" | "history">("pending");

  const pendingQ = useQuery({
    queryKey: ["approvals-pending"],
    queryFn: () =>
      approvalApi.pending("default").then((r) => {
        const root = (r.data ?? {}) as Record<string, unknown>;
        const nested = (root.data ?? root) as Record<string, unknown>;
        const rows =
          (nested.items as Record<string, unknown>[] | undefined) ??
          (nested.requests as Record<string, unknown>[] | undefined) ??
          (nested.pending as Record<string, unknown>[] | undefined) ??
          [];
        return rows.map(normalizeApproval);
      }),
    refetchInterval: 5000,
  });

  const historyQ = useQuery({
    queryKey: ["approvals-history"],
    queryFn: () =>
      approvalApi.history(50).then((r) => {
        const root = (r.data ?? {}) as Record<string, unknown>;
        const nested = (root.data ?? root) as Record<string, unknown>;
        const rows =
          (nested.requests as Record<string, unknown>[] | undefined) ??
          (nested.history as Record<string, unknown>[] | undefined) ??
          [];
        return rows.map(normalizeApproval);
      }),
    enabled: tab === "history",
  });

  const pendingItems = pendingQ.data ?? [];
  const historyItems = historyQ.data ?? [];

  const displayItems = useMemo(
    () => (tab === "pending" ? pendingItems : historyItems),
    [tab, pendingItems, historyItems]
  );

  const loading = tab === "pending" ? pendingQ.isLoading : historyQ.isLoading;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 p-6">
      <MissionHeader
        title="Human Approvals"
        subtitle="Review approvals and resume gated ingest runs"
        icon={<CheckSquare size={18} className="text-yellow-400" />}
        accent="warm"
        stats={[
          { label: "Pending", value: String(pendingItems.length) },
          { label: "History", value: String(historyItems.length) },
          { label: "View", value: tab },
        ]}
        chips={pendingItems.length > 0 ? [`${pendingItems.length} approval(s) waiting`] : ["No pending approvals"]}
      />

      <TabStrip
        items={[
          { id: "pending" as const, label: "Pending", icon: Clock, count: pendingItems.length || undefined },
          { id: "history" as const, label: "History", icon: CheckCircle2 },
        ]}
        active={tab}
        onChange={(id) => setTab(id)}
      />

      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 size={20} className="animate-spin text-cyan-glow/50" />
        </div>
      ) : displayItems.length === 0 ? (
        <GlassPanel className="flex flex-col items-center justify-center gap-3 py-16">
          <CheckCircle2 size={30} className="text-muted-foreground/20" />
          <p className="text-sm font-mono text-muted-foreground/45">
            {tab === "pending" ? "No pending approvals" : "No approval history"}
          </p>
        </GlassPanel>
      ) : (
        <div className="flex flex-col gap-3">
          {displayItems.map((req) => (
            <ApprovalCard key={req.approvalId} req={req} />
          ))}
        </div>
      )}
    </div>
  );
}
