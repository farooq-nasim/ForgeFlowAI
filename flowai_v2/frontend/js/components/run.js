import { api } from "../api.js";
import { $, el } from "../dom.js";
import { log } from "../logger.js";
import { state } from "../state.js";
import { setProgress, switchTab, updateRunMetrics } from "../ui.js";
import { refreshDashboard } from "./dashboard.js";
import { confirmAction } from "./confirm.js";

function _activeDomainId() {
  return $("ingDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || $("domainId")?.value?.trim() || "default";
}

function _activeDomainName() {
  const sel = $("ingDomainId");
  if (sel?.selectedOptions?.length) {
    return String(sel.selectedOptions[0].textContent || "").trim() || "Default Domain";
  }
  return $("domainName")?.value?.trim() || "Default Domain";
}

function _setAgentTrace(run) {
  if (!el.traceBox) return;
  if (!run) {
    el.traceBox.textContent = "No run trace yet.";
    return;
  }
  const logs = Array.isArray(run.logs) ? run.logs : [];
  const stats = run.stats || {};

  const toolCalls = logs
    .map((line) => {
      const m = String(line).match(/tool calls?:\s*(.+)$/i);
      return m ? m[1] : "";
    })
    .filter(Boolean);

  const reasoningLines = logs.filter((line) =>
    /policy|approval|schema|profile|llm|stage timing|queue profiling|fallback/i.test(String(line))
  );

  const out = [
    `run_id: ${run.run_id || "-"}`,
    `status: ${run.status || "-"}`,
    `llm_provider: ${stats.llm_provider_used || "unknown"}`,
    `llm_model: ${stats.llm_model_used || "unknown"}`,
    `llm_calls: ${stats.llm_calls ?? 0}`,
    `fallback_used: ${stats.llm_fallback_used ?? false}`,
    "",
    "tool_calls:",
    toolCalls.length ? toolCalls.join("\n") : "none recorded",
    "",
    "reasoning_summary:",
    reasoningLines.length ? reasoningLines.slice(-12).join("\n") : "no reasoning events recorded",
    "",
    "note: internal chain-of-thought is not displayed; this is an execution trace.",
  ];
  el.traceBox.textContent = out.join("\n");
}

function _extractApprovalContext(run) {
  const stats = run?.stats || {};
  const logs = Array.isArray(run?.logs) ? run.logs : [];
  const approvalIdFromStats = String(stats?.approval_id || "").trim();
  const approvalLog = [...logs].reverse().find((line) => /approval required:/i.test(String(line)));
  const match = String(approvalLog || "").match(/Approval required:\s*([^;]+);\s*approval_id=([A-Za-z0-9-]+)/i);
  const reason = match?.[1]?.trim() || "manual_review";
  const approvalIdFromLog = match?.[2]?.trim() || "";
  return {
    approvalId: approvalIdFromStats || approvalIdFromLog,
    reason,
  };
}

function _openApprovalModal(runId, reason, approvalId) {
  if (!el.approvalModal) return;
  if (el.approvalModalRunId) el.approvalModalRunId.textContent = runId || "-";
  if (el.approvalModalReason) el.approvalModalReason.textContent = reason || "manual_review";
  if (el.approvalModalApprovalId) el.approvalModalApprovalId.textContent = approvalId || "not available";
  if (el.approvalModalHint) {
    el.approvalModalHint.textContent = approvalId
      ? "Use Approve + Resume for one-click continuation, or approve manually then re-run with this Approval ID."
      : "Approve request from Observability, then re-run ingest.";
  }
  el.approvalModal.classList.add("open");
  el.approvalModal.setAttribute("aria-hidden", "false");
}

export function closeApprovalModal() {
  if (!el.approvalModal) return;
  el.approvalModal.classList.remove("open");
  el.approvalModal.setAttribute("aria-hidden", "true");
}

export function focusApprovalsFromModal() {
  switchTab("observability");
  closeApprovalModal();
}

export function continueIngestFromModal() {
  const approvalId = String(el.approvalModalApprovalId?.textContent || "").trim();
  if (approvalId && approvalId !== "not available") {
    const input = $("ingApprovalId");
    if (input) input.value = approvalId;
  }
  switchTab("ingest");
  closeApprovalModal();
}

async function _startIngest(body) {
  const runBtn = $("runIngestBtn");
  if (runBtn) runBtn.disabled = true;
  try {
    const data = await api("/api/v1/ingest/run", {
      method: "POST",
      body: JSON.stringify(body),
    });
    log("Ingest request accepted", data);
    const runId = data?.data?.run_id;
    if (runId) {
      state.currentRunId = runId;
      state.lastRunStatus = null;
      state.lastRunLogCount = 0;
      setProgress(5, `Run started: ${runId}`);
      updateRunMetrics({ run_id: runId, status: "running", stats: {} });
      _setAgentTrace({ run_id: runId, status: "running", stats: {}, logs: [] });
      await pollRun(runId);
      await refreshDashboard();
    }
  } catch (e) {
    log("Run ingest failed", { error: String(e.message || e) });
  } finally {
    if (runBtn) runBtn.disabled = false;
  }
}

export async function approveAndResumeFromModal() {
  const ctx = state.lastApprovalContext || {};
  const approvalId = String(el.approvalModalApprovalId?.textContent || "").trim();
  if (!approvalId || approvalId === "not available") {
    log("Approve + Resume blocked", { error: "approval_id not available" });
    return;
  }
  const tenantId = String(ctx.tenantId || $("ingTenantId")?.value?.trim() || "default");
  const sourceId = String(ctx.sourceId || el.ingSourceSelect?.value?.trim() || "");
  if (!sourceId) {
    log("Approve + Resume blocked", { error: "source_id not available" });
    switchTab("ingest");
    return;
  }

  const approveBtn = el.approvalModalApproveResume;
  const priorLabel = approveBtn?.textContent || "Approve + Resume";
  if (approveBtn) {
    approveBtn.disabled = true;
    approveBtn.textContent = "Approving...";
  }
  try {
    await api(`/api/v1/approvals/${encodeURIComponent(approvalId)}/decision`, {
      method: "POST",
      body: JSON.stringify({
        approved: true,
        decided_by: "ui-user",
        note: "approved + resumed from flowai_v2 frontend modal",
      }),
    });
    const approvalInput = $("ingApprovalId");
    if (approvalInput) approvalInput.value = approvalId;
    const tenantInput = $("ingTenantId");
    if (tenantInput && tenantId) tenantInput.value = tenantId;
    if (el.ingSourceSelect && sourceId) el.ingSourceSelect.value = sourceId;
    closeApprovalModal();
    switchTab("ingest");
    log("Approval approved, resuming ingest", { approval_id: approvalId, tenant_id: tenantId, source_id: sourceId });
    await _startIngest({
      tenant_id: tenantId,
      domain_id: _activeDomainId(),
      domain_name: _activeDomainName(),
      source_id: sourceId,
      objects: [],
      user_prompt: $("ingPrompt")?.value?.trim() || null,
      policy: {
        mode: "append",
        allow_schema_evolution: true,
        require_approval_on_schema_break: false,
        profile_enabled: !$("bronzeOnlyMode")?.checked,
        profile_use_cache: false,
        mapping_gate_enabled: false,
        quality_gate_enabled: false,
        contract_enforcement_enabled: false,
      },
      approval_id: approvalId,
    });
  } catch (e) {
    log("Approve + Resume failed", { error: String(e.message || e), approval_id: approvalId });
  } finally {
    if (approveBtn) {
      approveBtn.disabled = false;
      approveBtn.textContent = priorLabel;
    }
  }
}

export async function runIngest() {
  const sourceId = el.ingSourceSelect?.value?.trim() || "";
  log("Submitting ingest request", { source_id: sourceId || null });

  const objects = $("ingObjects")?.value.trim()
    ? $("ingObjects").value.split(",").map((x) => x.trim()).filter(Boolean)
    : [];

  const body = {
    tenant_id: $("ingTenantId")?.value.trim() || "default",
    domain_id: _activeDomainId(),
    domain_name: _activeDomainName(),
    source_id: sourceId,
    objects,
    user_prompt: $("ingPrompt")?.value.trim() || null,
    policy: {
      mode: "append",
      allow_schema_evolution: true,
      require_approval_on_schema_break: false,
      profile_enabled: !$("bronzeOnlyMode")?.checked,
      profile_use_cache: false,
      mapping_gate_enabled: false,
      quality_gate_enabled: false,
      contract_enforcement_enabled: false,
    },
    approval_id: $("ingApprovalId")?.value?.trim() || null,
  };

  if (!body.source_id) {
    log("Run ingest blocked", { error: "Source selection is required" });
    return;
  }
  await _startIngest(body);
}

export async function pollRun(runId) {
  const start = Date.now();
  const timeoutMs = 15 * 60 * 1000;
  let notFoundRetries = 0;

  while (Date.now() - start < timeoutMs) {
    try {
      const data = await api(`/api/v1/ingest/runs/${encodeURIComponent(runId)}`);
      notFoundRetries = 0;
      const run = data?.data || {};
      const status = String(run.status || "").toLowerCase();
      const pct = Number(run?.stats?.progress_pct || 0);
      setProgress(pct, `Run ${runId} - ${status || "running"} (${pct}%)`);
      updateRunMetrics(run);
      _setAgentTrace(run);

      const logCount = Array.isArray(run.logs) ? run.logs.length : 0;
      if (status !== state.lastRunStatus || logCount !== state.lastRunLogCount) {
        state.lastRunStatus = status;
        state.lastRunLogCount = logCount;
        log("Run update", {
          run_id: runId,
          status: run.status,
          progress_pct: pct,
          stats: run.stats || {},
          last_log: logCount ? run.logs[logCount - 1] : null,
        });
      }

      if (status === "completed") {
        setProgress(100, `Run ${runId} completed`);
        log("Ingest completed", {
          run_id: runId,
          status: run.status,
          stats: run.stats || {},
          error: run.error || null,
        });
        return;
      }
      if (status === "failed" || status === "approval_required") {
        setProgress(pct || 100, `Run ${runId} ${status}`);
        if (status === "approval_required" && state.lastApprovalPopupRunId !== runId) {
          const ctx = _extractApprovalContext(run);
          state.lastApprovalPopupRunId = runId;
          state.lastApprovalContext = {
            runId,
            tenantId: String(run?.tenant_id || ""),
            sourceId: String(run?.source_id || ""),
            approvalId: ctx.approvalId || "",
            reason: ctx.reason || "",
          };
          _openApprovalModal(runId, ctx.reason, ctx.approvalId || "");
        }
        log("Ingest finished with non-complete status", {
          run_id: runId,
          status: run.status,
          error: run.error || null,
          logs: run.logs || [],
        });
        return;
      }
    } catch (e) {
      const msg = String(e.message || e);
      if (msg.toLowerCase().includes("run not found") && notFoundRetries < 8) {
        notFoundRetries += 1;
        await new Promise((resolve) => setTimeout(resolve, 500));
        continue;
      }
      log("Run status poll failed", { run_id: runId, error: msg });
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  log("Ingest status timeout", { run_id: runId });
  await refreshDashboard();
}

export async function refreshCurrentRun(verbose = true) {
  if (!state.currentRunId) {
    if (verbose) log("No active run to refresh");
    return;
  }
  try {
    const data = await api(`/api/v1/ingest/runs/${encodeURIComponent(state.currentRunId)}`);
    const run = data?.data || {};
    const pct = Number(run?.stats?.progress_pct || 0);
    setProgress(pct, `Run ${state.currentRunId} - ${run.status || "running"} (${pct}%)`);
    updateRunMetrics(run);
    _setAgentTrace(run);
    if (verbose) {
      log("Run status refreshed", {
        run_id: state.currentRunId,
        status: run.status,
        progress_pct: pct,
        stats: run.stats || {},
        error: run.error || null,
      });
    }
    await refreshDashboard();
  } catch (e) {
    if (verbose) log("Refresh run failed", { error: String(e.message || e), run_id: state.currentRunId });
  }
}

export async function clearConsoleLogs() {
  const ok = await confirmAction("Clear console and run logs? This action cannot be undone.", "Clear Logs");
  if (!ok) return;
  if (el.logBox) el.logBox.textContent = "";
  if (el.traceBox) el.traceBox.textContent = "No run trace yet.";
  if (!state.currentRunId) {
    log("Console logs cleared");
    return;
  }
  try {
    await api(`/api/v1/ingest/runs/${encodeURIComponent(state.currentRunId)}/logs/clear`, { method: "POST" });
    state.lastRunLogCount = 0;
    log("Run logs cleared", { run_id: state.currentRunId });
    await refreshDashboard();
  } catch (e) {
    log("Clear run logs failed", { run_id: state.currentRunId, error: String(e.message || e) });
  }
}
